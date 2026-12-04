---
topic: Speed of sound in air and water vs temperature (time of flight, ultrasonic wavelength)
tags: [acoustics, ultrasonic, sound, time-of-flight, air, water, temperature]
verified: 2026-12-04
status: verified
---
## Facts
- Dry air, 0 °C: 331 m/s  ✅ (Britannica 331.29 m/s; HyperPhysics ideal-gas 331.4 m/s)
- Dry air, 20 °C: 343 m/s  ✅ (square-root law below with 331.3 m/s gives 343.2 m/s)
- Fresh water, 20 °C: 1480 m/s (book)  ✅ (HyperPhysics 1482 m/s, Wikipedia water data ~1481 m/s: within 0.15 %)
- Same book table, other media: sea water 1540, polyethylene 920, aluminium 5120, steel 5960 m/s
  (solids: longitudinal/bulk)  ☑
- Wavelength λ = v / f. At 40 kHz and 20 °C: air 8.6 mm, water 37 mm  ☑ (arithmetic)

## Formula / method
- Ideal gas: v = √(γ·R·T_K / M), γ = adiabatic index (1.4 for air), R = 8.31 J/(mol·K), M = molar mass  ✅
- Air: v = 331 m/s · √(T_K / 273 K) = 331 m/s · √(1 + T_C / 273 °C)  ✅
- Near room temperature, air: dv/dT ≈ +0.6 m/s per °C (≈ +0.17 %/°C). A 10 °C error in the assumed
  air temperature gives ≈ 1.7 % error in a time-of-flight distance.  ✅ (derivative of the square-root
  law, 0.606 m/s/K at 0 °C; matches the published 0.6 m/s per °C rule)
- Water near 20 °C: about +3 m/s per °C; the speed peaks near 74 °C (~1555 m/s), then falls  ☑

## Caveats
- The linear rule v ≈ 331 + 0.6·T_C holds only near room temperature: at 200 °C it gives ~451 m/s
  against 436 m/s from the square-root law. Use the square-root law over wide ranges.
- Values are for dry air. Humidity raises the speed slightly (water vapour is lighter than air).
- Book table: gases at 0 °C, liquids at 20 °C. The book rounds 273.15 K to 273 K (negligible).
- For precise water values (sub-0.1 %), use NIST data (Greenspan & Tschiegg 1957 tables, or the NIST
  Chemistry WebBook) instead of these rounded figures.

## Sources
- up1 p.824 (pr.812) §17.2: Eq. 17.6 ideal-gas speed of sound; Table 17.1 starts here (gases at 0 °C,
  liquids at 20 °C)  ✅
- up1 p.825 (pr.813) §17.2: end of Table 17.1 (solids); Eq. 17.7 for air vs temperature; 331 m/s at
  0 °C, 343 m/s at 20 °C  ✅
- HyperPhysics (Georgia State Univ.), Wave Speeds, https://hyperphysics.gsu.edu/hbase/Sound/souspe2.html,
  accessed 2026-12-04: water 1482 m/s at 20 °C
- HyperPhysics, Speed of Sound in Air, https://hyperphysics.gsu.edu/hbase/Sound/souspe.html, and Sound
  Speed in Gases, https://hyperphysics.gsu.edu/hbase/Sound/souspe3.html, accessed 2026-12-04:
  ideal-gas value at 0 °C; linear approximation valid near room temperature only
- Britannica, "speed of sound", https://www.britannica.com/science/speed-of-sound-physics, accessed
  2026-12-04: 331.29 m/s in dry air at 0 °C
- Primary reference for water (not opened): Greenspan & Tschiegg, J. Res. NBS 59(4):249 (1957),
  https://nvlpubs.nist.gov/nistpubs/jres/59/jresv59n4p249_A1b.pdf, distilled water 0-100 °C
