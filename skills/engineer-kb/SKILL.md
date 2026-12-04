---
name: engineer-kb
description: All-rounder engineer knowledge base built on the user's own library of textbooks and an MIT course - physics (mechanics, fluids, waves and sound, heat, E&M, optics), circuits, semiconductors, op-amps and signal conditioning, sensors, ADC/sampling, embedded systems, feedback control, dynamics and vibration, statics, robotics, calculus/ODEs, chemistry. Use it whenever the user asks an engineering, physics, electronics, sensor or control question, or wants to research, size, calculate, design or plan a hardware, electronics or mechanical project (feasibility, approach trade-offs, formulas, constants, design rules), or says "check my books" or asks to verify a technical fact. It finds the exact pages through a local full-text index, reads only those pages, cross-checks them against Claude's own knowledge and the web, and cites book and page. Prefer it over answering from memory whenever numbers, formulas or design decisions matter.
---

# Engineer KB: answer from the user's library, verified

The library (PDFs found by `kb.py status`: `library/` in this skill or in `~/.claude/engineer-kb/` for a
plugin install, or an `all-rounder engineer/` folder above the skill) is indexed page by page with its tables of
contents. Never open or skim whole PDFs: search, then read only the few pages that matter. A typical
lookup costs one search (~400 tokens) and one focused read (~1-2k tokens).

Run every command with the script in this skill's base directory (for example
`.claude/skills/engineer-kb` in a project, or `~/.claude/skills/engineer-kb`):

    python3 <skill-dir>/scripts/kb.py <command> ...

Below, `kb.py` means that full command.
All commands print compact text; `-h` on any command shows its options.

## Workflow

1. **Search.** Put 2-4 phrasings in ONE call; synonyms and abbreviations differ between books:
   `kb.py search "op amp slew rate" "power bandwidth" "large signal response"`
   - A hit reads `[n] ref p.169-171 [pr.161] · Chapter › Section (hits)` and a snippet. `p.` = PDF
     page (use it for read/render), `pr.` = printed page number, `~` = only some terms matched.
   - `--in opamps,lec-semi` or `--in control` limits to source ids or subjects; `-n 12` shows more.
   - Hits named `note:...` are verified notes saved earlier. They rank first. If one answers the
     question, use it (it is already verified) and skip the books.
2. **Navigate if needed.** `kb.py toc <ref> --grep "<word>"` shows where a section starts and ends,
   e.g. to read a whole short section. For the MIT course, `kb.py toc mit-dyn --grep <word>` filters
   its 275 documents by title (52 notes, recitations, problem sets and exams, then transcripts);
   to search their content, use `search ... --in mit-dyn`.
3. **Read narrowly.** `kb.py read <ref> <pages> --focus "term1,term2"` prints only the lines near
   those terms (`--context 4` by default). Widen (`--context 10`, or drop `--focus`) only when the
   explanation is cut off. Six pages per call at most.
   - Equation symbols missing or garbled (common in OpenStax: "...and is its wavelength") or a
     figure needed: `kb.py render <ref> <page> --part top|mid|bottom`, then view the PNG with
     the Read tool (~700 tokens per part, ~1.2k for `--part full`).
   - Tables: add `--layout`.
4. **Verify** (next section). 5. **Answer** with citations. 6. **Save** reusable verified facts as a note.

## Verify before relying on it

Books can be wrong, dated, simplified, or quoted out of context. Match the effort to the stakes:

- **Always** sanity-check the passage against your own knowledge: units and dimensions, limiting
  cases, order of magnitude, the conditions it assumes (temperature, frequency, ideal parts). If it
  disagrees with you, find out why before using it.
- **Confirm independently** when a number or formula drives a design decision (constants, material
  properties, component or sensor specs, safety limits, standards), the source is grade C or dated,
  or anything disagrees. First try another book (one more search), then the web: WebSearch in
  standard mode, all searches batched in one turn. Prefer primary sources: NIST/CODATA, datasheets
  and app notes, standards, university notes, peer-reviewed papers. Use Wikipedia or forums only as
  pointers to those.
- **Pure concepts** that match your knowledge need no web check.

Mark each key fact: ✅ verified (book and an independent source agree) · ☑ matches Claude's knowledge
(not externally checked) · ⚠ discrepancy (give both values, which you trust and why) · 🕑 dated.
If the book is actually wrong, record it so every later search and read flags that page:
`kb.py erratum add <ref> <page> "<what is wrong -> correct value (source)>"`.
Source lists, discrepancy handling, and caveats for these particular books: `references/verification.md`.

## Answer format

Lead with the answer or the plan. End with a compact source list, for example:

    Sources: up1 p.824 (pr.812) Table 17.1, fresh water 1480 m/s ✅ (NIST WebBook, 20 °C: 1482 m/s)
             opamps p.169-171 §5.4 slew rate / power bandwidth ☑

## Planning and design work

For "help me design / plan / choose / size / is X feasible" requests, follow
`references/engineering-method.md`: requirements, physics and feasibility numbers first, at least
two alternatives, trade-offs, risks with the cheapest experiment for each, then the plan. Use the KB
for principles and equations, and the web for current parts, prices and datasheets. Schematic and PCB
work then goes through the kicad:* skills.

## Save what you verified

When a verified fact, derivation or design rule is likely to come up again (project parameters,
material constants, sensor behaviour), write `<topic-slug>.md` in the notes folder that
`kb.py status` prints, from the template in `<skill-dir>/data/notes/README.md`. Notes are searched automatically, rank first, and are
versioned with the repo. Keep them short: facts, conditions, sources, verification marks. Never paste
book text; summarise it.

## Library at a glance (ids for `--in`; trust A academic · B educator · C vendor)

| Area | Best sources |
|---|---|
| Mechanics, fluids (Ch14), oscillations (15), waves (16), sound (17) | up1 |
| Heat & thermo, heat transfer (§1.6), E&M, capacitance, induction, AC, EM waves | up2; cbp2 (intuitive) |
| Optics, quantum, semiconductor physics | up3 |
| Circuit analysis DC / AC | dc-fiore, ac-fiore, lec-dc, lec-ac |
| Diodes, BJT/FET, thyristors, motor drives, PWM | lec-semi |
| Op-amps, signal conditioning, instrumentation amps, active filters, ADC/DAC, regulators, oscillators, 555 | opamps (primary), analog-chips (IC level), lec-semi |
| Sensor signals: thermocouples, strain gauges, 4-20 mA, meters | lec-dc (Electrical Instrumentation Signals, DC Metering) |
| Sensor models, calibration, noise, sampling, aliasing, quantization, embedded I/O, real-time | embedded |
| Robot sensors, vision, localization, SLAM, Kalman | auto-robots, elements-robotics (gentler, hands-on), fbs §8.4 |
| Digital logic, digital comms, ADC/DAC basics | lec-dig |
| Feedback control, PID, frequency response, robustness | fbs |
| Dynamics, vibration, resonance, modal analysis | mit-dyn (course docs), diffeq §2.4-2.6 |
| Statics, structures, friction | statics |
| Kinematics, robot dynamics, motion planning | modern-robotics, planning-alg |
| Calculus, ODE/PDE, Laplace, Fourier series, linear algebra | calc1-3, diffeq |
| Electrochemistry, batteries, corrosion, gases, solutions | chem2e |
| RF basics, modulation (vendor, grade C) | rf-guide; lec-ac (transmission lines) |
| Engineering method, estimation, ethics | intro-eng |
| Tables: wire gauge, colour codes, formulas | lec-ref |

**Not covered, or only in passing.** Go to your own knowledge plus the web, and say so in the
answer: piezo and ultrasonic transducers, acoustic leak detection and NDT, DSP (digital filter design,
FFT and spectral analysis), PCB layout, grounding and EMC, switching power-converter design,
RTD/thermistor details, polymer and pipe material data (e.g. PVC), pipe-flow losses and water hammer,
mechanical design and manufacturing, protocol details (I2C/SPI/UART/CAN).
`kb.py catalog --long` lists every source with edition, license, home page and trust grade.

## Maintenance

- New PDFs in the library: `kb.py build` (incremental, seconds), then `kb.py status`. Vet any
  unvetted source (author, edition, publisher, reputation; a quick web search if unknown) and fill
  its entry in `data/sources.json`.
- First use, no books: `python3 <skill-dir>/scripts/fetch_books.py` downloads the open-licensed
  books (about 1 GB) and lists the few to download by hand. Then `kb.py build`.
- No index in a fresh checkout: inside a git worktree the first command copies it from the main
  checkout automatically; otherwise run `kb.py build` (about 15 s for the whole library). "index error": `kb.py build --force`.
- A book without PDF bookmarks gets a hand-written `data/toc/<id>.tsv` (see the existing ones), then
  `kb.py build`.
- `kb.sqlite` and `renders/` are generated and git-ignored. Never commit book text.
