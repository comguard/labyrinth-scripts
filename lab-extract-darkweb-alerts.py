#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

import requests
from requests import Response, Session


TARGET_REASON = "Sensitive data leak detected"
DEFAULT_SIZE = 500


def eprint(*args: object) -> None:
    print(*args, file=sys.stderr)


def request_with_retries(
    session: Session,
    method: str,
    url: str,
    *,
    params: Optional[dict] = None,
    verify: bool = True,
    timeout: int = 30,
    max_retries: int = 6,
) -> Response:
    backoff = 1.0
    last_exc: Optional[Exception] = None

    for attempt in range(1, max_retries + 1):
        try:
            resp = session.request(method, url, params=params, verify=verify, timeout=timeout)

            if resp.status_code == 429:
                retry_after = resp.headers.get("Retry-After")
                sleep_s = float(retry_after) if retry_after and retry_after.isdigit() else backoff
                eprint(f"[WARN] 429 rate-limited; sleeping {sleep_s:.1f}s (attempt {attempt}/{max_retries})")
                time.sleep(sleep_s)
                backoff = min(backoff * 2, 60)
                continue

            if 500 <= resp.status_code <= 599:
                eprint(f"[WARN] {resp.status_code} server error; sleeping {backoff:.1f}s (attempt {attempt}/{max_retries})")
                time.sleep(backoff)
                backoff = min(backoff * 2, 60)
                continue

            return resp

        except (requests.Timeout, requests.ConnectionError) as exc:
            last_exc = exc
            eprint(f"[WARN] network error: {exc}; sleeping {backoff:.1f}s (attempt {attempt}/{max_retries})")
            time.sleep(backoff)
            backoff = min(backoff * 2, 60)

    raise RuntimeError(f"Failed request after {max_retries} retries: {method} {url}") from last_exc


def get_tenants(session: Session, base_url: str, *, verify: bool, timeout: int) -> List[dict]:
    url = f"{base_url.rstrip('/')}/api/v1/tenants"
    resp = request_with_retries(session, "GET", url, verify=verify, timeout=timeout)
    if resp.status_code != 200:
        raise RuntimeError(f"Tenants request failed: HTTP {resp.status_code} - {resp.text[:500]}")
    data = resp.json()
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for k in ("tenants", "items", "data", "results"):
            if k in data and isinstance(data[k], list):
                return data[k]
    raise RuntimeError("Unexpected tenants response shape.")


def choose_tenant_id(tenants: List[dict], provided: Optional[str]) -> str:
    if provided:
        return provided
    if len(tenants) == 1 and "id" in tenants[0]:
        return str(tenants[0]["id"])
    preview = [{"id": t.get("id"), "name": t.get("name")} for t in tenants[:20]]
    raise RuntimeError(
        "Multiple tenants returned. Provide --tenant-id (or set TENANT_ID env var).\n"
        f"Tenants (preview): {json.dumps(preview, indent=2)}"
    )


def list_alerts_page(
    session: Session,
    base_url: str,
    tenant_id: str,
    *,
    page: int,
    size: int,
    verify: bool,
    timeout: int,
) -> Dict[str, Any]:
    url = f"{base_url.rstrip('/')}/api/v1/{tenant_id}/alerts"
    params = {"page": page, "size": size}
    resp = request_with_retries(session, "GET", url, params=params, verify=verify, timeout=timeout)
    if resp.status_code != 200:
        raise RuntimeError(f"Alert list failed (page {page}): HTTP {resp.status_code} - {resp.text[:500]}")
    data = resp.json()
    if not isinstance(data, dict):
        raise RuntimeError("Unexpected alerts list response (expected object).")
    return data


def get_alert_details(
    session: Session,
    base_url: str,
    tenant_id: str,
    alert_id: str,
    *,
    verify: bool,
    timeout: int,
) -> Dict[str, Any]:
    url = f"{base_url.rstrip('/')}/api/v1/{tenant_id}/alerts/{alert_id}"
    resp = request_with_retries(session, "GET", url, verify=verify, timeout=timeout)
    if resp.status_code != 200:
        raise RuntimeError(f"Alert details failed (id={alert_id}): HTTP {resp.status_code} - {resp.text[:500]}")
    data = resp.json()
    if not isinstance(data, dict):
        raise RuntimeError(f"Unexpected alert detail response for {alert_id} (expected object).")
    return data


def extract_user_password(fields: Any) -> Tuple[Optional[str], Optional[str]]:
    """
    fields is expected to be a list of objects like:
      {"field":"user","type":"generic","value":"..."}
      {"field":"password","type":"generic","value":"..."}
    """
    user = None
    password = None
    if isinstance(fields, list):
        for item in fields:
            if not isinstance(item, dict):
                continue
            name = item.get("field")
            value = item.get("value")
            if name == "user" and value is not None:
                user = str(value)
            elif name == "password" and value is not None:
                password = str(value)
    return user, password


def main() -> int:
    ap = argparse.ArgumentParser(description="Export Sensitive data leak detected alerts to CSV (user,password,type).")
    ap.add_argument("--base-url", required=True, help="e.g. https://labyrinth-admin.example.local")
    ap.add_argument("--token", default=os.getenv("API_TOKEN"), help="Bearer token (or set API_TOKEN env var)")
    ap.add_argument("--tenant-id", default=os.getenv("TENANT_ID"), help="Tenant ID (optional if only one tenant)")
    ap.add_argument("--size", type=int, default=DEFAULT_SIZE, help="Alerts per page")
    ap.add_argument("--page-start", type=int, default=1, help="Start page (use 0 if your API is 0-based)")
    ap.add_argument("--out", default="sensitive_leaks.csv", help="Output CSV filename")
    ap.add_argument("--timeout", type=int, default=30, help="HTTP timeout seconds")
    ap.add_argument("--no-verify-tls", dest="verify_tls", action="store_false", help="Disable TLS verification")
    ap.set_defaults(verify_tls=True)
    args = ap.parse_args()

    if not args.token:
        eprint("Missing token. Provide --token or set API_TOKEN env var.")
        return 2

    if not args.verify_tls:
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    session = requests.Session()
    session.headers.update(
        {
            "Accept": "application/json",
            "Authorization": f"Bearer {args.token}",
        }
    )

    tenants = get_tenants(session, args.base_url, verify=args.verify_tls, timeout=args.timeout)
    tenant_id = choose_tenant_id(tenants, args.tenant_id)
    eprint(f"[INFO] Using tenant_id={tenant_id}")

    page = args.page_start
    total_listed = 0
    total_matched = 0
    total_written = 0

    with open(args.out, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["user", "password", "type"])

        while True:
            payload = list_alerts_page(
                session,
                args.base_url,
                tenant_id,
                page=page,
                size=args.size,
                verify=args.verify_tls,
                timeout=args.timeout,
            )

            items = payload.get("items", [])
            if not isinstance(items, list):
                raise RuntimeError("Unexpected alerts list payload: 'items' is not a list.")

            count = len(items)
            if count == 0:
                eprint(f"[INFO] No items on page {page}. Stopping.")
                break

            total_listed += count
            eprint(f"[INFO] Page {page}: {count} alerts")

            for a in items:
                if not isinstance(a, dict):
                    continue

                if a.get("reason") != TARGET_REASON:
                    continue

                alert_id = a.get("id")
                if not alert_id:
                    continue

                total_matched += 1
                detail = get_alert_details(
                    session,
                    args.base_url,
                    tenant_id,
                    str(alert_id),
                    verify=args.verify_tls,
                    timeout=args.timeout,
                )

                # Pull user/password from detail.fields
                user, password = extract_user_password(detail.get("fields"))

                # Third column: "type"
                alert_type = None
                point = detail.get("point")
                if isinstance(point, dict):
                    t = point.get("type")
                    if t is not None:
                        alert_type = str(t)

                writer.writerow([user or "", password or "", alert_type or ""])
                total_written += 1

            # Stop condition: last page (common pattern)
            if count < args.size:
                eprint(f"[INFO] Last page reached (returned {count} < size {args.size}).")
                break

            page += 1

    eprint(
        f"[DONE] Listed={total_listed} matched_reason={total_matched} wrote_rows={total_written} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


