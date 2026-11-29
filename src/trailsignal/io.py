from __future__ import annotations

import json
from pathlib import Path

from .models import RouteExport


def read_route_export(path: str | Path) -> RouteExport:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return RouteExport.from_dict(data)


def write_route_export(route_export: RouteExport, path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(route_export.to_dict(), indent=2), encoding="utf-8")
    return out


def write_json(data: dict, path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return out

