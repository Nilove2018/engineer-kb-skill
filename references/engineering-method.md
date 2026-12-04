# Engineering method for research, planning and design

Use for: "help me design / plan / choose / size X", "is X feasible", "what's the best way to measure Y",
project research. The goal is a plan the user can act on: grounded in physics, backed by numbers, with
the risks and the cheapest next experiment made explicit.

## 1. Frame the problem
- Objective and a measurable success criterion ("detect a leak of at least N L/min at P bar within L m",
  not "detect leaks").
- Constraints: environment (temperature, water, dust, vibration, EMI), power source and budget, size,
  cost, safety, timeline, the tools and instruments the user has.
- Interfaces: what the system senses, drives, and talks to.
- Project history: read the project's notes, CLAUDE.md and memory for earlier decisions and approaches
  that failed (and why) before proposing anything.
- Ask only the questions whose answers change the design. Otherwise state the assumption and continue.

## 2. Physics first: feasibility before parts
- Name the governing principles. Search the KB for each phenomenon and its model or equation.
- Back-of-envelope budget with explicit units, verified constants and stated assumptions:
  - Signal: how large is the quantity being sensed, at the sensor, after coupling and losses?
  - Noise and interference: thermal and electronic noise, environmental noise, crosstalk, drift.
    Compute the SNR at the decision point, not just at the sensor.
  - Bandwidth, timing, sampling rate (Nyquist plus margin) and resolution (bits needed for the dynamic
    range).
  - Energy and power, forces and stresses, temperature rise.
- Show the arithmetic, or run a short Python calculation for anything with more than two steps.
- Margins: under ~3× on a well-understood quantity, or under ~10× on an uncertain one, is a risk to
  name. An estimate showing the signal below the noise ends that approach before any money is spent.

## 3. Generate alternatives
- At least 2-3 genuinely different approaches: different physical principles or architectures, not
  three part numbers for the same idea. Include the simplest thing that could work.
- Trade-off table: meets the requirement? (with the number), complexity, cost, development risk, test
  effort, part availability, power.

## 4. Choose and detail
- Signal chain: sensing → conditioning (protection, gain, filtering) → conversion (ADC resolution,
  sample rate, anti-alias filter) → processing → output or actuation. Also the power tree and the
  mechanical/mounting plan.
- Derive component requirements from the budget (gain, noise density, bandwidth, accuracy), then look
  up current parts on the web. Check each candidate's datasheet against the derived requirement, at the
  datasheet's own test conditions.
- Hand schematic and PCB execution to the kicad:* skills.

## 5. Risks and experiments
- Risk register: the unknowns, ranked by impact × likelihood.
- For each top risk, the cheapest experiment that retires it (calculation, simulation, bench test with
  parts on hand), with an explicit pass/fail threshold taken from the budget.
- Order the plan so the riskiest assumption is tested first and cheapest.

## 6. Verification plan
- Acceptance tests mapped to each requirement: setup, instrument, expected value (from the
  calculations), pass threshold.

## Output template
1. Recommendation (2-3 sentences)
2. Requirements and assumptions
3. Physics and feasibility numbers (with sources and verification marks)
4. Options and trade-offs (table)
5. Proposed design (block chain, key derived specs)
6. Risks → first experiments (with pass/fail thresholds)
7. Next steps (checklist)
8. Sources (KB refs and web)
