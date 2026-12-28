import sqlite3

from hubitat_energy_bridge.cli import main


def test_demo_creates_report_and_is_repeatable(tmp_path, monkeypatch):
    def reject_network(*args, **kwargs):
        raise AssertionError("Default demo must not make HTTP requests")

    monkeypatch.setattr(
        "requests.sessions.Session.request",
        reject_network,
    )

    output_dir = tmp_path / "demo"

    for _ in range(2):
        result = main([
            "demo",
            "--output-dir",
            str(output_dir),
        ])
        assert result == 0

    report = output_dir / "energy-demo.html"
    comparison_csv = output_dir / "energy-demo.csv"
    database = output_dir / "demo.sqlite"

    assert report.is_file()
    assert comparison_csv.is_file()
    assert database.is_file()

    page = report.read_text(encoding="utf-8")
    assert "Home Energy Reconciliation" in page
    assert "data:image/png;base64," in page

    with sqlite3.connect(database) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM daily_energy"
        ).fetchone()[0]

    assert count == 6  # Three dates for each of two sources.
