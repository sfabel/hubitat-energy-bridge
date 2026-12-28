# Synthetic energy fixtures

All readings are fabricated, in kWh, for complete local calendar days.
No vendor API or native export compatibility is implied.

Place the two input CSV files and expected_comparison.csv under tests/fixtures/.
The period is 2026-12-20 through 2026-12-22, inclusive.

Run from the repository root:

```bash
mkdir -p data reports
hubitat-energy --franklin tests/fixtures/franklin_sample.csv --pge tests/fixtures/pge_sample.csv --start 2026-12-20 --end 2026-12-22 --db data/smoke-test.sqlite --output reports/energy.html
```

This runs locally without Hubitat or account credentials.
Expected matched days: 3.
FranklinWH imports/exports/net: 56.25 / 20.87 / 35.38 kWh.
PG&E imports/exports/net: 56.30 / 20.75 / 35.55 kWh.
Net difference (FranklinWH minus PG&E): -0.17 kWh.
Use a floating-point tolerance, not exact equality, in tests.

For installed-package demos, do not assume tests/fixtures ships in a wheel.
Bundle a copy under src/hubitat_energy_bridge/sample_data/ and configure
setuptools package-data; load it with importlib.resources.
