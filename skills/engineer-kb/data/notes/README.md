# Verified notes

One file per reusable topic, named `<topic-slug>.md` (lowercase, hyphenated). `kb.py search` indexes
these automatically (ref `note:<slug>`) and ranks them above book pages, so a topic verified once is
cheap to reuse. This README is not indexed.

Write a note when a verified fact, derivation or design rule will probably come up again: project
parameters, material constants, sensor behaviour, component limits, worked feasibility numbers. Keep it
short. Summarise in your own words and never paste book text.

## Template

```markdown
---
topic: <one-line topic, e.g. "Speed of sound in water vs temperature">
tags: [<area>, <area>]
verified: <YYYY-MM-DD>
status: verified | partial | disputed
---
## Facts
- <quantity> = <value> <unit> at <conditions>  <✅/☑/⚠/🕑>
## Formula / method
- <equation with symbols defined, validity range>
## Caveats
- <conditions, ranges, assumptions, known disagreements>
## Sources
- <ref> p.<pdf page> (pr.<printed>) §<section>: <what it says>  <mark>
- <web source name>, <link>, accessed <YYYY-MM-DD>: <what it says>
```

When later work changes a value, update the note and add a dated line under Caveats explaining the
change.
