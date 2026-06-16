"""
okta_security_log.py
Pulls failed authentication events from the Okta System Log API.
Outputs a summary to console and a CSV for deeper analysis.

Usage:
    python okta_security_log.py [--hours 24] [--output failed_auth.csv]

Environment variables required:
    OKTA_DOMAIN  e.g. https://dev-xxxxxxx.okta.com
    OKTA_TOKEN   Okta API token (SSWS format)

Okta System Log API reference:
    https://developer.okta.com/docs/reference/api/system-log/
Okta event types reference:
    https://developer.okta.com/docs/reference/api/event-types/
"""

import argparse
import csv
import os
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

import requests
from dotenv import load_dotenv

load_dotenv()

OKTA_DOMAIN = os.environ.get("OKTA_DOMAIN", "").rstrip("/")
OKTA_TOKEN = os.environ.get("OKTA_TOKEN", "")

if not OKTA_DOMAIN or not OKTA_TOKEN:
    sys.exit("Error: OKTA_DOMAIN and OKTA_TOKEN must be set in environment or .env file.")

HEADERS = {
    "Authorization": f"SSWS {OKTA_TOKEN}",
    "Accept": "application/json",
}

# Event types to monitor — extend as needed
MONITORED_EVENTS = [
    "user.session.start",       # All login attempts
    "user.authentication.auth_via_mfa",
    "user.account.lock",
    "security.threat.detected",
]


def get_log_events(since_iso, event_type, outcome_result=None):
    """Fetch system log events with optional outcome filter."""
    filter_parts = [f'eventType eq "{event_type}"']
    if outcome_result:
        filter_parts.append(f'outcome.result eq "{outcome_result}"')

    params = {
        "filter": " and ".join(filter_parts),
        "since": since_iso,
        "limit": 1000,
    }

    url = f"{OKTA_DOMAIN}/api/v1/logs"
    events = []

    while url:
        r = requests.get(url, headers=HEADERS, params=params if "okta.com/api/v1/logs?" not in url else None, timeout=30)
        r.raise_for_status()
        events.extend(r.json())

        # Cursor pagination via Link header
        url = None
        params = None  # Only pass params on first request
        link_header = r.headers.get("Link", "")
        for part in link_header.split(","):
            if 'rel="next"' in part:
                url = part.strip().split(";")[0].strip().strip("<>")

    return events


def parse_event(event):
    """Extract the fields we care about from a raw log event."""
    client = event.get("client", {}) or {}
    actor = event.get("actor", {}) or {}
    outcome = event.get("outcome", {}) or {}
    geo = client.get("geographicalContext", {}) or {}

    return {
        "timestamp": event.get("published", "")[:19].replace("T", " "),
        "event_type": event.get("eventType", ""),
        "actor": actor.get("displayName", ""),
        "actor_login": actor.get("alternateId", ""),
        "outcome": outcome.get("result", ""),
        "reason": outcome.get("reason", ""),
        "ip_address": client.get("ipAddress", ""),
        "user_agent": client.get("userAgent", {}).get("rawUserAgent", "")[:80],
        "country": geo.get("country", ""),
        "city": geo.get("city", ""),
    }


def main():
    parser = argparse.ArgumentParser(description="Pull Okta security log events.")
    parser.add_argument("--hours", type=int, default=24, help="Look-back window in hours (default: 24)")
    parser.add_argument("--output", default="failed_auth.csv", help="Output CSV path")
    args = parser.parse_args()

    since = (datetime.now(timezone.utc) - timedelta(hours=args.hours)).isoformat()
    print(f"Fetching events from the last {args.hours}h ({since[:19]} UTC)...")

    # Fetch failed logins
    failed_events = get_log_events(since, "user.session.start", outcome_result="FAILURE")
    parsed = [parse_event(e) for e in failed_events]

    print(f"\nFailed login attempts: {len(parsed)}")

    if parsed:
        # Top offenders by actor
        by_actor = Counter(e["actor_login"] for e in parsed)
        print("\nTop accounts with failed logins:")
        for login, count in by_actor.most_common(5):
            print(f"  {login:<40} {count} attempts")

        # Top source IPs
        by_ip = Counter(e["ip_address"] for e in parsed if e["ip_address"])
        print("\nTop source IPs:")
        for ip, count in by_ip.most_common(5):
            print(f"  {ip:<20} {count} attempts")

        # Top countries
        by_country = Counter(e["country"] for e in parsed if e["country"])
        if by_country:
            print("\nTop countries:")
            for country, count in by_country.most_common(5):
                print(f"  {country:<25} {count} attempts")

        # Write CSV
        with open(args.output, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=parsed[0].keys())
            writer.writeheader()
            writer.writerows(parsed)
        print(f"\nFull report written to: {args.output}")

    # Also check for locked accounts
    locked_events = get_log_events(since, "user.account.lock")
    if locked_events:
        print(f"\n⚠  Locked accounts in this period: {len(locked_events)}")
        for e in locked_events[:5]:
            actor = e.get("target", [{}])[0].get("displayName", "Unknown")
            ts = e.get("published", "")[:19]
            print(f"  {ts}  {actor}")


if __name__ == "__main__":
    main()
