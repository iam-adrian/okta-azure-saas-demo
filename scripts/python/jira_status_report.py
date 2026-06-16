"""
jira_status_report.py
Queries open Jira issues via the REST API and produces a status report
grouped by status and assignee. Outputs to CSV and console summary.

Usage:
    python jira_status_report.py [--project MY_PROJECT] [--output jira_report.csv]

Environment variables required:
    JIRA_URL    e.g. https://yourorg.atlassian.net
    JIRA_EMAIL  your Atlassian account email
    JIRA_TOKEN  Atlassian API token

Jira REST API v3 reference:
    https://developer.atlassian.com/cloud/jira/platform/rest/v3/
Search issues with JQL:
    https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-search/
"""

import argparse
import csv
import os
import sys
from collections import defaultdict

import requests
from dotenv import load_dotenv

load_dotenv()

JIRA_URL = os.environ.get("JIRA_URL", "").rstrip("/")
JIRA_EMAIL = os.environ.get("JIRA_EMAIL", "")
JIRA_TOKEN = os.environ.get("JIRA_TOKEN", "")

if not all([JIRA_URL, JIRA_EMAIL, JIRA_TOKEN]):
    sys.exit("Error: JIRA_URL, JIRA_EMAIL, and JIRA_TOKEN must be set.")

AUTH = (JIRA_EMAIL, JIRA_TOKEN)
HEADERS = {"Accept": "application/json", "Content-Type": "application/json"}


def get_all_issues(jql, fields="summary,status,assignee,priority,created,updated,issuetype"):
    """Fetch all issues matching the JQL query using startAt pagination."""
    all_issues = []
    start_at = 0
    page_size = 100

    while True:
        r = requests.get(
            f"{JIRA_URL}/rest/api/3/search",
            auth=AUTH,
            headers=HEADERS,
            params={
                "jql": jql,
                "startAt": start_at,
                "maxResults": page_size,
                "fields": fields,
            },
            timeout=30,
        )
        r.raise_for_status()
        data = r.json()
        all_issues.extend(data["issues"])

        total = data["total"]
        fetched = start_at + len(data["issues"])
        print(f"  Fetched {fetched}/{total} issues...", end="\r")

        if fetched >= total:
            break
        start_at += page_size

    print()  # newline after progress
    return all_issues


def parse_issue(issue):
    fields = issue.get("fields", {})
    assignee = fields.get("assignee")
    return {
        "key": issue.get("key", ""),
        "summary": fields.get("summary", ""),
        "status": (fields.get("status") or {}).get("name", ""),
        "assignee": assignee.get("displayName", "Unassigned") if assignee else "Unassigned",
        "priority": (fields.get("priority") or {}).get("name", ""),
        "issue_type": (fields.get("issuetype") or {}).get("name", ""),
        "created": (fields.get("created") or "")[:10],
        "updated": (fields.get("updated") or "")[:10],
    }


def print_summary(issues):
    by_status = defaultdict(list)
    by_assignee = defaultdict(int)

    for i in issues:
        by_status[i["status"]].append(i)
        by_assignee[i["assignee"]] += 1

    print("\nIssues by status:")
    print("-" * 40)
    for status, items in sorted(by_status.items()):
        print(f"  {status:<25} {len(items):>4}")

    print(f"\nTop assignees:")
    print("-" * 40)
    for assignee, count in sorted(by_assignee.items(), key=lambda x: -x[1])[:8]:
        print(f"  {assignee:<30} {count:>4}")


def main():
    parser = argparse.ArgumentParser(description="Generate a Jira issue status report.")
    parser.add_argument("--project", default=None, help="Jira project key (e.g. OPS, INFRA). Omit for all projects.")
    parser.add_argument("--output", default="jira_report.csv", help="Output CSV path")
    args = parser.parse_args()

    jql_parts = ["statusCategory != Done"]
    if args.project:
        jql_parts.insert(0, f'project = "{args.project}"')

    jql = " AND ".join(jql_parts) + " ORDER BY updated DESC"
    print(f"JQL: {jql}")
    print(f"Querying {JIRA_URL}...")

    raw_issues = get_all_issues(jql)
    issues = [parse_issue(i) for i in raw_issues]

    print(f"Total open issues: {len(issues)}")
    print_summary(issues)

    if issues:
        fieldnames = ["key", "summary", "status", "assignee", "priority", "issue_type", "created", "updated"]
        with open(args.output, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(issues)
        print(f"\nReport written to: {args.output}")


if __name__ == "__main__":
    main()
