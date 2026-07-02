#!/usr/bin/env python3
"""
ISP OTP Platform — Synthetic Health Monitor
Pings critical endpoints and exits non-zero on failure.
Designed for use as a cron job or external uptime-check command,
complementing (not replacing) Prometheus/Grafana.

Usage:
    python scripts/monitoring/smoke_test.py --base-url https://portal.yourdomain.com
"""
from __future__ import annotations

import argparse
import sys
import time
import urllib.request
import urllib.error
import json


CHECKS = [
    ("Liveness", "/health/live", 200),
    ("Readiness", "/health/ready", 200),
    ("Full health", "/health", None),  # 200 or 503, just must respond
]


def check_endpoint(base_url: str, path: str, expected_status: int | None, timeout: int = 10) -> tuple[bool, str]:
    url = f"{base_url.rstrip('/')}{path}"
    start = time.perf_counter()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "isp-otp-smoke-test"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
            status = resp.status
            body = resp.read().decode()
            if expected_status is not None and status != expected_status:
                return False, f"{path} → {status} (expected {expected_status}) in {elapsed_ms}ms"
            return True, f"{path} → {status} in {elapsed_ms}ms"
    except urllib.error.HTTPError as e:
        elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
        if expected_status is None and e.code == 503:
            # /health can legitimately return 503 when degraded — still "responded"
            return True, f"{path} → {e.code} (degraded) in {elapsed_ms}ms"
        return False, f"{path} → HTTP {e.code} in {elapsed_ms}ms"
    except Exception as e:
        return False, f"{path} → ERROR: {e}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Smoke-test ISP OTP Platform health endpoints")
    parser.add_argument("--base-url", default="http://localhost:8000", help="Base URL of the API")
    parser.add_argument("--json", action="store_true", help="Output JSON instead of text")
    args = parser.parse_args()

    results = []
    all_passed = True

    for name, path, expected in CHECKS:
        passed, message = check_endpoint(args.base_url, path, expected)
        results.append({"check": name, "passed": passed, "detail": message})
        all_passed = all_passed and passed

    if args.json:
        print(json.dumps({"all_passed": all_passed, "results": results}, indent=2))
    else:
        for r in results:
            icon = "✅" if r["passed"] else "❌"
            print(f"{icon} {r['check']}: {r['detail']}")
        print()
        print("All checks passed." if all_passed else "Some checks FAILED.")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
