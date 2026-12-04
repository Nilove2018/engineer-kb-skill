#!/usr/bin/env python3
"""kb.py - all-rounder engineer knowledge base over a local PDF library.

Commands (each has -h):
  search   ranked full-text search -> source, pages, section, snippet   (start here)
  toc      table of contents of a source (--grep to filter); for a course, its documents
  read     text of chosen pages (--focus keeps only lines near your terms)
  render   a page, or part of it, to PNG for figures / equations / tables
  erratum  record or list errors found in a source while verifying
  catalog  sources with provenance, trust grade and subjects
  status   index health: new/changed/missing files, errors, unvetted sources
  build    index new or changed PDFs (full text + TOC + printed page numbers)

Python stdlib only. Needs poppler: pdftotext, pdftohtml, pdfinfo, pdftoppm.
The library (PDFs) is only read. Everything kb.py writes lives in <skill>/data/:
sources.json, toc/*.tsv, notes/*.md, errata.tsv (curated, versioned) and
kb.sqlite + renders/ (generated, git-ignored). Override with KB_LIBRARY / KB_DATA.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import html
import json
import math
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
LIB_NAME = "all-rounder engineer"


# Installed as a Claude Code plugin, the skill folder is a cache that updates replace. Then the books,
# the index and everything kb.py writes live in a state folder instead (KB_HOME, default
# ~/.claude/engineer-kb); the curated data shipped with the skill is only read.
_PLUGIN = "/.claude/plugins/" in SKILL_DIR.as_posix() + "/"
STATE = (Path(os.environ["KB_HOME"]).expanduser() if os.environ.get("KB_HOME")
         else Path.home() / ".claude" / "engineer-kb" if _PLUGIN else None)


def _find_library() -> Path:
    env = os.environ.get("KB_LIBRARY")
    if env:
        return Path(env).expanduser()
    for base in ([STATE] if STATE else []) + [SKILL_DIR]:
        if (base / "library").is_dir():           # books fetched by fetch_books.py
            return base / "library"
    for anc in SKILL_DIR.parents:                 # project install: an "all-rounder engineer" folder above
        if (anc / LIB_NAME).is_dir():
            return anc / LIB_NAME
    return (STATE or SKILL_DIR) / "library"


LIB = _find_library()
DATA = Path(os.environ.get("KB_DATA", str(SKILL_DIR / "data"))).expanduser()   # curated, shipped
WDATA = STATE or DATA                                                         # where kb.py writes
DB_PATH = WDATA / "kb.sqlite"
SOURCES_PATH = DATA / "sources.json"
USER_SOURCES = WDATA / "sources.json"         # same file as SOURCES_PATH unless STATE is set
NOTES_DIR = WDATA / "notes"                   # new notes go here
NOTE_DIRS = [NOTES_DIR] + ([DATA / "notes"] if STATE else [])
TOC_DIRS = [WDATA / "toc"] + ([DATA / "toc"] if STATE else [])
RENDER_DIR = WDATA / "renders"
ERRATA_PATH = WDATA / "errata.tsv"


def _own_file(p: Path) -> bool:
    """True for files kb.py keeps in its own folders (never index them), but not for the library,
    which for a plugin install lives inside the state folder."""
    p = p.absolute()
    lib = LIB.absolute()
    if lib == p or lib in p.parents:
        return False
    return DATA in p.parents or WDATA in p.parents


def toc_file(ref: str) -> Path:
    for d in TOC_DIRS:
        if (d / f"{ref}.tsv").exists():
            return d / f"{ref}.tsv"
    return TOC_DIRS[0] / f"{ref}.tsv"
ROW = 100000          # FTS rowid = doc_num * ROW + page
SCHEMA = "1"


# ----------------------------------------------------------------- helpers
def die(msg: str, code: int = 1):
    print(f"kb: {msg}", file=sys.stderr)
    sys.exit(code)


_TOOLS: dict = {}


def tool(name: str) -> str:
    if name not in _TOOLS:
        p = shutil.which(name)
        if not p:
            for d in ("/opt/homebrew/bin", "/usr/local/bin"):
                if os.access(f"{d}/{name}", os.X_OK):
                    p = f"{d}/{name}"
                    break
        if not p:
            die(f"'{name}' not found. Install poppler:  brew install poppler")
        _TOOLS[name] = p
    return _TOOLS[name]


def run(args, timeout=900):
    r = subprocess.run([str(a) for a in args], capture_output=True, timeout=timeout)
    return r.returncode, r.stdout.decode("utf-8", "replace"), r.stderr.decode("utf-8", "replace")


LIGS = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl", "ﬅ": "st",
        "ﬆ": "st", "": "fi", "": "fl"}   # U+F001/F002: legacy private-use fi/fl glyphs
LIG_RE = re.compile("[ﬀ-ﬆ]")
PUA_RE = re.compile("[-]")


def fold_ligatures(s: str) -> str:
    return PUA_RE.sub("", LIG_RE.sub(lambda m: LIGS[m.group(0)], s))


def norm(s: str, ligatures: str = "fold") -> str:
    """Lowercase alnum skeleton for title matching. ligatures='drop' mimics extractors that lose them."""
    s = fold_ligatures(s) if ligatures == "fold" else PUA_RE.sub("", LIG_RE.sub("", s))
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def slug(s: str, n: int = 28) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:n].strip("-") or "src"


def fmt_pages(pages) -> str:
    ps = sorted(set(pages))
    if not ps:
        return ""
    out, a, b = [], ps[0], ps[0]
    for p in ps[1:]:
        if p == b + 1:
            b = p
            continue
        out.append(f"{a}-{b}" if b > a else f"{a}")
        a = b = p
    out.append(f"{a}-{b}" if b > a else f"{a}")
    return ",".join(out)


def parse_pages(spec: str):
    pages = []
    for part in spec.replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            pages.extend(range(int(a), int(b) + 1))
        else:
            pages.append(int(part))
    return pages


# ---------------------------------------------------------------- registry
def _read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as e:
        die(f"{path} is not valid JSON: {e}")


def load_registry() -> dict:
    reg = _read_json(SOURCES_PATH)
    reg.setdefault("sources", {})
    if USER_SOURCES != SOURCES_PATH:          # plugin: your own additions sit beside the shipped list
        for k, v in _read_json(USER_SOURCES).get("sources", {}).items():
            reg["sources"].setdefault(k, v)
    return reg


def save_registry(reg: dict):
    if USER_SOURCES != SOURCES_PATH:          # never write into the plugin cache: keep only additions
        shipped = _read_json(SOURCES_PATH).get("sources", {})
        reg = {"sources": {k: v for k, v in reg["sources"].items() if k not in shipped}}
    USER_SOURCES.parent.mkdir(parents=True, exist_ok=True)
    tmp = USER_SOURCES.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(reg, indent=1, ensure_ascii=False) + "\n")
    tmp.replace(USER_SOURCES)


def short_src(meta: dict) -> str:
    t = meta.get("short") or meta.get("title") or "?"
    yr = f" {meta['year']}" if meta.get("year") else ""
    return f"{t}{yr} [{meta.get('trust', '?')}]"


# ---------------------------------------------------------------- database
def seed_db():
    """Fresh checkout (e.g. a git worktree): copy an index already built in an enclosing checkout."""
    if DB_PATH.exists() or "KB_DATA" in os.environ or STATE:
        return
    for anc in SKILL_DIR.parents:
        cand = anc / ".claude" / "skills" / SKILL_DIR.name / "data" / "kb.sqlite"
        if cand.is_file() and cand.resolve() != DB_PATH.resolve():
            DATA.mkdir(parents=True, exist_ok=True)
            src = sqlite3.connect(cand.resolve().as_uri() + "?mode=ro", uri=True)
            dst = sqlite3.connect(str(DB_PATH))
            src.backup(dst)
            dst.close()
            src.close()
            print(f"kb: reused the index from {cand} (run 'build' to refresh)", file=sys.stderr)
            return


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS docs(
    num INTEGER PRIMARY KEY, ref TEXT UNIQUE, source TEXT, path TEXT, title TEXT,
    kind TEXT, pages INT, size INT, mtime REAL, status TEXT, built REAL, poffset INT);
CREATE TABLE IF NOT EXISTS toc(ref TEXT, seq INT, level INT, title TEXT, page INT);
CREATE INDEX IF NOT EXISTS toc_ref ON toc(ref, seq);
CREATE TABLE IF NOT EXISTS labels(ref TEXT, page INT, label TEXT, PRIMARY KEY(ref, page)) WITHOUT ROWID;
CREATE VIRTUAL TABLE IF NOT EXISTS pages USING fts5(
    text, head, tokenize='porter unicode61 remove_diacritics 2');
"""


def connect(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(str(path))
    con.execute("PRAGMA journal_mode=DELETE")
    con.executescript(SCHEMA_SQL)
    con.execute("INSERT OR IGNORE INTO meta VALUES('schema', ?)", (SCHEMA,))
    return con


def db_healthy(path: Path) -> bool:
    try:
        con = sqlite3.connect(str(path))
        ok = con.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        con.close()
        return ok
    except sqlite3.DatabaseError:
        return False


def db() -> sqlite3.Connection:
    WDATA.mkdir(parents=True, exist_ok=True)
    seed_db()
    return connect(DB_PATH)


def delete_doc(con, num: int, ref: str):
    con.execute("DELETE FROM pages WHERE rowid BETWEEN ? AND ?", (num * ROW, num * ROW + ROW - 1))
    con.execute("DELETE FROM toc WHERE ref=?", (ref,))
    con.execute("DELETE FROM labels WHERE ref=?", (ref,))
    con.execute("DELETE FROM docs WHERE num=?", (num,))


def upsert_doc(con, ref, source, path, title, kind, pages, size, mtime, status, poffset=None) -> int:
    row = con.execute("SELECT num FROM docs WHERE ref=?", (ref,)).fetchone()
    if row:
        num = row[0]
        con.execute("DELETE FROM pages WHERE rowid BETWEEN ? AND ?", (num * ROW, num * ROW + ROW - 1))
        con.execute("DELETE FROM toc WHERE ref=?", (ref,))
        con.execute("DELETE FROM labels WHERE ref=?", (ref,))
        con.execute(
            "UPDATE docs SET source=?, path=?, title=?, kind=?, pages=?, size=?, mtime=?, status=?, built=?, poffset=? "
            "WHERE num=?", (source, path, title, kind, pages, size, mtime, status, time.time(), poffset, num))
    else:
        cur = con.execute(
            "INSERT INTO docs(ref, source, path, title, kind, pages, size, mtime, status, built, poffset) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (ref, source, path, title, kind, pages, size, mtime, status, time.time(), poffset))
        num = cur.lastrowid
    return num


def doc_by_ref(con, ref: str):
    row = con.execute(
        "SELECT num, ref, source, path, title, kind, pages, status FROM docs WHERE ref=?", (ref,)).fetchone()
    if row:
        return row
    multi = con.execute("SELECT ref, title FROM docs WHERE source=? ORDER BY num LIMIT 6", (ref,)).fetchall()
    if multi:
        die(f"'{ref}' is a multi-document source; use a document ref such as {multi[0][0]} "
            f"(list them with: kb.py toc {ref})")
    die(f"unknown ref '{ref}' (see: kb.py catalog)")


# ------------------------------------------------------------- extraction
OUTLINE_RE = re.compile(r'<(/?)outline>|<item(?:\s+page="(\d+)")?\s*>(.*?)</item>', re.S)


def pdf_npages(path: Path) -> int:
    rc, out, _ = run([tool("pdfinfo"), path], timeout=120)
    m = re.search(r"^Pages:\s+(\d+)", out, re.M)
    return int(m.group(1)) if m else 0


def pdf_outline(path: Path):
    rc, out, _ = run([tool("pdftohtml"), "-xml", "-i", "-q", "-f", "1", "-l", "1", "-stdout", path], timeout=300)
    i = out.find("<outline>")
    if i < 0:
        return []
    entries, depth = [], 0
    for m in OUTLINE_RE.finditer(out, i):
        if m.group(0).endswith("outline>"):
            depth += -1 if m.group(1) == "/" else 1
            if depth == 0:
                break
            continue
        title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", m.group(3)))).strip()
        if title:
            entries.append((depth, title, int(m.group(2)) if m.group(2) else None))
    # a bookmark without a page (e.g. a chapter whose link is broken) starts where its next entry does
    nxt = None
    for k in range(len(entries) - 1, -1, -1):
        d, t, p = entries[k]
        if p is None and nxt is not None:
            entries[k] = (d, t, nxt)
        nxt = entries[k][2] if entries[k][2] is not None else nxt
    return entries


def pdf_texts(path: Path, npages: int):
    rc, out, err = run([tool("pdftotext"), "-enc", "UTF-8", "-q", path, "-"], timeout=1800)
    parts = out.split("\f")
    parts = parts[:npages] + [""] * max(0, npages - len(parts))
    return parts


BOILER = re.compile(
    r"^(?:https?://\S*libretexts\.org/@go/page/\d+|Access for free at openstax\.org|"
    r"This content is available for free at \S+)\s*$", re.M | re.I)


def clean(t: str) -> str:
    t = fold_ligatures(t.replace("\r", "").replace("­", ""))
    t = re.sub(r"(\w)-\n([a-z])", r"\1\2", t)
    t = BOILER.sub("", t)
    t = re.sub(r"[ \t ]+", " ", t)
    t = re.sub(r" *\n *", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


NUM_EDGE = re.compile(r"^(\d{1,4})\b|\b(\d{1,4})$")
PAGE_WORD = re.compile(r"\bpage\s+(\d{1,4})\b", re.I)
LT_LABEL = re.compile(r"^((?:\d+|[A-Z])\.(?:\d+|E)\.\d+)(?:\s+https?://\S+)?$")   # LibreTexts 1.5.4
DASH_LABEL = re.compile(r"^(\d{1,2}-\d{1,3})$|^(\d{1,2}-\d{1,3})\s|\s(\d{1,2}-\d{1,3})$")  # chapter-page 3-28


def edge_lines(t: str, k: int = 3):
    lines = [l.strip() for l in t.splitlines() if l.strip()]
    return lines if len(lines) <= 2 * k else lines[:k] + lines[-k:]


def detect_labels(texts):
    """Map pdf page -> printed page label. Returns (labels, dominant_offset)."""
    n = len(texts)
    if n < 8:
        return {}, None
    cands, lt, dash = [], {}, {}
    for i, t in enumerate(texts, start=1):
        offs = set()
        for line in edge_lines(t):
            m = LT_LABEL.match(line)
            if m:
                lt[i] = m.group(1)
                continue
            m = DASH_LABEL.search(line)
            if m:
                dash.setdefault(i, next(g for g in m.groups() if g))
            for m in NUM_EDGE.finditer(line):
                v = int(m.group(1) or m.group(2))
                if 1 <= v <= n + 60:
                    offs.add(i - v)
            for m in PAGE_WORD.finditer(line):
                offs.add(i - int(m.group(1)))
        cands.append(offs)
    if len(lt) >= max(5, n // 5):
        return lt, None
    if len(dash) >= max(5, n // 5):
        return dash, None
    cnt = Counter(o for s in cands for o in s)
    if not cnt:
        return {}, None
    best, freq = cnt.most_common(1)[0]
    if freq < max(4, 0.25 * n):
        return {}, None
    offs = [None] * (n + 1)
    for i in range(1, n + 1):
        if best in cands[i - 1]:
            offs[i] = best
    for i in range(1, n + 1):  # local shifts (e.g. unnumbered plates inserted)
        if offs[i] is None:
            for o in sorted(cands[i - 1]):
                near = sum(1 for j in range(max(1, i - 8), min(n, i + 8) + 1)
                           if j != i and o in cands[j - 1])
                if near >= 3:
                    offs[i] = o
                    break
    last = None
    for i in range(1, n + 1):
        if offs[i] is None:
            offs[i] = last
        else:
            last = offs[i]
    labels = {i: str(i - offs[i]) for i in range(1, n + 1) if offs[i] is not None and i - offs[i] >= 1}
    return labels, best


def resolve_toc_file(tsv: Path, texts, labels, offset):
    """TOC override: lines 'level<TAB>page<TAB>title'. page = p123 (pdf page) | 123 (printed) | ? (find title)."""
    lab2pdf = {}
    for p, lab in sorted(labels.items()):
        lab2pdf.setdefault(lab, p)
    start, rows = 1, []
    for raw in tsv.read_text().splitlines():
        if raw.startswith("#"):
            m = re.match(r"#\s*start:\s*(\d+)", raw)
            if m:
                start = int(m.group(1))
            continue
        parts = raw.split("\t")
        if len(parts) >= 3 and parts[0].strip().isdigit():
            rows.append((int(parts[0]), parts[1].strip(), parts[2].strip()))
    entries, cursor, missing = [], None, []
    for idx, (level, spec, title) in enumerate(rows):
        following = [t for _, _, t in rows[idx + 1: idx + 4]]
        page = None
        if re.fullmatch(r"p\d+", spec):
            page = int(spec[1:])
        elif spec != "?":
            page = lab2pdf.get(spec)
            if page is None and spec.isdigit() and offset is not None:
                page = int(spec) + offset
        if page is None:
            page = find_title(texts, title, cursor or start, following)
        if page is None:
            missing.append(title)
        else:
            cursor = page
        entries.append((level, title, page))
    return entries, missing


def find_title(texts, title, start, following=()):
    """First page from `start` with a line matching `title`. Pages that also list two of the
    next titles (contents / chapter-overview pages) are skipped unless nothing else matches."""
    nts = {norm(title), norm(title, "drop")} - {""}
    if not nts:
        return None
    nfol = [x for x in (norm(f) for f in following) if x]
    fallback = None
    for i in range(max(1, start), len(texts) + 1):
        page = texts[i - 1]
        hit = any(heading_match(nl, nt) for line in page.splitlines()
                  for nl in {norm(line), norm(line, "drop")} if nl for nt in nts)
        if not hit:
            continue
        if len(nfol) >= 2:
            np_ = norm(page)
            if sum(1 for f in nfol if f in np_) >= 2:
                fallback = fallback or i
                continue
        return i
    return fallback


def heading_match(nl: str, nt: str) -> bool:
    """Line equals the title, extends it slightly (page number etc.), or is its wrapped first part."""
    return (nl == nt or (nl.startswith(nt) and len(nl) <= len(nt) + 12)
            or (len(nl) >= 0.6 * len(nt) and len(nl) >= 12 and nt.startswith(nl)))


def page_heads(toc, npages):
    """Breadcrumb 'parent > deepest' for every page, from TOC entries at a sensible depth."""
    lv_count = Counter(lv for lv, _, p in toc if p)
    maxlv, cum = 1, 0
    for lv in sorted(lv_count):
        cum += lv_count[lv]
        maxlv = lv
        if cum >= npages / 15 or lv >= 3:
            break
    ents = sorted(((p, i, lv, t) for i, (lv, t, p) in enumerate(toc) if p and lv <= maxlv),
                  key=lambda x: (x[0], x[1]))
    heads, cur, j = [""] * (npages + 1), {}, 0
    for p in range(1, npages + 1):
        while j < len(ents) and ents[j][0] <= p:
            _, _, lv, t = ents[j]
            cur[lv] = t
            for k in [k for k in cur if k > lv]:
                del cur[k]
            j += 1
        if cur:
            levels = sorted(cur)
            deep = cur[levels[-1]]
            heads[p] = f"{cur[levels[-2]]} › {deep}" if len(levels) > 1 else deep
    return heads


def extract(plan: dict) -> dict:
    path = Path(plan["path"])
    res = {"error": None}
    try:
        size = path.stat().st_size
        if size == 0:
            res["error"] = "empty file (0 bytes) - re-download it"
            return res
        n = pdf_npages(path)
        if n == 0:
            res["error"] = "pdfinfo could not read it (damaged or encrypted PDF)"
            return res
        texts = pdf_texts(path, n)
        res["npages"] = n
        res["outline"] = pdf_outline(path) if plan["kind"] != "transcript" else []
        res["labels"], res["offset"] = detect_labels(texts)
        tsv = toc_file(plan["ref"])
        res["toc_missing"] = []
        if tsv.exists():
            res["outline"], res["toc_missing"] = resolve_toc_file(tsv, texts, res["labels"], res["offset"])
        res["texts"] = [clean(t) for t in texts]
        chars = sum(len(t) for t in res["texts"])
        if chars < 200 * n * 0.2:
            res["warn"] = "little or no text layer (scanned?) - OCR needed for full search"
    except subprocess.TimeoutExpired:
        res["error"] = "timed out extracting text"
    except Exception as e:  # keep the build going
        res["error"] = f"{type(e).__name__}: {e}"
    return res


# ---------------------------------------------------------------- discovery
OCW_RANK = {"Lecture Notes": 0, "Problem-solving Notes": 1, "Problem Sets": 2,
            "Problem Set Solutions": 3, "Exams": 4, "Exam Solutions": 4}


def ocw_docs(course: Path):
    metas, tr_of = [], {}
    for d in sorted((course / "resources").iterdir()):
        f = d / "data.json"
        if not f.is_file():
            continue
        try:
            j = json.loads(f.read_text())
        except Exception:
            continue
        metas.append(j)
        for tr in ((j.get("video_files") or {}).get("video_transcript_resources") or []):
            fn = os.path.basename(tr.get("file") or "")
            if fn:
                tr_of[fn] = (j.get("title") or "", j.get("parent_title") or "")
    items, seen = [], set()
    for j in metas:
        fn = os.path.basename(j.get("file") or "")
        if not fn.lower().endswith(".pdf"):
            continue
        local = course / "static_resources" / fn
        if not local.exists() or fn in seen:
            continue
        title = (j.get("title") or fn).strip()
        types = j.get("learning_resource_types") or []
        if title.lower().startswith("3play"):
            if fn not in tr_of:
                continue
            vt, pt = tr_of[fn]
            title = f"Transcript: {vt}" + (f" ({pt})" if pt and pt != vt else "")
            kind, rank = "transcript", 9
        else:
            kind = ", ".join(types) or "document"
            rank = min([OCW_RANK.get(t, 6) for t in types] or [6])
            title = f"{title} [{kind}]"
        seen.add(fn)
        items.append((rank, title.lower(), fn, title, kind, local))
    items.sort()
    return [(str(i), t, k, p) for i, (_, _, _, t, k, p) in enumerate(items, start=1)]


def discover(reg: dict):
    """Return (plans, registry_changed). A plan = one PDF document to index."""
    srcs, changed = reg["sources"], False
    by_path = {v.get("path"): k for k, v in srcs.items()}
    courses = {}
    for sr in LIB.rglob("static_resources"):
        cd = sr.parent
        if (cd / "resources").is_dir() and (cd / "data.json").is_file() and not _own_file(cd):
            rel = cd.relative_to(LIB).as_posix()
            sid = by_path.get(rel)
            if not sid:
                sid = unique_id(slug(cd.name, 20), srcs)
                srcs[sid] = {"path": rel, "kind": "ocw", "title": cd.name, "trust": "?", "subjects": [],
                             "vetted": False}
                by_path[rel], changed = sid, True
            courses[cd.resolve()] = sid
    plans = []
    for cd, sid in courses.items():
        for n, title, kind, p in ocw_docs(cd):
            plans.append({"ref": f"{sid}.{n}", "source": sid, "path": str(p), "title": title, "kind": kind})
    for pdf in sorted(LIB.rglob("*.pdf")):
        if _own_file(pdf) or any(part.startswith(".") for part in pdf.relative_to(LIB).parts):
            continue
        if any(cd in pdf.resolve().parents for cd in courses):
            continue
        rel = pdf.relative_to(LIB).as_posix()
        sid = by_path.get(rel)
        if not sid:
            sid = unique_id(slug(pdf.stem), srcs)
            srcs[sid] = {"path": rel, "title": pdf.stem, "trust": "?", "subjects": [], "vetted": False}
            by_path[rel], changed = sid, True
        plans.append({"ref": sid, "source": sid, "path": str(pdf),
                      "title": srcs[sid].get("title") or pdf.stem, "kind": "book"})
    return plans, changed


def unique_id(base: str, srcs: dict) -> str:
    sid, i = base, 2
    while sid in srcs:
        sid, i = f"{base}-{i}", i + 1
    return sid


# ------------------------------------------------------------------ notes
def note_title(text: str, stem: str) -> str:
    m = re.search(r"^topic:\s*(.+)$", text, re.M) or re.search(r"^#\s+(.+)$", text, re.M)
    return m.group(1).strip() if m else stem


def sync_notes(con):
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    files = {}
    for d in reversed(NOTE_DIRS):             # your notes override shipped ones of the same name
        files.update({f"note:{p.stem}": p for p in d.glob("*.md") if p.name.lower() != "readme.md"})
    have = {r: (n, m) for r, n, m in con.execute("SELECT ref, num, mtime FROM docs WHERE source='notes'")}
    dirty = False
    for ref in set(have) - set(files):
        delete_doc(con, have[ref][0], ref)
        dirty = True
    for ref, p in files.items():
        st = p.stat()
        if ref in have and abs((have[ref][1] or 0) - st.st_mtime) < 1e-6:
            continue
        text = p.read_text(errors="replace")
        title = note_title(text, p.stem)
        num = upsert_doc(con, ref, "notes", str(p), title, "note", 1, st.st_size, st.st_mtime, "ok")
        con.execute("INSERT INTO pages(rowid, text, head) VALUES(?,?,?)", (num * ROW + 1, text, title))
        dirty = True
    if dirty:
        con.commit()


# ------------------------------------------------------------------ errata
def load_errata():
    out = {}
    if ERRATA_PATH.exists():
        for line in ERRATA_PATH.read_text().splitlines()[1:]:
            parts = line.split("\t")
            if len(parts) >= 4 and parts[1].isdigit():
                out.setdefault((parts[0], int(parts[1])), []).append(f"{parts[3]} ({parts[2]})")
    return out


# ================================================================ commands
def cmd_build(a):
    """Builds into a working copy and swaps it in at the end, so an interrupted build
    never damages the index that searches are using."""
    reg = load_registry()
    plans, reg_changed = discover(reg)
    WDATA.mkdir(parents=True, exist_ok=True)
    seed_db()
    work = WDATA / "kb.sqlite.building"
    for f in (work, WDATA / "kb.sqlite.building-journal"):
        if f.exists():
            f.unlink()
    if DB_PATH.exists() and (not a.force or a.only):   # --force --only rebuilds just those
        if db_healthy(DB_PATH):
            shutil.copy2(DB_PATH, work)
        else:
            print("existing index is damaged - rebuilding it from scratch")
    con = connect(work)
    have = {r: (n, s, m, b) for r, n, s, m, b in
            con.execute("SELECT ref, num, size, mtime, built FROM docs WHERE source!='notes'")}
    want = {p["ref"] for p in plans}
    for ref in set(have) - want:
        delete_doc(con, have[ref][0], ref)
        print(f"removed  {ref} (file gone)")
    con.commit()
    only = set(a.only.split(",")) if a.only else None
    todo = []
    for p in plans:
        if only and p["source"] not in only and p["ref"] not in only:
            continue
        st = Path(p["path"]).stat()
        h = have.get(p["ref"])
        tsv = toc_file(p["ref"])
        toc_newer = h is not None and tsv.exists() and tsv.stat().st_mtime > (h[3] or 0)
        if a.force or h is None or h[1] != st.st_size or abs((h[2] or 0) - st.st_mtime) > 1e-6 or toc_newer:
            p["size"], p["mtime"] = st.st_size, st.st_mtime
            todo.append(p)
    t0, done, pages_total = time.time(), 0, 0
    print(f"library: {LIB}\nto index: {len(todo)} of {len(plans)} documents")
    with cf.ThreadPoolExecutor(max_workers=a.jobs) as ex:
        futs = {ex.submit(extract, p): p for p in todo}
        for fut in cf.as_completed(futs):
            p, r = futs[fut], fut.result()
            done += 1
            if r.get("error"):
                upsert_doc(con, p["ref"], p["source"], p["path"], p["title"], p["kind"], 0,
                           p["size"], p["mtime"], "error: " + r["error"])
                con.commit()
                print(f"[{done}/{len(todo)}] ERROR {p['ref']}: {r['error']}")
                continue
            n, texts = r["npages"], r["texts"]
            num = upsert_doc(con, p["ref"], p["source"], p["path"], p["title"], p["kind"], n,
                             p["size"], p["mtime"], "ok" if not r.get("warn") else "warn: " + r["warn"],
                             r.get("offset"))
            toc = r["outline"]
            con.executemany("INSERT INTO toc VALUES(?,?,?,?,?)",
                            [(p["ref"], i, lv, t, pg) for i, (lv, t, pg) in enumerate(toc)])
            con.executemany("INSERT INTO labels VALUES(?,?,?)",
                            [(p["ref"], pg, lab) for pg, lab in r["labels"].items()])
            heads = page_heads(toc, n) if toc else [""] * (n + 1)
            if p["kind"] != "book":
                heads = [p["title"] if not h else f"{p['title']} › {h}" for h in heads]
            con.executemany("INSERT INTO pages(rowid, text, head) VALUES(?,?,?)",
                            [(num * ROW + i, texts[i - 1], heads[i]) for i in range(1, n + 1)])
            con.commit()
            pages_total += n
            extra = f" | TOC titles not found: {len(r['toc_missing'])}" if r.get("toc_missing") else ""
            warn = f" | WARN {r['warn']}" if r.get("warn") else ""
            if p["kind"] == "book" or a.verbose:
                print(f"[{done}/{len(todo)}] {p['ref']}: {n} pages, toc {len(toc)}, "
                      f"labels {len(r['labels'])}{extra}{warn}")
    sync_notes(con)
    if reg_changed:
        save_registry(reg)
        print("sources.json: new sources added (vetted=false) - review them with: kb.py catalog --unvetted")
    con.execute("INSERT INTO pages(pages) VALUES('optimize')")
    con.commit()
    con.close()
    for f in (WDATA / "kb.sqlite-wal", WDATA / "kb.sqlite-shm", WDATA / "kb.sqlite-journal"):
        if f.exists():
            f.unlink()
    os.replace(work, DB_PATH)
    print(f"done: {done} documents, {pages_total} pages in {time.time() - t0:.0f}s -> {DB_PATH}")


STOP = set("""a an and are as at be been but by can could did do does for from has have how i if in into is it
its me my of on or our should so than that the their then there these this those to under use used using was we
were what when where which while who why will with would you your about between vs versus explain give find show
tell need want please""".split())


def fts_expr(q: str, op: str) -> str:
    terms = []
    for ph in re.findall(r'"([^"]+)"', q):
        toks = re.findall(r"\w+", ph)
        if toks:
            terms.append('"' + " ".join(toks) + '"')
    rest = re.findall(r"\w+", re.sub(r'"[^"]*"', " ", q))
    keep = [t for t in rest if t.lower() not in STOP] or rest
    terms += [f'"{t}"' for t in keep]
    seen, out = set(), []
    for t in terms:
        if t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return f" {op} ".join(out)


def allowed_nums(con, reg, spec):
    if not spec:
        return None
    want = {s.strip().lower() for s in spec.split(",") if s.strip()}
    srcs = reg["sources"]
    ids = {sid for sid, m in srcs.items()
           if sid.lower() in want or want & {s.lower() for s in m.get("subjects", [])}}
    if "notes" in want:
        ids.add("notes")
    refs = {w for w in want if "." in w or w.startswith("note:")}
    nums = [n for n, s, r in con.execute("SELECT num, source, ref FROM docs")
            if s in ids or r.lower() in refs]
    if not nums:
        die(f"--in '{spec}' matched no source id or subject (see: kb.py catalog)")
    return nums


def cmd_search(a):
    con, reg = db(), load_registry()
    sync_notes(con)
    if not con.execute("SELECT 1 FROM docs WHERE status='ok' AND source!='notes' LIMIT 1").fetchone():
        die("index is empty - run: kb.py build")
    docs = {n: (r, s, k) for n, r, s, k in con.execute("SELECT num, ref, source, kind FROM docs")}
    nums = allowed_nums(con, reg, a.within)
    errata = load_errata()
    labels_cache = {}
    srcs = reg["sources"]
    for qi, q in enumerate(a.query):
        e_and, e_or = fts_expr(q, "AND"), fts_expr(q, "OR")
        if len(a.query) > 1:
            print(f"### {q}")
        if not e_or:
            print("no searchable terms in query")
            continue
        hits, and_ids = [], set()
        if not a.any:
            hits = fts_rows(con, e_and, nums)
            and_ids = {h[0] for h in hits}
        if a.any or (e_or != e_and and len(group_hits(hits, docs, srcs)) < a.n):
            hits += [h for h in fts_rows(con, e_or, nums) if h[0] not in and_ids]
        groups = group_hits(hits, docs, srcs)
        for g in groups:
            g["partial"] = bool(and_ids or not a.any) and not a.any and \
                not any(g["num"] * ROW + p in and_ids for p in g["pages"])
        uniq, seen = [], {}
        for g in sorted(groups, key=lambda g: (g["partial"], g["score"])):
            key = re.sub(r"\W+", "", g["snip"].lower())[:160]
            if key in seen:      # same passage in another document (e.g. a lecture and its clip)
                seen[key]["also"].append(g["ref"])
                continue
            g["also"] = []
            seen[key] = g
            uniq.append(g)
        groups = uniq[: a.n]
        if not groups:
            print("no hits - try synonyms, a broader term, or --any")
            continue
        used, partial = [], False
        for i, g in enumerate(groups, 1):
            ref = g["ref"]
            if ref not in labels_cache:
                labels_cache[ref] = dict(con.execute("SELECT page, label FROM labels WHERE ref=?", (ref,)))
            first = min(g["pages"])
            lab = labels_cache[ref].get(first)
            pr = f" [pr.{lab}]" if lab and lab != str(first) else ""
            err = " ⚠erratum" if any((ref, p) in errata for p in g["pages"]) else ""
            loc = "" if g["src"] == "notes" else f" p.{fmt_pages(g['pages'])}{pr}"
            head = g["head"] or "(no section info)"
            mark = "~" if g["partial"] else ""
            partial = partial or g["partial"]
            also = f" (same text also in {', '.join(g['also'][:3])})" if g["also"] else ""
            print(f"[{i}{mark}] {ref}{loc} · {head} ({len(g['pages'])}){err}{also}")
            snip = re.sub(r"\s+", " ", g["snip"]).strip()
            print(f"    {snip[:260]}")
            if g["src"] not in used:
                used.append(g["src"])
        legend = " | ".join(f"{s}={short_src(srcs[s])}" for s in used if s in srcs and s != "notes")
        if legend:
            print(f"  sources: {legend}")
        if partial:
            print("  [n~] = matches only some of the query terms")
        if qi < len(a.query) - 1:
            print()


def fts_rows(con, expr, nums, limit=400):
    sql = ("SELECT rowid, bm25(pages, 1.0, 2.0), snippet(pages, 0, '«', '»', '…', 16), head "
           "FROM pages WHERE pages MATCH ?")
    if nums is not None:
        sql += f" AND (rowid / {ROW}) IN ({','.join(map(str, nums))})"
    sql += f" ORDER BY 2 LIMIT {int(limit)}"
    try:
        return con.execute(sql, (expr,)).fetchall()
    except sqlite3.OperationalError as e:
        die(f"bad query {expr!r}: {e}")


LOW_SECTIONS = {"chapter review", "review", "review questions", "exercises", "problems", "additional problems",
                "challenge problems", "conceptual questions", "summary", "key terms", "answer key",
                "check your understanding", "homework", "questions"}
NAV_SECTIONS = {"contents", "table of contents", "index", "glossary", "bibliography", "references", "preface",
                "acknowledgments", "acknowledgements", "about the authors", "licensing"}


def section_weight(head: str) -> float:
    """Explanations beat exercise/review pages; navigation pages (contents, index) rank last."""
    d = re.sub(r"\[.*?\]", "", (head or "").rsplit("›", 1)[-1])
    d = re.sub(r"^[\dA-Z]+(?:\.[\dA-Z]+)*[:.]?\s+", "", d.strip()).lower().strip()
    if d in NAV_SECTIONS or d.startswith("index"):
        return 0.3
    if d in LOW_SECTIONS or "(exercises)" in d or d.startswith(("problem set", "answer", "solutions to", "quiz")):
        return 0.6
    return 1.0


def group_hits(rows, docs, srcs):
    buckets = {}
    for rowid, s, snip, head in rows:
        num, page = divmod(rowid, ROW)
        d = docs.get(num)
        if not d:
            continue
        ref, source, kind = d
        w = float(srcs.get(source, {}).get("weight", 1.0)) * (0.6 if kind == "transcript" else 1.0)
        w *= section_weight(head)
        buckets.setdefault((num, head), []).append((page, s * w, snip, ref, source))
    groups = []
    for (num, head), items in buckets.items():
        items.sort()
        run_ = [items[0]]
        for it in items[1:] + [None]:
            if it is not None and it[0] - run_[-1][0] <= 3:
                run_.append(it)
                continue
            best = min(run_, key=lambda x: x[1])
            c = len(run_)
            score = best[1] * (1 + 0.12 * math.log2(c))
            if best[4] == "notes":
                score *= 1.6
            groups.append({"num": num, "ref": best[3], "src": best[4], "head": head,
                           "pages": [x[0] for x in run_], "snip": best[2], "score": score})
            if it is not None:
                run_ = [it]
    groups.sort(key=lambda g: g["score"])
    return groups


def cmd_toc(a):
    con, reg = db(), load_registry()
    multi = con.execute("SELECT ref, title, pages, status FROM docs WHERE source=? AND ref!=source ORDER BY num",
                        (a.ref,)).fetchall()
    if multi:
        pat = a.grep.lower() if a.grep else None
        rows = [r for r in multi if not pat or pat in r[1].lower()]
        rows.sort(key=lambda r: int(r[0].rsplit(".", 1)[-1]) if r[0].rsplit(".", 1)[-1].isdigit() else 0)
        for ref, title, n, st in rows[: a.limit]:
            print(f"{ref:<12} {title} ({n}pp)" + ("" if st == "ok" else f" [{st}]"))
        if len(rows) > a.limit:
            print(f"... {len(rows) - a.limit} more (use --grep or --limit)")
        return
    d = doc_by_ref(con, a.ref)
    toc = con.execute("SELECT level, title, page FROM toc WHERE ref=? ORDER BY seq", (a.ref,)).fetchall()
    if not toc:
        print(f"{a.ref}: no table of contents (search it instead, or add {TOC_DIRS[0]}/{a.ref}.tsv)")
        return
    labels = dict(con.execute("SELECT page, label FROM labels WHERE ref=?", (a.ref,))) if a.printed else {}
    if a.grep:
        pat = a.grep.lower()
        chapter, shown = None, set()
        for i, (lv, t, p) in enumerate(toc):
            if lv == 1:
                chapter = i
            if pat in t.lower():
                if chapter is not None and chapter not in shown and chapter != i:
                    lv0, t0, p0 = toc[chapter]
                    print(f"{t0} — p{p0}")
                    shown.add(chapter)
                print(f"{'  ' * (lv - 1)}{t} — p{p}{fmt_label(labels, p)}")
                shown.add(i)
        if not shown:
            print(f"no TOC entry contains '{a.grep}' - try kb.py search")
        return
    n = 0
    for lv, t, p in toc:
        if lv <= a.depth:
            print(f"{'  ' * (lv - 1)}{t} — p{p}{fmt_label(labels, p)}")
            n += 1
            if n >= a.limit:
                print(f"... truncated at {a.limit} lines (use --grep, --depth 1, or --limit)")
                break


def fmt_label(labels, p):
    lab = labels.get(p) if p else None
    return f" (pr.{lab})" if lab and lab != str(p) else ""


def cmd_read(a):
    con, reg = db(), load_registry()
    if a.ref.startswith("note:"):
        sync_notes(con)
    num, ref, source, path, title, kind, npages, status = doc_by_ref(con, a.ref)
    pages = [1] if ref.startswith("note:") else parse_pages(a.pages or "")
    if not pages:
        die("give pages, e.g. 612 or 612-614 or 612,618")
    if len(pages) > a.max_pages:
        die(f"{len(pages)} pages requested; limit is {a.max_pages} per call (use --max-pages to raise)")
    bad = [p for p in pages if p < 1 or p > (npages or 0)]
    if bad:
        die(f"{ref} has {npages} pages; out of range: {bad}")
    labels = dict(con.execute("SELECT page, label FROM labels WHERE ref=?", (ref,)))
    errata = load_errata()
    terms = [t.strip().lower() for t in re.split(r"[,;|]", a.focus or "") if t.strip()]
    meta = reg["sources"].get(source, {})
    if not ref.startswith("note:"):
        print(f"# {ref}: {short_src(meta) if meta else title}")
    out_chars = 0
    for p in pages:
        row = con.execute("SELECT text, head FROM pages WHERE rowid=?", (num * ROW + p,)).fetchone()
        text, head = (row or ("", ""))
        if a.layout:
            _, text, _ = run([tool("pdftotext"), "-layout", "-enc", "UTF-8", "-q", "-f", p, "-l", p, path, "-"])
            text = re.sub(r"\n{3,}", "\n\n", text.rstrip())
        lab = labels.get(p)
        hdr = f"=== {ref} p.{p}" + (f" (pr.{lab})" if lab and lab != str(p) else "") + (f" · {head}" if head else "")
        body = text
        if terms:
            body = focus_lines(text, terms, a.context)
            if not body:
                body = f"(no line on this page contains: {', '.join(terms)})"
        chunk = hdr + "\n" + body.strip() + "\n"
        for e in errata.get((ref, p), []):
            chunk += f"⚠ ERRATUM recorded for this page: {e}\n"
        if out_chars + len(chunk) > a.max_chars:
            room = max(0, a.max_chars - out_chars)
            print(chunk[:room] + f"\n[truncated at {a.max_chars} chars - narrow with --focus or fewer pages]")
            return
        out_chars += len(chunk)
        print(chunk)


def focus_lines(text, terms, ctx):
    lines = text.splitlines()
    hit = [i for i, l in enumerate(lines) if any(t in l.lower() for t in terms)]
    if not hit:
        return ""
    spans = []
    for i in hit:
        a, b = max(0, i - ctx), min(len(lines) - 1, i + ctx)
        if spans and a <= spans[-1][1] + 1:
            spans[-1][1] = max(spans[-1][1], b)
        else:
            spans.append([a, b])
    parts = ["\n".join(lines[a:b + 1]) for a, b in spans]
    pre = "…\n" if spans[0][0] > 0 else ""
    post = "\n…" if spans[-1][1] < len(lines) - 1 else ""
    return pre + "\n…\n".join(parts) + post


PARTS = {"top": (0.0, 0.55), "mid": (0.25, 0.80), "bottom": (0.45, 1.0)}


def cmd_render(a):
    con = db()
    num, ref, source, path, title, kind, npages, status = doc_by_ref(con, a.ref)
    if not 1 <= a.page <= (npages or 0):
        die(f"{ref} has {npages} pages")
    RENDER_DIR.mkdir(parents=True, exist_ok=True)
    out = RENDER_DIR / f"{slug(ref, 40)}-p{a.page}{'' if a.part == 'full' else '-' + a.part}"
    cmd = [tool("pdftoppm"), "-f", a.page, "-l", a.page, "-r", a.dpi, "-png", "-singlefile"]
    if a.part != "full":
        _, info, _ = run([tool("pdfinfo"), "-f", a.page, "-l", a.page, path], timeout=60)
        m = re.search(r"size:\s+([\d.]+) x ([\d.]+) pts", info)
        if m:
            w, h = float(m.group(1)) * a.dpi / 72, float(m.group(2)) * a.dpi / 72
            y0, y1 = PARTS[a.part]
            cmd += ["-x", 0, "-y", int(h * y0), "-W", int(w), "-H", int(h * (y1 - y0))]
    rc, _, err = run(cmd + [path, out], timeout=120)
    png = out.with_suffix(".png")
    if rc != 0 or not png.exists():
        die(f"render failed: {err.strip()[:200]}")
    print(png)


def cmd_erratum(a):
    if a.action == "add":
        if not (a.ref and a.page and a.text):
            die('usage: kb.py erratum add REF PAGE "what is wrong -> correct value (source)"')
        con = db()
        doc_by_ref(con, a.ref)
        WDATA.mkdir(parents=True, exist_ok=True)
        new = not ERRATA_PATH.exists()
        with ERRATA_PATH.open("a") as f:
            if new:
                f.write("ref\tpage\tdate\tissue\n")
            f.write(f"{a.ref}\t{int(a.page)}\t{dt.date.today().isoformat()}\t{a.text.replace(chr(9), ' ')}\n")
        print(f"recorded erratum for {a.ref} p.{a.page}")
    else:
        e = load_errata()
        rows = sorted((r, p, x) for (r, p), xs in e.items() for x in xs if not a.ref or r == a.ref)
        for r, p, x in rows:
            print(f"{r} p.{p}: {x}")
        if not rows:
            print("no errata recorded")


def cmd_catalog(a):
    con, reg = db(), load_registry()
    stats = {}
    for s, n, pg, st in con.execute("SELECT source, COUNT(*), SUM(pages), "
                                    "SUM(CASE WHEN status='ok' THEN 0 ELSE 1 END) FROM docs GROUP BY source"):
        stats[s] = (n, pg or 0, st)
    for sid, m in sorted(reg["sources"].items(), key=lambda kv: (kv[1].get("group", "~"), kv[0])):
        if a.unvetted and m.get("vetted", False):
            continue
        n, pg, bad = stats.get(sid, (0, 0, 0))
        docs = f"{n} docs, " if n > 1 else ""
        state = "" if n and not bad else (" NOT INDEXED" if not n else f" {bad} problem(s)")
        line = f"{sid:<15} [{m.get('trust', '?')}] {m.get('title', '?')} — {m.get('authors', '?')}; "
        line += f"{m.get('edition') or m.get('year', '')} ({docs}{pg}pp){state} · {','.join(m.get('subjects', []))}"
        print(line)
        if a.long:
            for k in ("path", "license", "home", "note"):
                if m.get(k):
                    print(f"{'':<17}{k}: {m[k]}")
    if a.long:
        print("\ntrust: A = major academic publisher/institution or peer-reviewed open text; "
              "B = reputable educator/engineer, self/platform-published; C = vendor or informal material. "
              "Every grade still needs verification of design-critical facts.")


def cmd_status(a):
    con, reg = db(), load_registry()
    for t in ("pdftotext", "pdftohtml", "pdfinfo", "pdftoppm"):
        tool(t)
    plans, _ = discover(load_registry())
    have = {r: (s, m, st) for r, s, m, st in con.execute("SELECT ref, size, mtime, status FROM docs")}
    new = [p["ref"] for p in plans if p["ref"] not in have]
    changed = []
    for p in plans:
        h = have.get(p["ref"])
        if h:
            st = Path(p["path"]).stat()
            if h[0] != st.st_size or abs((h[1] or 0) - st.st_mtime) > 1e-6:
                changed.append(p["ref"])
    n_docs, n_pages = con.execute("SELECT COUNT(*), SUM(pages) FROM docs WHERE source!='notes'").fetchone()
    size = DB_PATH.stat().st_size / 1e6 if DB_PATH.exists() else 0
    print(f"library: {LIB}" + (f"\nstate (plugin install): {STATE}" if STATE else "") + f"\nindex: {DB_PATH} ({size:.0f} MB), {n_docs} docs, {n_pages or 0} pages")
    for ref, st in con.execute("SELECT ref, status FROM docs WHERE status!='ok' ORDER BY ref"):
        print(f"  problem: {ref}: {st}")
    if new:
        print(f"  not indexed yet ({len(new)}): {', '.join(new[:12])}{' ...' if len(new) > 12 else ''} -> kb.py build")
    if changed:
        print(f"  changed since indexing: {', '.join(changed[:12])} -> kb.py build")
    unv = [s for s, m in reg["sources"].items() if not m.get("vetted")]
    if unv:
        print(f"  unvetted sources: {', '.join(unv)} -> vet them and set metadata in {USER_SOURCES}")
    n_notes = con.execute("SELECT COUNT(*) FROM docs WHERE source='notes'").fetchone()[0]
    print(f"notes: {n_notes} in {NOTES_DIR} | errata: {sum(len(v) for v in load_errata().values())}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kb.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search", help="ranked full-text search")
    s.add_argument("query", nargs="+", help='one or more queries; "quoted phrase" supported')
    s.add_argument("-n", type=int, default=8, help="results per query (default 8)")
    s.add_argument("--in", dest="within", help="limit to source ids and/or subjects, comma separated")
    s.add_argument("--any", action="store_true", help="match any term (OR) instead of all terms first")
    s.set_defaults(fn=cmd_search)

    s = sub.add_parser("toc", help="table of contents (or document list of a course)")
    s.add_argument("ref")
    s.add_argument("--grep", help="only entries containing this text (with their chapter)")
    s.add_argument("--depth", type=int, default=2)
    s.add_argument("--printed", action="store_true", help="also show printed page numbers")
    s.add_argument("--limit", type=int, default=150)
    s.set_defaults(fn=cmd_toc)

    s = sub.add_parser("read", help="text of pages, e.g. read up1 612-613 --focus bernoulli")
    s.add_argument("ref")
    s.add_argument("pages", nargs="?", help="612 | 612-614 | 612,618 (pdf page numbers)")
    s.add_argument("--focus", help="comma-separated terms: print only lines near them")
    s.add_argument("--context", type=int, default=4, help="lines of context around focus hits (default 4)")
    s.add_argument("--layout", action="store_true", help="re-extract keeping column layout (tables)")
    s.add_argument("--max-chars", type=int, default=9000)
    s.add_argument("--max-pages", type=int, default=6)
    s.set_defaults(fn=cmd_read)

    s = sub.add_parser("render", help="page to PNG (then view it with the Read tool)")
    s.add_argument("ref")
    s.add_argument("page", type=int)
    s.add_argument("--part", choices=["full", "top", "mid", "bottom"], default="full")
    s.add_argument("--dpi", type=int, default=100)
    s.set_defaults(fn=cmd_render)

    s = sub.add_parser("erratum", help="record/list errors found in sources")
    s.add_argument("action", choices=["add", "list"])
    s.add_argument("ref", nargs="?")
    s.add_argument("page", nargs="?")
    s.add_argument("text", nargs="?")
    s.set_defaults(fn=cmd_erratum)

    s = sub.add_parser("catalog", help="list sources with provenance and trust grade")
    s.add_argument("--unvetted", action="store_true")
    s.add_argument("--long", action="store_true", help="include notes and grade legend")
    s.set_defaults(fn=cmd_catalog)

    s = sub.add_parser("status", help="index health")
    s.set_defaults(fn=cmd_status)

    s = sub.add_parser("build", help="index new/changed PDFs")
    s.add_argument("--force", action="store_true", help="re-index everything")
    s.add_argument("--only", help="comma-separated source ids or refs")
    s.add_argument("--jobs", type=int, default=4)
    s.add_argument("-v", "--verbose", action="store_true")
    s.set_defaults(fn=cmd_build)

    a = ap.parse_args(argv)
    try:
        a.fn(a)
    except sqlite3.DatabaseError as e:
        die(f"index error ({e}). Rebuild it with: kb.py build --force")


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        pass
