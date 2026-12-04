# Verification guide

Goal: every number or claim that the user will build on is either confirmed by an independent source,
or clearly labelled with how far it has been checked. Verification costs tokens, so spend them where an
error would cost the user hardware, time or safety.

## 1. Decide how much checking a fact needs

| Situation | Check |
|---|---|
| Concept, definition, qualitative behaviour that matches what you know | Self-check only. Mark ☑ |
| Formula you will calculate with | Self-check: dimensions, limiting cases, a known textbook result. A second book if one is handy. Mark ☑, or ✅ if a second source agrees |
| Value that drives a design decision: constant, material property, sensor or component spec, tolerance, rating | Independent source required (another book, or the web). Mark ✅ |
| Safety (mains, batteries, pressure, heat, lasers, RF exposure), standards and regulations | Primary source required (the standard's publisher, the manufacturer, a regulator). Mark ✅ with a link |
| Source graded C, or the content looks dated (part numbers, "modern" technology, prices) | Web check required. Mark ✅ or 🕑 |
| Book disagrees with you or with another book | Resolve before answering. Mark ⚠ with both values |

Self-check toolkit: units and dimensions on both sides; limiting cases (R→0, f→∞, no damping); order of
magnitude against something known; sign conventions; the conditions behind a tabulated value
(temperature, pressure, frequency, grade, ideal versus real part); whether a rule of thumb is being used
outside its range.

## 2. Where to confirm (prefer primary sources)

- Physical constants and SI units: NIST CODATA (physics.nist.gov/cuu/Constants), BIPM SI Brochure.
- Fluid and thermophysical properties (water, air, gases; density, viscosity, speed of sound vs T and P):
  NIST Chemistry WebBook, fluid properties (webbook.nist.gov).
- Engineering materials (metals, polymers, PVC/CPVC, ceramics): manufacturer technical data, the
  relevant ASTM/ISO standard (e.g. ASTM D1785 for PVC Schedule 40/80/120 pipe, D2241 for SDR-rated PVC
  pipe, D1784 for rigid PVC compounds). Aggregators such as MatWeb or Engineering ToolBox are
  secondary: use them for a quick figure, then say so.
- Electronic components, sensors, transducers: the manufacturer's datasheet (TI, Analog Devices,
  Microchip, ST, Infineon, Murata, TDK, Vishay, Bosch, TE...) plus its application notes (e.g. ADI "MT-"
  tutorials, TI analog app notes). Use the exact part number and the datasheet's test conditions.
- PCB design rules: IPC-2221 (spacing, general design), IPC-2152 (trace current capacity).
- Electrical safety: IEC 62368-1 (ICT/AV equipment), IEC 61010-1 (measurement and lab equipment);
  national wiring codes for mains installations.
- Math, control and robotics derivations: a second textbook or university course notes (MIT OCW and
  similar). These books are already authoritative; check derivations by re-deriving or testing a case
  numerically when the result matters.
- Errata: OpenStax lists errata per book at openstax.org/errata. Lynch & Park (modernrobotics.org),
  Åström & Murray (fbsbook.org), and Lee & Seshia (leeseshia.org) publish errata or updates on their
  book sites.

Search tips: put the exact quantity and its conditions in the query ("speed of sound water 20 C NIST",
"OPA1641 input voltage noise density datasheet"). Batch independent searches in one turn. Open a page
only when the search snippet doesn't settle it.

## 3. Handling a disagreement

1. Check the conditions first. Most "conflicts" are different temperatures, grades, frequency ranges,
   definitions (peak versus RMS, 3 dB versus 6 dB, gauge versus absolute pressure) or approximations.
2. If the conditions match and the book is still wrong, trust the primary or more recent source. Say so
   explicitly in the answer, and record it:
   `kb.py erratum add <ref> <page> "<what is wrong -> correct value (source, date)>"`.
3. If you can't resolve it, give the user both values, the likely reason they differ, and the cheapest
   way to measure it.

## 4. Known caveats of this library

- OpenStax (up1-3, calc1-3, chem2e): inline math often drops out of the text layer (missing symbols,
  "...and is its wavelength"). Render the page before quoting a formula. Tabulated values usually
  assume about 20 °C and 1 atm; check the table caption.
- Kuphaldt, Lessons in Electric Circuits (lec-*), 2006-2010 editions: circuit theory is solid. Part
  numbers, prices, SPICE 2g syntax, vacuum-tube and some "modern" technology remarks are dated. An
  updated online edition lives at allaboutcircuits.com/textbook.
- Camenzind, Designing Analog Chips (2005): principles excellent; process numbers and some device
  figures are dated.
- rf-guide (grade C, vendor eBook): good overview; confirm figures elsewhere.
- cbp2 (Schnick, 2006): informal teaching style. Confirm numbers against up2/up3.
- mit-dyn transcripts are speech-to-text: wording can be garbled. Prefer the course's notes and
  solutions for equations, and use transcripts for intuition.
- intro-eng (LibreTexts 2026): guidance on method and practice; not a technical reference.
- Page numbers: `p.` is the PDF page. Printed numbers (`pr.`) are detected automatically and can be
  missing or approximate in a few books (planning-alg has none).

## 5. Reporting

In the answer, attach a mark to each key fact: ✅ verified · ☑ consistent with Claude's knowledge ·
⚠ discrepancy · 🕑 dated. Cite as `ref p.N (pr.M) §section` plus the web source (site or document name,
and a link when you have one). Never present an unverified number as certain.
