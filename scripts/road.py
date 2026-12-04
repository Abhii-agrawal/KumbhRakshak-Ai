"""Demo: close or reopen a road between two sectors through the real roads API.

    python scripts/road.py                        # list roads and their state
    python scripts/road.py close SEC_02 SEC_05    # close Pontoon Bridge 3 - Hospital Hub
    python scripts/road.py open SEC_02 SEC_05     # reopen it

Set KR_DEMO_PASSWORD to skip the password prompt. The next ambulance route avoids closed roads.
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import urllib.error
import urllib.request


def call(base: str, path: str, method: str = "GET", body: dict | None = None, token: str | None = None):
    req = urllib.request.Request(base + path, method=method)  # noqa: S310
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
    parser.add_argument("action", nargs="?", choices=["list", "close", "open"], default="list")
    parser.add_argument("sector_a", nargs="?")
    parser.add_argument("sector_b", nargs="?")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--username", default="admin")
    args = parser.parse_args()
    if not args.url.startswith(("http://", "https://")):
        raise SystemExit("--url must start with http:// or https://")
    if args.action != "list" and not (args.sector_a and args.sector_b):
        raise SystemExit(f"Usage: road.py {args.action} SEC_xx SEC_yy")

    password = os.environ.get("KR_DEMO_PASSWORD") or getpass.getpass(f"Password for {args.username}: ")
    try:
        token = call(args.url, "/api/auth/login", "POST", {"username": args.username, "password": password})[
            "access_token"
        ]
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"Login failed: {exc.code} {exc.read().decode(errors='replace')}") from None

    roads = call(args.url, "/api/roads", token=token)
    if args.action != "list":
        pair = {args.sector_a.upper(), args.sector_b.upper()}
        road = next((r for r in roads if {r["sector_a"], r["sector_b"]} == pair), None)
        if road is None:
            raise SystemExit(f"No road between {args.sector_a} and {args.sector_b}")
        call(args.url, f"/api/roads/{road['id']}", "PATCH", {"is_open": args.action == "open"}, token)
        print(f"Road {road['sector_a']} - {road['sector_b']} is now {'OPEN' if args.action == 'open' else 'CLOSED'}")
        roads = call(args.url, "/api/roads", token=token)

    for r in roads:
        state = "open  " if r["is_open"] else "CLOSED"
        print(f"  {state}  {r['sector_a']} - {r['sector_b']}  {r['base_minutes']} min")


if __name__ == "__main__":
    main()
