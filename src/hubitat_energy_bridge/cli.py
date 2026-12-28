#!/usr/bin/env python3
import argparse
import base64
import html
import io
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests

from importlib.resources import as_file, files

def read_daily_csv(filename):
    df = pd.read_csv(filename)
    required = ["date", "import_kwh", "export_kwh"]

    if not set(required).issubset(df.columns):
        raise ValueError(f"{filename}: required columns are {required}")

    df = df[required].copy()
    df["date"] = pd.to_datetime(
        df["date"], format="%Y-%m-%d", errors="raise"
    ).dt.strftime("%Y-%m-%d")

    for column in ["import_kwh", "export_kwh"]:
        df[column] = pd.to_numeric(df[column], errors="raise")
        if not np.isfinite(df[column].to_numpy(dtype=float)).all():
            raise ValueError(f"{filename}: non-finite {column}")
        if (df[column] < 0).any():
            raise ValueError(f"{filename}: {column} must be non-negative")

    if df["date"].duplicated().any():
        raise ValueError(f"{filename}: duplicate dates")

    if df.empty:
        raise ValueError(f"{filename}: no readings")

    return df


def store_readings(connection, source, df):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS daily_energy (
            source TEXT NOT NULL,
            date TEXT NOT NULL,
            import_kwh REAL NOT NULL,
            export_kwh REAL NOT NULL,
            retrieved_at TEXT NOT NULL,
            PRIMARY KEY (source, date)
        )
    """)

    retrieved_at = datetime.now(timezone.utc).isoformat()
    rows = [
        (source, row.date, row.import_kwh, row.export_kwh, retrieved_at)
        for row in df.itertuples(index=False)
    ]

    connection.executemany("""
        INSERT INTO daily_energy
            (source, date, import_kwh, export_kwh, retrieved_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(source, date) DO UPDATE SET
            import_kwh = excluded.import_kwh,
            export_kwh = excluded.export_kwh,
            retrieved_at = excluded.retrieved_at
    """, rows)


def load_comparison(connection, start, end):
    frames = {}

    for source in ["franklin", "pge"]:
        df = pd.read_sql_query("""
            SELECT date, import_kwh, export_kwh
            FROM daily_energy
            WHERE source = ? AND date BETWEEN ? AND ?
            ORDER BY date
        """, connection, params=(source, start, end))

        df["date"] = pd.to_datetime(df["date"])
        frames[source] = df.set_index("date").add_prefix(f"{source}_")

    calendar = pd.date_range(start, end, freq="D", name="date")
    comparison = frames["franklin"].join(
        frames["pge"], how="outer"
    ).reindex(calendar)

    for source in ["franklin", "pge"]:
        comparison[f"{source}_net_kwh"] = (
            comparison[f"{source}_import_kwh"]
            - comparison[f"{source}_export_kwh"]
        )

    for metric in ["import", "export", "net"]:
        comparison[f"{metric}_difference_kwh"] = (
            comparison[f"franklin_{metric}_kwh"]
            - comparison[f"pge_{metric}_kwh"]
        )

    return comparison


def build_report(comparison, start, end, output):
    complete = comparison.dropna()
    if complete.empty:
        raise ValueError("No dates have complete readings from both sources")

    fig, axes = plt.subplots(
        4, 1, figsize=(12, 12), sharex=True, constrained_layout=True
    )

    for axis, metric, title in [
        (axes[0], "import", "Daily grid imports"),
        (axes[1], "export", "Daily grid exports"),
    ]:
        axis.plot(
            comparison.index,
            comparison[f"franklin_{metric}_kwh"],
            marker="o", label="FranklinWH"
        )
        axis.plot(
            comparison.index,
            comparison[f"pge_{metric}_kwh"],
            marker=".", label="PG&E"
        )
        axis.set_title(title)
        axis.set_ylabel("kWh")
        axis.legend()

    axes[2].bar(
        complete.index, complete["net_difference_kwh"], color="#4477aa"
    )
    axes[2].axhline(0, color="black", linewidth=0.8)
    axes[2].set_title("Daily net difference: FranklinWH minus PG&E")
    axes[2].set_ylabel("kWh")

    cumulative = complete["net_difference_kwh"].cumsum()
    axes[3].plot(complete.index, cumulative, marker="o", color="#228833")
    axes[3].axhline(0, color="black", linewidth=0.8)
    axes[3].set_title("Cumulative net difference — matched days only")
    axes[3].set_ylabel("kWh")

    for axis in axes:
        axis.grid(alpha=0.2)

    fig.autofmt_xdate()
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=130)
    plt.close(fig)
    image = base64.b64encode(buffer.getvalue()).decode("ascii")

    totals = []
    for metric in ["import", "export", "net"]:
        franklin = complete[f"franklin_{metric}_kwh"].sum()
        pge = complete[f"pge_{metric}_kwh"].sum()
        totals.append({
            "Measurement": metric.title(),
            "FranklinWH (kWh)": franklin,
            "PG&E (kWh)": pge,
            "Difference (kWh)": franklin - pge,
        })

    totals_html = pd.DataFrame(totals).to_html(
        index=False, float_format=lambda x: f"{x:,.3f}", border=0
    )

    detail = comparison[
        [
            "franklin_net_kwh",
            "pge_net_kwh",
            "net_difference_kwh",
        ]
    ].copy()
    detail.index = detail.index.strftime("%Y-%m-%d")
    detail.index.name = "Date"
    detail.columns = ["FranklinWH net", "PG&E net", "Difference"]

    missing = comparison.index[comparison.isna().any(axis=1)]
    missing_text = (
        ", ".join(missing.strftime("%Y-%m-%d"))
        if len(missing) else "None"
    )
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Home Energy Reconciliation</title>
<style>
body {{font-family:system-ui,sans-serif;max-width:1200px;
       margin:24px auto;padding:0 16px;color:#17212b;background:#f5f7fa}}
section {{background:white;padding:20px;margin:16px 0;border-radius:12px;
          overflow-x:auto}}
img {{width:100%;height:auto}}
table {{border-collapse:collapse;width:100%}}
th,td {{padding:10px;text-align:right;border-bottom:1px solid #ddd}}
th:first-child,td:first-child {{text-align:left}}
.note {{color:#536171;line-height:1.6}}
</style>
</head>
<body>
<h1>Home Energy Reconciliation</h1>
<p class="note">
Period: {html.escape(start)} through {html.escape(end)}<br>
Generated: {generated}<br>
Matched days: {len(complete)} of {len(comparison)}<br>
Missing/incomplete dates: {html.escape(missing_text)}
</p>
<section>
<h2>Totals for matched days</h2>
<p>Difference = FranklinWH minus PG&amp;E.
Positive net energy means net grid import.</p>
{totals_html}
</section>
<section>
<img alt="Grid energy comparison charts"
     src="data:image/png;base64,{image}">
</section>
<section>
<h2>Daily net energy, kWh</h2>
{detail.to_html(float_format=lambda x: f"{x:,.3f}",
                na_rep="Missing", border=0)}
</section>
<p class="note">
Daily inputs must represent complete, matching local calendar days.
Missing days are excluded from matched totals, not treated as zero.
This report compares energy, not utility charges.
</p>
</body>
</html>"""

    output.write_text(page, encoding="utf-8")
    comparison.to_csv(output.with_suffix(".csv"), index_label="date")


def upload_to_hub(hub_url, filename):
    hub_url = hub_url.rstrip("/")

    with requests.Session() as session:
        with filename.open("rb") as handle:
            response = session.post(
                f"{hub_url}/hub/fileManager/upload",
                data={"folder": "/"},
                files={
                    "uploadFile": (
                        filename.name, handle, "text/html"
                    )
                },
                timeout=60,
                allow_redirects=False,
            )

        if response.status_code in (301, 302, 303, 307, 308):
            raise RuntimeError(
                "Upload redirected, possibly to hub login. "
                "Upload manually through File Manager or implement "
                "authenticated session handling for your hub."
            )
        response.raise_for_status()

        published_url = f"{hub_url}/local/{filename.name}"
        check = session.get(
            published_url,
            params={"verify": datetime.now(timezone.utc).timestamp()},
            timeout=30,
        )
        check.raise_for_status()

        if check.content != filename.read_bytes():
            raise RuntimeError(
                "Published file verification failed; check hub login "
                "requirements and File Manager."
            )

    return published_url


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--franklin", required=True)
    parser.add_argument("--pge", required=True)
    parser.add_argument("--start", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="YYYY-MM-DD")
    parser.add_argument("--db", default="energy.sqlite")
    parser.add_argument("--output", default="energy.html")
    parser.add_argument("--hub", help="Example: http://192.168.1.50")
    args = parser.parse_args()

    start = datetime.strptime(args.start, "%Y-%m-%d").date()
    end = datetime.strptime(args.end, "%Y-%m-%d").date()
    if end < start:
        parser.error("--end must not precede --start")

    franklin = read_daily_csv(args.franklin)
    pge = read_daily_csv(args.pge)

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(args.db) as connection:
        store_readings(connection, "franklin", franklin)
        store_readings(connection, "pge", pge)
        connection.commit()
        comparison = load_comparison(
            connection, start.isoformat(), end.isoformat()
        )

    build_report(
        comparison, start.isoformat(), end.isoformat(), output
    )
    print(f"Created {output} and {output.with_suffix('.csv')}")

    if args.hub:
        print(f"Verified published report: {upload_to_hub(args.hub, output)}")

def run_pipeline(
    *,
    franklin_path,
    pge_path,
    start,
    end,
    db_path,
    output_path,
    hub=None,
):
    """Run the same pipeline for real inputs and bundled demo inputs."""
    start_date = datetime.strptime(start, "%Y-%m-%d").date()
    end_date = datetime.strptime(end, "%Y-%m-%d").date()

    if end_date < start_date:
        raise ValueError("End date must not precede start date")

    db_path = Path(db_path)
    output_path = Path(output_path)

    db_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    franklin = read_daily_csv(franklin_path)
    pge = read_daily_csv(pge_path)

    with sqlite3.connect(db_path) as connection:
        store_readings(connection, "franklin", franklin)
        store_readings(connection, "pge", pge)
        connection.commit()

        comparison = load_comparison(
            connection,
            start_date.isoformat(),
            end_date.isoformat(),
        )

    build_report(
        comparison,
        start_date.isoformat(),
        end_date.isoformat(),
        output_path,
    )

    print(f"Database: {db_path.resolve()}")
    print(f"Report:   {output_path.resolve()}")
    print(f"CSV:      {output_path.with_suffix('.csv').resolve()}")

    if hub:
        published_url = upload_to_hub(hub, output_path)
        print(f"Published: {published_url}")

    return comparison


def run_report(args):
    run_pipeline(
        franklin_path=args.franklin,
        pge_path=args.pge,
        start=args.start,
        end=args.end,
        db_path=args.db,
        output_path=args.output,
        hub=args.hub,
    )
    return 0


def run_demo(args):
    output_dir = Path(args.output_dir)

    # Keep synthetic readings separate from the real energy database.
    db_path = output_dir / "demo.sqlite"
    output_path = output_dir / "energy-demo.html"

    resources = files("hubitat_energy_bridge").joinpath("sample_data")

    with (
        as_file(resources.joinpath("franklin_sample.csv")) as franklin_path,
        as_file(resources.joinpath("pge_sample.csv")) as pge_path,
    ):
        comparison = run_pipeline(
            franklin_path=franklin_path,
            pge_path=pge_path,
            start="2026-12-20",
            end="2026-12-22",
            db_path=db_path,
            output_path=output_path,
            hub=None,
        )

    with resources.joinpath("expected_comparison.csv").open(
        "r", encoding="utf-8"
    ) as handle:
        expected = pd.read_csv(handle, parse_dates=["date"]).set_index("date")

    actual = comparison.loc[:, expected.columns]

    pd.testing.assert_frame_equal(
        actual,
        expected,
        check_dtype=False,
        check_freq=False,
        check_exact=False,
        rtol=1e-9,
        atol=1e-9,
    )

    print("Demo verification passed: all expected daily values match.")
    print("All readings are synthetic.")

    # Publish only after the comparison has passed verification.
    if args.hub:
        published_url = upload_to_hub(args.hub, output_path)
        print(f"Published synthetic demo: {published_url}")

    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="hubitat-energy",
        description="Reconcile energy data and publish reports to Hubitat.",
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    report = subparsers.add_parser(
        "report",
        help="Generate a report from normalized daily CSV files.",
    )
    report.add_argument("--franklin", required=True, type=Path)
    report.add_argument("--pge", required=True, type=Path)
    report.add_argument("--start", required=True, help="YYYY-MM-DD")
    report.add_argument("--end", required=True, help="YYYY-MM-DD")
    report.add_argument("--db", type=Path, default=Path("data/energy.sqlite"))
    report.add_argument(
        "--output",
        type=Path,
        default=Path("reports/energy.html"),
    )
    report.add_argument(
        "--hub",
        help="Explicitly upload to this hub, e.g. http://192.168.1.50",
    )
    report.set_defaults(handler=run_report)

    demo = subparsers.add_parser(
        "demo",
        help="Generate and verify a report using bundled synthetic data.",
    )
    demo.add_argument(
        "--output-dir",
        type=Path,
        default=Path("reports/demo"),
    )
    demo.add_argument(
        "--hub",
        help="Explicitly upload energy-demo.html to this hub.",
    )
    demo.set_defaults(handler=run_demo)

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
