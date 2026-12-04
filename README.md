# Engineer KB: an all-rounder engineer skill for Claude Code

<p>
  <a href="LICENSE"><img alt="License: GPL-3.0" src="https://img.shields.io/badge/License-GPL--3.0-blue.svg"></a>
  <img alt="Claude Code skill" src="https://img.shields.io/badge/Claude%20Code-Skill-7c3aed">
  <img alt="Python 3.9+" src="https://img.shields.io/badge/Python-3.9%2B-3776ab?logo=python&logoColor=white">
  <img alt="Books" src="https://img.shields.io/badge/library-28%20open%20books-16a34a">
</p>

**Answers about physics, electronics, sensors, control, mechanics and maths, backed by real textbooks,
cited to the page and cross-checked against the web.** It also plans hardware projects: physics and
feasibility numbers first, then alternatives, risks and the cheapest experiment for each risk.

Claude does not read whole books. A local full-text index of every page (SQLite FTS5) finds the
1-3 pages that matter. Claude reads only those, checks them against its own knowledge, confirms
design-critical numbers from primary sources (NIST, datasheets, standards), and cites
`book p.N (printed page) §section`. A typical lookup costs about 400 tokens to search and 1-2k to read.

## Contents
- [How it works](#how-it-works)
- [Install](#install)
- [Use](#use)
- [The library](#the-library)
- [What it doesn't cover](#what-it-doesnt-cover)
- [Repository structure](#repository-structure)
- [Add your own books](#add-your-own-books)
- [License](#license)

## How it works

1. **Search.** `kb.py search` ranks pages with BM25. It groups hits by book and section, prefers the
   explaining text over exercise and review pages, and shows PDF and printed page numbers.
2. **Read narrowly.** `kb.py read <book> <pages> --focus "terms"` prints only the lines around those
   terms. If a PDF's text layer loses the equations (common in OpenStax books), `kb.py render`
   turns just that part of the page into an image for Claude to look at.
3. **Verify, depending on the stakes.** Concepts get a sanity check. Values that drive a design are
   confirmed independently. Every fact is marked ✅ verified · ☑ consistent with Claude's knowledge ·
   ⚠ discrepancy · 🕑 dated. Errors found in a book are recorded with `kb.py erratum` and flagged
   on every later lookup.
4. **Remember.** Verified facts are saved as short notes in `data/notes/`. These rank first in later
   searches, so each fact is checked only once.

## Install

Requirements: Python 3.9+ (standard library only) and [poppler](https://poppler.freedesktop.org/)
(`brew install poppler` on macOS, `sudo apt install poppler-utils` on Debian or Ubuntu).

In Claude Code (recommended, works in every project):

```text
/plugin marketplace add Nilove2018/engineer-kb-skill
/plugin install engineer-kb@engineer-kb-skill
```

Then fetch the books (about 1 GB, into `~/.claude/engineer-kb/library`) and build the index (about 15 s):

```bash
S=$(dirname "$(find ~/.claude/plugins -path '*engineer-kb/scripts/kb.py' | head -1)")
python3 "$S/fetch_books.py" && python3 "$S/kb.py" build
```

Or copy `skills/engineer-kb/` into a project's `.claude/skills/` and run the same two scripts there.

## Use

Ask Claude Code an engineering question or a project question, or say "check my books". The skill
triggers on its own; you can also type `/engineer-kb`. Some examples:

- "What's the speed of sound in water at 30 °C, and how much does temperature change a time-of-flight
  reading?"
- "Design the signal chain for a strain-gauge load cell into an ESP32 ADC."
- "Is a 40 kHz ultrasonic leak detector feasible through 10 cm of concrete? Plan the experiments."

The CLI can also be used on its own:

```bash
python3 scripts/kb.py search "instrumentation amplifier CMRR" "bridge amplifier"
python3 scripts/kb.py toc up1 --grep sound
python3 scripts/kb.py read opamps 202-204 --focus "CMRR,gain"
python3 scripts/kb.py render up1 825 --part top
python3 scripts/kb.py catalog --long
```

## The library

29 free, digitally typeset books (not scans) plus the MIT 2.003SC course. Areas covered: university
physics, calculus and ODEs, statics, dynamics and vibration, DC/AC circuits, semiconductors, op-amps
and signal conditioning, embedded systems, feedback control, robotics and motion planning, and
chemistry. See **[BOOKS.md](BOOKS.md)** for authors, editions, licences and download links.

24 of them are mirrored, unmodified, in the
[`books-v1` release](https://github.com/Nilove2018/engineer-kb-skill/releases/tag/books-v1) under their
own Creative Commons or Design Science licences. The other 5 are free to read but not to re-share:
*Feedback Systems*, *Modern Robotics*, *Planning Algorithms*, *Designing Analog Chips* and the
All About Circuits RF guide. Download those from the official pages listed in BOOKS.md. The skill
works without them.

## What it doesn't cover

None of the books cover the following topics, so Claude says it is relying on its own knowledge plus the web:
- piezo and ultrasonic transducers, NDT
- DSP and FFT design
- PCB layout and EMC
- switching converters
- RTDs and thermistors
- polymer material data
- pipe flow and water hammer
- bus protocols

Pull requests that add open books on these topics are welcome.

## Repository structure

```
SKILL.md                     the skill Claude reads (workflow, verification rules, library map)
references/verification.md   where to confirm facts, how to handle discrepancies, caveats per book
references/engineering-method.md   planning method for research and design work
skills/engineer-kb/          the skill (SKILL.md, scripts/, references/, data/)
scripts/kb.py                index, search, read, render, errata, catalog (stdlib + poppler)
scripts/fetch_books.py       downloads the mirrored books into library/
data/sources.json            the catalogue: provenance, licence, trust grade, subjects
data/toc/*.tsv               hand-written tables of contents for PDFs without bookmarks
data/notes/*.md              verified notes (searched first)
library/                     the PDFs (git-ignored)
data/kb.sqlite               the index (generated, git-ignored)
```

## Add your own books

Put any text-based PDF under `library/`, then run `python3 scripts/kb.py build`. It is indexed with
`vetted: false`. Fill in its entry in `data/sources.json` (author, edition, publisher, licence,
trust, subjects). If the PDF has no bookmarks, add a `data/toc/<id>.tsv` (see the existing ones).

## License

The code, skill text and notes are licensed under [GPL-3.0](LICENSE). The books are not covered by
this licence: each one keeps its own copyright and licence, listed in [BOOKS.md](BOOKS.md).
