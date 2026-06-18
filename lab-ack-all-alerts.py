#!/usr/bin/env python3
import argparse
import sys
import time
from urllib.parse import urljoin

import requests
import urllib3


def request_json(method, url, token, verify_tls=True, params=None, json_body=None):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
        "User-Agent": "PostmanRuntime/7.43.0",
    }

    if json_body is not None:
        headers["Content-Type"] = "application/json"

    response = requests.request(
        method=method,
        url=url,
        headers=headers,
        params=params,
        json=json_body,
        verify=verify_tls,
        timeout=30,
    )

    if not response.ok:
        raise RuntimeError(
            f"{method} {response.request.url} failed: "
            f"HTTP {response.status_code}: {response.text}"
        )

    return response.json() if response.content else None


def get_tenant_id(base_url, token, verify_tls):
    data = request_json(
        "GET",
        urljoin(base_url, "tenants"),
        token,
        verify_tls,
    )

    tenants = data.get("items", [])

    if len(tenants) != 1:
        raise RuntimeError(f"Expected exactly one tenant, got {len(tenants)}")

    return tenants[0]["id"]


def get_alerts_page(base_url, token, verify_tls, tenant_id, page, page_size):
    return request_json(
        "GET",
        urljoin(base_url, f"{tenant_id}/alerts"),
        token,
        verify_tls,
        params={
            "page": str(page),
            "size": str(page_size),
        },
    )


def close_alert(base_url, token, verify_tls, tenant_id, alert_id):
    return request_json(
        "PATCH",
        urljoin(base_url, f"{tenant_id}/alerts/{alert_id}"),
        token,
        verify_tls,
        json_body={
            "status": "closed",
            "comment": "autoclose",
        },
    )


def main():
    parser = argparse.ArgumentParser(
        description="Close open Labyrinth alerts with comment autoclose."
    )
    parser.add_argument(
        "--url",
        required=True,
        help="Example: https://labyrinth-admin.example.local",
    )
    parser.add_argument(
        "--token",
        required=True,
        help="API bearer token",
    )
    parser.add_argument(
        "--page-size",
        type=int,
        default=10,
    )
    parser.add_argument(
        "--source-ip",
        help="Only close open alerts from this source_ip",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would be closed, but do not PATCH alerts",
    )
    parser.add_argument(
        "--insecure",
        action="store_true",
        help="Disable TLS certificate validation",
    )
    parser.add_argument(
        "--sleep",
        type=float,
        default=0.0,
        help="Delay between PATCH requests",
    )

    args = parser.parse_args()

    if args.insecure:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    verify_tls = not args.insecure
    base_url = args.url.rstrip("/") + "/api/v1/"

    tenant_id = get_tenant_id(base_url, args.token, verify_tls)
    print(f"\nUsing tenant_id: {tenant_id}")

    if args.source_ip:
        print(f"Filtering alerts by source_ip: {args.source_ip}")

    processed = 0
    matched_open = 0
    closed = 0
    skipped_non_open = 0
    skipped_source_ip = 0
    failed = 0

    page = 1

    while True:
        data = get_alerts_page(
            base_url=base_url,
            token=args.token,
            verify_tls=verify_tls,
            tenant_id=tenant_id,
            page=page,
            page_size=args.page_size,
        )

        items = data.get("items", [])
        meta = data.get("meta", {})

        if not items:
            break

        for alert in items:
            processed += 1

            alert_id = alert.get("id")
            status = str(alert.get("status", "")).lower()
            source_ip = alert.get("source_ip")

            if status != "open":
                skipped_non_open += 1
                continue

            if args.source_ip and source_ip != args.source_ip:
                skipped_source_ip += 1
                continue

            matched_open += 1

            if not alert_id:
                failed += 1
                print("Failed: open alert has no id", file=sys.stderr)
                continue

            if args.dry_run:
                print(f"[DRY RUN] Would close alert {alert_id} source_ip={source_ip}")
                closed += 1
                continue

            try:
                close_alert(
                    base_url=base_url,
                    token=args.token,
                    verify_tls=verify_tls,
                    tenant_id=tenant_id,
                    alert_id=alert_id,
                )
                print(f"Closed alert {alert_id} source_ip={source_ip}")
                closed += 1

                if args.sleep:
                    time.sleep(args.sleep)

            except Exception as exc:
                failed += 1
                print(f"Failed to close alert {alert_id}: {exc}", file=sys.stderr)

        last_page = meta.get("last_page")

        if last_page and page >= int(last_page):
            break

        page += 1

    print("\nSummary")
    print(f"Processed alerts: {processed}")
    print(f"Matched open alerts: {matched_open}")
    print(f"Closed alerts: {closed}")
    print(f"Skipped non-open alerts: {skipped_non_open}")
    print(f"Skipped due to source_ip filter: {skipped_source_ip}")
    print(f"Failed: {failed}")

    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
