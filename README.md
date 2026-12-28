# Hubitat Energy Bridge

Compare home energy readings with utility meter data and publish
self-contained reports to a Hubitat Elevation hub.

Hubitat Energy Bridge is a community Python project for collecting,
normalizing, and reconciling home energy data. Its initial focus is comparing
FranklinWH grid imports and exports with PG&E meter readings.

The current version works with normalized daily CSV files. Direct
FranklinWH and PG&E API collection is planned but not yet implemented.

> Community preview: Hubitat publishing uses an administrative File Manager
> endpoint whose behavior may vary between hub software versions. Generate
> and verify a local report before enabling uploads.

## Features

- Import normalized daily grid-import and grid-export readings.
- Store readings locally in SQLite.
- Update existing readings without creating duplicate source/date records.
- Compare imports, exports, and net grid energy.
- Identify missing dates within the selected period.
- Generate daily and cumulative difference charts.
- Produce a self-contained HTML report with no external charting services.
- Export the comparison results as CSV.
- Optionally upload the HTML report to Hubitat File Manager.
- Run an offline demo using bundled synthetic data.
- Validate demo calculations against bundled expected results.

## Current scope

| Capability | Status |
|---|---|
| Normalized daily CSV inputs | Implemented |
| Local SQLite storage | Implemented |
| Daily energy reconciliation | Implemented |
| HTML report and comparison CSV | Implemented |
| Bundled synthetic demo | Implemented |
| Hubitat File Manager publishing | Experimental |
| FranklinWH API collector | Planned |
| PG&E Share My Data collector | Planned |
| Vendor-native export parsers | Planned |
| Interval-level reconciliation | Planned |
| Hubitat virtual-device attributes | Planned |
| Native Hubitat Dashboard tile configuration | Not included |

The HTML report is a standalone page. Publishing it to Hubitat does not
automatically create Dashboard tiles, device attributes, or Rule Machine
inputs.

## Architecture

```text
FranklinWH normalized CSV ──┐
                           ├─ Python → SQLite → HTML report and CSV
PG&E normalized CSV ───────┘                       │
                                                   └─ Optional upload
                                                           │
                                                   Hubitat File Manager
```

Python runs on your computer, NAS, or server—not on the Hubitat hub.

The SQLite database remains on the Python host. Only the generated HTML
report is uploaded to Hubitat.

## Requirements

- Python 3.12 or newer.
- Git, when installing from a repository checkout.
- Network access to the hub only when publishing.
- A Hubitat Elevation hub with File Manager support for optional publishing.

A FranklinWH account, PG&E account, or Hubitat hub is not required to run
the synthetic demo.

## Installation

Clone the repository:

```bash
git clone https://github.com/YOUR_GITHUB_USERNAME/hubitat-energy-bridge.git
cd hubitat-energy-bridge
```

Create a virtual environment:

```bash
python3.12 -m venv .venv
```

Install the application:

```bash
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install .
```

These examples use explicit virtual-environment paths, so activation is
optional.

On Windows, use `.venv\Scripts\python.exe` and
`.venv\Scripts\hubitat-energy.exe` in place of the corresponding
`.venv/bin/` executables.

### Development installation

For editable source code and development tools:

```bash
.venv/bin/python -m pip install -e ".[dev]"
```

For the project's locked reference development dependencies:

```bash
.venv/bin/python -m pip install -r requirements-dev.lock
.venv/bin/python -m pip install --no-deps -e .
```

The lock file represents the project's reference development environment;
it is not a guarantee of identical dependency compatibility on every
operating system and Python version.

## Quick start: offline demo

Run:

```bash
.venv/bin/hubitat-energy demo
```

The demo:

1. Loads bundled synthetic readings.
2. Stores them in a separate demo database.
3. Generates charts and a comparison report.
4. Checks daily results against the expected values.
5. Makes no HTTP requests unless `--hub` is explicitly supplied.

Outputs:

```text
reports/demo/
├── demo.sqlite
├── energy-demo.html
└── energy-demo.csv
```

Open `reports/demo/energy-demo.html` in your browser.

Use another output directory:

```bash
.venv/bin/hubitat-energy demo \
  --output-dir reports/install-check
```

### Expected demo results

The demo covers December 20–22, 2026, inclusive.

All readings are fabricated and represent complete local calendar days.

| Measurement | FranklinWH | PG&E | Difference |
|---|---:|---:|---:|
| Imports | 56.25 kWh | 56.30 kWh | -0.05 kWh |
| Exports | 20.87 kWh | 20.75 kWh | +0.12 kWh |
| Net imports | 35.38 kWh | 35.55 kWh | -0.17 kWh |

Difference means FranklinWH minus PG&E.

## Prepare your own input data

Both input files must use this normalized format:

```csv
date,import_kwh,export_kwh
2026-12-20,18.42,7.15
2026-12-21,21.08,4.32
2026-12-22,16.75,9.40
```

### Input rules

- `date` is a local calendar date in `YYYY-MM-DD` format.
- `import_kwh` is energy imported from the grid.
- `export_kwh` is energy exported to the grid.
- Imports and exports must be non-negative, finite numbers.
- Each file must contain at most one row per date.
- Both sources must use matching local-day boundaries.
- Each supplied row should represent a complete day.
- Missing readings should be omitted, not replaced with zero.
- Zero means a measured zero, not unknown data.

These are project-normalized inputs, not the native export format of
FranklinWH or PG&E. Map vendor exports into this schema before importing.

If your utility provides only net energy, do not invent separate imports
and exports. Net-only input requires a different importer that is not
included in the current version.

## Generate a report

```bash
.venv/bin/hubitat-energy report \
  --franklin data/franklin.csv \
  --pge data/pge.csv \
  --start 2026-12-20 \
  --end 2026-12-22 \
  --db data/energy.sqlite \
  --output reports/energy.html
```

The date range is inclusive.

Outputs include:

- A local SQLite database.
- A self-contained HTML report.
- A CSV comparison file beside the HTML report.

Repeated imports update records matching the same source and date.
Previously stored dates not present in the new input remain in the database
and can be included in later reports.

Use a separate database when testing a different property, account, or
meter. The current storage model does not distinguish multiple properties
within one database.

## How reconciliation works

For each source:

```text
Net grid energy = imports - exports
```

For each matching date:

```text
Difference = FranklinWH reading - PG&E reading
```

A positive net difference means FranklinWH reports more net grid import,
or less net grid export, than PG&E for that period.

The report compares:

- Daily imports.
- Daily exports.
- Daily net-energy differences.
- Cumulative net-energy differences.
- Totals over dates with complete data from both sources.

Missing dates are shown explicitly and excluded from matched totals.

“Complete” currently means all required daily values are present.
The application cannot independently verify that a vendor's daily total
contains every underlying interval.

### Compare equivalent measurements

Compare home-system grid imports and exports with utility meter imports
and exports—not gross solar production with utility net usage.

Before interpreting a discrepancy, check:

- Matching measurement boundaries and meter coverage.
- Matching local calendar days.
- Import/export sign conventions.
- Units and scaling.
- Partial or delayed source readings.
- Battery and solar metering configuration.
- Whether both systems measure the same electrical circuits.

The report is a diagnostic comparison, not a certified meter test.

It compares energy quantities, not utility charges, tariffs, taxes,
minimum charges, or export-credit calculations.

## Publish to Hubitat

First verify the report locally.

Then explicitly provide your hub's local address:

```bash
.venv/bin/hubitat-energy report \
  --franklin data/franklin.csv \
  --pge data/pge.csv \
  --start 2026-12-20 \
  --end 2026-12-22 \
  --db data/energy.sqlite \
  --output reports/energy.html \
  --hub http://192.168.1.50
```

To publish the synthetic demo:

```bash
.venv/bin/hubitat-energy demo \
  --hub http://192.168.1.50
```

The demo uses `energy-demo.html`, keeping it separate from the default
production filename.

### Publishing behavior

- Uploading can replace an existing hub file with the same filename.
- The publisher uses `/hub/fileManager/upload`.
- The published file is requested through `/local/<filename>`.
- The publisher downloads the result and compares it with the local file.
- No Maker API token is required by this upload implementation.
- Authenticated hub-administration sessions are not implemented.
- Login redirects or failed read-back verification cause an error.

If your hub requires an authenticated session, generate the report locally
and upload it manually through Settings → File Manager.

Do not disable hub security to make automated uploading work.

Local file hosting does not automatically make the report available through
Hubitat's cloud dashboard.

## Privacy and security

Do not commit:

- FranklinWH or utility-account credentials.
- Hubitat or utility API tokens.
- Real household energy exports.
- SQLite databases.
- Generated household energy reports.
- Local secret/configuration files.

Synthetic sample files are intended for public distribution.

Generated reports contain energy readings that may reveal household
activity patterns. Treat them as private unless you intentionally choose
to share them.

Keep credentials out of HTML, JavaScript, and other published assets.
Do not expose the hub's administrative interface to the internet for
report hosting.

If a credential is accidentally committed, revoke or rotate it.
Deleting the current file does not remove it from Git history.

## Development

Run tests:

```bash
.venv/bin/python -m pytest
```

Lint:

```bash
.venv/bin/ruff check .
```

Check formatting:

```bash
.venv/bin/ruff format --check .
```

Format source:

```bash
.venv/bin/ruff format .
```

Build the package:

```bash
.venv/bin/python -m build
```

Before a release, install the built wheel in a clean virtual environment
and run the demo from outside the repository. This checks that the
synthetic data is included in the distribution.

### Test expectations

Tests should run without:

- FranklinWH or PG&E credentials.
- A physical Hubitat hub.
- Access to private energy readings.
- Changes to real equipment.

Mock HTTP requests in publishing tests. Do not make live device-control
calls from automated tests.

## Contributing

Contributions are welcome, including:

- Vendor export parsers.
- Read-only data collectors.
- Reconciliation tests.
- Timezone and interval handling.
- Hubitat publishing compatibility improvements.
- Documentation and installation testing.

For substantial changes, open an issue before implementation.

When reporting a problem, include:

- Operating system.
- Python version.
- Package version or Git commit.
- Hubitat platform version, if relevant.
- The command you ran.
- A sanitized traceback.
- A minimal synthetic input that reproduces the problem.

Do not include account credentials, tokens, real household data, or
unredacted support files.

Please run tests, linting, and formatting checks before opening a pull
request.

## Roadmap

- [ ] Parse native FranklinWH exports.
- [ ] Parse PG&E Green Button exports.
- [ ] Add read-only FranklinWH API collection.
- [ ] Add authorized PG&E Share My Data collection.
- [ ] Support interval-level reconciliation and daylight-saving transitions.
- [ ] Add explicit source quality and completeness metadata.
- [ ] Support multiple properties, gateways, and meters.
- [ ] Add Hubitat virtual-device publishing.
- [ ] Improve authenticated File Manager publishing.
- [ ] Add scheduling and deployment examples.

Roadmap items are proposals, not commitments or currently available features.

## Project status and affiliation

This is an independent community project.

It is not affiliated with, endorsed by, or supported by Hubitat, FranklinWH,
SolarEdge, or Pacific Gas and Electric Company.

Product and company names belong to their respective owners.

The project is intended for monitoring and analysis. It is not designed
to replace electrical protection, battery-management controls, utility
metering, or professional billing advice.

## License

MIT. See [LICENSE](LICENSE).
