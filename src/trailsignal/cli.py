from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from .demo_data import synthetic_route_export
from .exporters.driving_api import ApiExportOptions, export_route_from_api
from .io import read_route_export, write_route_export
from .pipeline import run_analysis
from .publishers.driving_api import CertificationPublishOptions, publish_route_certification


def _json_ready(result: dict[str, object]) -> dict[str, object]:
    return {k: str(v) if isinstance(v, Path) else v for k, v in result.items()}


def _cmd_export_from_api(args: argparse.Namespace) -> int:
    route_export = export_route_from_api(
        ApiExportOptions(
            api_base=args.api_base,
            route_id=args.route_id,
            trail_id=args.trail_id,
            timing_mode=args.timing_mode,
        )
    )
    out = write_route_export(route_export, args.output)
    print(f"Exported route contract: {out}")
    return 0


def _cmd_analyze_export(args: argparse.Namespace) -> int:
    route_export = read_route_export(args.input)
    result = run_analysis(route_export, args.output_dir)
    print(json.dumps(_json_ready(result), indent=2))
    return 0


def _cmd_analyze_api(args: argparse.Namespace) -> int:
    route_export = export_route_from_api(
        ApiExportOptions(
            api_base=args.api_base,
            route_id=args.route_id,
            trail_id=args.trail_id,
            timing_mode=args.timing_mode,
        )
    )
    result = run_analysis(route_export, args.output_dir)
    print(json.dumps(_json_ready(result), indent=2))
    return 0


def _cmd_synthetic_demo(args: argparse.Namespace) -> int:
    route_export = synthetic_route_export(num_points=args.points)
    result = run_analysis(route_export, args.output_dir)
    print(json.dumps(_json_ready(result), indent=2))
    return 0


def _cmd_certify_api_route(args: argparse.Namespace) -> int:
    route_export = export_route_from_api(
        ApiExportOptions(
            api_base=args.api_base,
            route_id=args.route_id,
            trail_id=args.trail_id,
            timing_mode=args.timing_mode,
        )
    )
    result = run_analysis(route_export, args.output_dir)
    route_id = str(route_export.run.get("id") or "")
    if not route_id:
        raise ValueError("Route export does not include a route id; cannot publish certification.")

    certification = dict(result["certification"])
    certification["reportPath"] = str(result["report_path"])
    certification["resultsPath"] = str(result["results_path"])
    certification["generatedAt"] = route_export.exported_at
    certification["assumptions"] = route_export.assumptions
    certification["metadata"] = {
        "source": "driving-signal",
        "routeExportSchemaVersion": route_export.schema_version,
        "waypointSummary": result.get("waypoint_summary"),
        "rfSummary": result.get("rf_summary"),
    }

    published = publish_route_certification(
        CertificationPublishOptions(api_base=args.api_base, route_id=route_id, token=args.token),
        certification,
    )
    print(
        json.dumps(
            {
                "route_id": route_id,
                "analysis": _json_ready(result),
                "published": published,
            },
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trailsignal",
        description="TrailSignal RF test bench for route-based detector comparison.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_export = sub.add_parser("export-from-api", help="Create TrailSignal route contract JSON from driving-mvp-api.")
    p_export.add_argument("--api-base", required=True, help="API base URL, e.g. http://localhost:3000")
    p_export.add_argument("--route-id", help="Route ID to export; defaults to latest route.")
    p_export.add_argument("--trail-id", help="Optional trail filter when route id not provided.")
    p_export.add_argument(
        "--timing-mode",
        choices=["prefer_observed", "force_estimated"],
        default="prefer_observed",
        help="How to handle missing route point timestamps.",
    )
    p_export.add_argument("--output", default="artifacts/route_export.json")
    p_export.set_defaults(func=_cmd_export_from_api)

    p_analyze = sub.add_parser("analyze-export", help="Analyze a TrailSignal route contract JSON.")
    p_analyze.add_argument("--input", required=True)
    p_analyze.add_argument("--output-dir", default="artifacts/analysis")
    p_analyze.set_defaults(func=_cmd_analyze_export)

    p_api = sub.add_parser("analyze-api", help="Export from API and run analysis in one command.")
    p_api.add_argument("--api-base", required=True)
    p_api.add_argument("--route-id")
    p_api.add_argument("--trail-id")
    p_api.add_argument(
        "--timing-mode",
        choices=["prefer_observed", "force_estimated"],
        default="prefer_observed",
    )
    p_api.add_argument("--output-dir", default="artifacts/analysis")
    p_api.set_defaults(func=_cmd_analyze_api)

    p_demo = sub.add_parser("run-synthetic-demo", help="Run the clean-install synthetic demo.")
    p_demo.add_argument("--points", type=int, default=140)
    p_demo.add_argument("--output-dir", default="artifacts/synthetic-demo")
    p_demo.set_defaults(func=_cmd_synthetic_demo)

    p_cert = sub.add_parser(
        "certify-api-route",
        help="Export + analyze + publish certification badge for a route to driving-mvp-api.",
    )
    p_cert.add_argument("--api-base", required=True)
    p_cert.add_argument("--token", required=True, help="Auth token from driving-mvp-api login/register.")
    p_cert.add_argument("--route-id")
    p_cert.add_argument("--trail-id")
    p_cert.add_argument(
        "--timing-mode",
        choices=["prefer_observed", "force_estimated"],
        default="prefer_observed",
    )
    p_cert.add_argument("--output-dir", default="artifacts/certification")
    p_cert.set_defaults(func=_cmd_certify_api_route)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
