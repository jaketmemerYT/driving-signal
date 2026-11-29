from __future__ import annotations

from pathlib import Path

from trailsignal.cli import main


def test_cli_synthetic_demo(tmp_path: Path) -> None:
    out = tmp_path / "demo"
    rc = main(["run-synthetic-demo", "--points", "40", "--output-dir", str(out)])
    assert rc == 0
    assert (out / "report.html").exists()
    assert (out / "results.json").exists()
    assert (out / "route_export.json").exists()

