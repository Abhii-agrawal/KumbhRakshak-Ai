"""Demo: push a rising crowd into one sector through the real sensor-ingestion API.

Shows the early-warning -> critical alert sequence live on the dashboard.

    python scripts/demo_surge.py                 # SEC_06, prompts for the admin password
    python scripts/demo_surge.py --sector SEC_01 --step 60

Set KR_DEMO_PASSWORD to skip the prompt. Stop with Ctrl+C; the simulator then pulls the
sector back toward its normal level.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import time
import urllib.error
import urllib.request


def call(base: str, path: str, body: dict | None = None, token: str | None = None) -> dict | list:
    req = urllib.request.Request(base + path, method="POST" if body is not None else "GET")  # noqa: S310
    req.add_header("Accept", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    data = None
    if body is not None:
        req.add_header("Content-Type", "application/json")
        data = json.dumps(body).encode()
    with urllib.request.urlopen(req, data=data, timeout=10) as res:  # noqa: S310 - URL is the operator's own server
        return json.loads(res.read() or b"null")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--username", default="admin")
    parser.add_argument("--sector", default="SEC_06")
    parser.add_argument("--step", type=int, default=25, help="people added per reading")
    parser.add_argument("--interval", type=float, default=3.0, help="seconds between readings")
    args = parser.parse_args()
    if not args.url.startswith(("http://", "https://")):
        raise SystemExit("--url must start with http:// or https://")

    password = os.environ.get("KR_DEMO_PASSWORD") or getpass.getpass(f"Password for {args.username}: ")
    try:
        token = call(args.url, "/api/auth/login", {"username": args.username, "password": password})["access_token"]
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"Login failed: {exc.code} {exc.read().decode(errors='replace')}") from None

    sectors = {s["sector_id"]: s for s in call(args.url, "/api/kumbh-live-telemetry", token=token)["sectors"]}
    if args.sector not in sectors:
        raise SystemExit(f"Unknown sector {args.sector}; choose from {sorted(sectors)}")
    s = sectors[args.sector]
    crowd = s["current_crowd"]
    print(f"Surging {args.sector} ({s['sector_name']}) from {crowd} people, +{args.step} every {args.interval}s")

    try:
        while True:
            crowd += args.step
            call(
                args.url,
                "/api/sector-readings",
                {
                    "readings": [
                        {
                            "sector_id": args.sector,
                            "current_crowd": crowd,
                            "fever_cases": s["fever_cases"],
                            "dehydration_cases": s["dehydration_cases"],
                            "water_bod_mg_l": s["water_bod_mg_l"],
                        }
                    ]
                },
                token,
            )
            now = next(
                x
                for x in call(args.url, "/api/kumbh-live-telemetry", token=token)["sectors"]
                if x["sector_id"] == args.sector
            )
            eta = now["minutes_to_critical"]
            print(
                f"{now['current_crowd']:>6} people  {now['density_per_m2']}/m2  {now['risk_status']:<16}"
                f"  inflow {now['inflow_per_min']}/min  critical in {eta if eta is not None else '-'} min"
            )
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nStopped. The simulator will bring the sector back toward normal.")


if __name__ == "__main__":
    main()
