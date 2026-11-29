from __future__ import annotations

from dataclasses import dataclass
import json
from urllib import error, request


@dataclass(slots=True)
class CertificationPublishOptions:
    api_base: str
    route_id: str
    token: str


def _normalize_base(api_base: str) -> str:
    return api_base.rstrip("/")


def publish_route_certification(
    options: CertificationPublishOptions,
    payload: dict[str, object],
) -> dict:
    url = f"{_normalize_base(options.api_base)}/api/routes/{options.route_id}/certification"
    req = request.Request(
        url=url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Authorization": f"Bearer {options.token}",
        },
    )
    try:
        with request.urlopen(req) as response:
            body = response.read().decode("utf-8")
            return json.loads(body) if body else {}
    except error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Certification publish failed ({exc.code}): {body}") from exc
