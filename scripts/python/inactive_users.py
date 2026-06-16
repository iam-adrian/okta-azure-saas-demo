"""
inactive_users.py
Detects active Okta users with no login in the past N days.
Outputs a CSV report and prints a summary.

Usage:
    python inactive_users.py [--days 30] [--output inactive_users.csv]

Environment variables required:
    OKTA_DOMAIN  e.g. https://dev-xxxxxxx.okta.com
    OKTA_TOKEN   Okta API token (SSWS format)

Okta API reference:
    https://developer.okta.com/docs/reference/api/users/#list-users-with-a-filter
"""

import argparse
import csv
import os
import sys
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
    "Content-Type": "application/json",
}


def get_all_active_users():
    """Fetch all active users using cursor-based pagination."""
    url = f"{OKTA_DOMAIN}/api/v1/users?filter=status+eq+%22ACTIVE%22&limit=200"
    users = []

    while url:
        r = requests.get(url, headers=HEADERS, timeout=30)
        r.raise_for_status()
        users.extend(r.json())

        # Okta uses Link header for cursor-based pagination
        url = None
        link_header = r.headers.get("Link", "")
        for part in link_header.split(","):
            if 'rel="next"' in part:
                url = part.strip().split(";")[0].strip().strip("<>")

    return users


def find_inactive(users, cutoff_dt):
    """Return users whose lastLogin is before cutoff_dt or who have never logged in."""
    inactive = []
    for user in users:
        last_login = user.get("lastLogin")
        profile = user.get("profile", {})

        if last_login is None:
            # Never logged in — include as indefinitely inactive
            inactive.append({
                "login": profile.get("login", ""),
                "display_name": profile.get("displayName", ""),
                "email": profile.get("email", ""),
                "last_login": "Never",
                "days_inactive": "N/A",
                "created": user.get("created", ""),
            })
        else:
            last_dt = datetime.fromisoformat(last_login.replace("Z", "+00:00"))
            if last_dt < cutoff_dt:
                inactive.append({
                    "login": profile.get("login", ""),
                    "display_name": profile.get("displayName", ""),
                    "email": profile.get("email", ""),
                    "last_login": last_login,
                    "days_inactive": (datetime.now(timezone.utc) - last_dt).days,
                    "created": user.get("created", ""),
                })

    return sorted(inactive, key=lambda x: (x["days_inactive"] == "N/A", x["days_inactive"]))


def write_csv(inactive, output_path):
    if not inactive:
        print("No inactive users found.")
        return
    fieldnames = ["login", "display_name", "email", "last_login", "days_inactive", "created"]
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(inactive)
    print(f"Report written to: {output_path}")


def main():
    parser = argparse.ArgumentParser(description="Detect inactive Okta users.")
    parser.add_argument("--days", type=int, default=30, help="Inactivity threshold in days (default: 30)")
    parser.add_argument("--output", default="inactive_users.csv", help="Output CSV path")
    args = parser.parse_args()

    cutoff = datetime.now(timezone.utc) - timedelta(days=args.days)
    print(f"Fetching active users from {OKTA_DOMAIN}...")

    users = get_all_active_users()
    print(f"Total active users: {len(users)}")

    inactive = find_inactive(users, cutoff)
    print(f"Inactive for {args.days}+ days: {len(inactive)}")

    # Print top 10 to console
    print(f"\n{'Login':<35} {'Days inactive':<15} {'Last login'}")
    print("-" * 75)
    for u in inactive[:10]:
        print(f"{u['login']:<35} {str(u['days_inactive']):<15} {u['last_login'][:10] if u['last_login'] != 'Never' else 'Never'}")

    if len(inactive) > 10:
        print(f"  ... and {len(inactive) - 10} more (see CSV)")

    write_csv(inactive, args.output)


if __name__ == "__main__":
    main()
