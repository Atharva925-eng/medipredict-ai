# Future Equipment Types (not implemented in Phase 2)

Phase 2 covers ventilators only. After the full pipeline works (after Phase 6),
1 or 2 more equipment types may be added with their own synthetic generators.
All data would remain SYNTHETIC and based on documented assumptions.

| Equipment | Possible features | Plausible failure modes |
|---|---|---|
| Infusion pump | Flow-sensor drift, occlusion alarms, battery cycles, motor current | Flow inaccuracy, battery failure |
| Defibrillator | Battery capacity %, charge time, self-test failures, pad age | Battery depletion, capacitor fault |
| MRI scanner | Helium level, cryocooler temperature, compressor hours, coil faults | Cryocooler failure, helium loss |
| Anesthesia machine | Leak-test result, flow-sensor drift, vaporizer calibration age | Leaks, sensor drift |
| Patient monitor | Display hours, lead faults, sensor-error counts | Sensor or board failure |
| Autoclave | Chamber pressure variance, heating time, door-seal cycles | Seal wear, heater failure |
| Centrifuge | Vibration, rotor hours, imbalance alarms | Bearing wear, imbalance |
| X-ray / CT | Tube heat units, exposure count, cooling temperature | Tube end-of-life |

## Useful references (verify before citing)
- NASA Prognostics Center battery datasets: real battery aging data (defibrillator/pump battery health)
- CWRU bearing dataset: real motor-bearing vibration data
- openFDA device recalls and MAUDE: real failure modes (research only, no sensor history)
- NASA C-MAPSS: method reference for remaining useful life
