#!/usr/bin/env python3
"""
Task Categorization Tool

Analyzes time entry descriptions and assigns appropriate tasks in Harvest
based on keyword patterns.
"""

import os
import re
import argparse
from collections import Counter
from dotenv import load_dotenv

from harvest_client import HarvestClient


# Default task categories with their patterns
DEFAULT_TASK_PATTERNS = {
    "Meetings": [
        r"\b(call|meeting|sync|check.?in|1:1|onboarding|standup)\b",
        r"\b(soc2|chat with)\b",
    ],
    "Support": [
        r"^support$",
        r"\bsupport\b",
        r"\bintercom\b",
        r"\bcustomer support\b",
    ],
    "QA/Testing": [
        r"\bqa\b",
        r"\btesting\b",
    ],
    "Bug Fixes": [
        r"\b(bug|debug|debugging|fix|fixes|fixing)\b",
        r"\burgent\b",
    ],
    "Deployment": [
        r"\b(deploy|deployment|release|production|migration)\b",
    ],
    "Tickets": [
        r"\bticket",
        r"\b(trello|asana)\b",
    ],
    "Integrations": [
        r"\b(stripe|anthropic|openrouter|graphlit|klaviyo|zapier|cloudflare|mapbox)\b",
        r"\bapi\b",
        r"\bintegration",
        r"\bwebhook\b",
    ],
    "UI/Design": [
        r"\b(ui|homepage|design|redesign|responsive|viewport|css|styling)\b",
        r"\b(branding|fonts|layout)\b",
    ],
    "Planning": [
        r"\b(scoping|planning|project management|pm)\b",
        r"\b(phase \d|revisions?)\b",
    ],
    "Documentation": [
        r"\b(doc|guide|help docs)\b",
    ],
    "Development": [
        r"\b(build|implement|feature|page|component|setup|config)\b",
        r"^working$",
        r"^work$",
    ],
}

# Patterns for non-billable entries
NON_BILLABLE_PATTERNS = [
    r"\[non-billable\]",
    r"scoping call",
    r"check.?in with nick",
    r"client call",
]


def categorize_description(description: str, task_patterns: dict = None) -> str:
    """Categorize a time entry description based on keyword patterns."""
    if task_patterns is None:
        task_patterns = DEFAULT_TASK_PATTERNS

    if not description:
        return "Development"

    desc_lower = description.lower()

    # Check patterns in order (order matters for priority)
    pattern_order = [
        "Meetings", "Support", "QA/Testing", "Bug Fixes", "Deployment",
        "Tickets", "Integrations", "UI/Design", "Planning", "Documentation",
        "Development"
    ]

    for task_name in pattern_order:
        patterns = task_patterns.get(task_name, [])
        for pattern in patterns:
            if re.search(pattern, desc_lower, re.IGNORECASE):
                return task_name

    return "Development"  # Default fallback


def is_non_billable(description: str) -> bool:
    """Check if an entry should be marked as non-billable based on description."""
    if not description:
        return False

    desc_lower = description.lower()
    for pattern in NON_BILLABLE_PATTERNS:
        if re.search(pattern, desc_lower, re.IGNORECASE):
            return True
    return False


def ensure_tasks_exist(harvest: HarvestClient, task_names: list) -> dict:
    """Ensure all required tasks exist in Harvest, create if missing."""
    existing_tasks = harvest.get_tasks()
    existing_names = {t["name"].lower(): t for t in existing_tasks}

    task_ids = {}
    for task_name in task_names:
        if task_name.lower() in existing_names:
            task_ids[task_name] = existing_names[task_name.lower()]["id"]
        else:
            new_task = harvest.create_task(task_name)
            task_ids[task_name] = new_task["id"]
            print(f"  Created task: {task_name} (ID: {task_ids[task_name]})")

    return task_ids


def categorize_entries(harvest: HarvestClient, dry_run: bool = False) -> dict:
    """Categorize all time entries and update their tasks."""
    print("Fetching time entries...")
    entries = harvest.get_time_entries()
    print(f"Found {len(entries)} entries")

    # Get categorization breakdown first
    categorization = Counter()
    for entry in entries:
        notes = entry.get("notes", "") or ""
        if is_non_billable(notes):
            category = "Meetings (Non-billable)"
        else:
            category = categorize_description(notes)
        categorization[category] += 1

    print("\nCategorization breakdown:")
    for cat, count in categorization.most_common():
        print(f"  {cat}: {count}")

    if dry_run:
        print("\n[DRY-RUN] No changes made.")
        return categorization

    # Ensure all tasks exist
    print("\nEnsuring tasks exist...")
    task_names = list(DEFAULT_TASK_PATTERNS.keys()) + ["Meetings (Non-billable)"]
    task_ids = ensure_tasks_exist(harvest, task_names)

    # Get existing project task assignments
    print("Fetching project task assignments...")
    projects = harvest.get_projects()
    project_task_assignments = set()
    for p in projects:
        try:
            assignments = harvest.get_project_task_assignments(p["id"])
            for a in assignments:
                project_task_assignments.add((p["id"], a["task"]["id"]))
        except Exception:
            pass

    # Update entries
    print("\nUpdating entries...")
    updated = 0
    skipped = 0
    failed = 0

    for i, entry in enumerate(entries):
        notes = entry.get("notes", "") or ""

        if is_non_billable(notes):
            category = "Meetings (Non-billable)"
        else:
            category = categorize_description(notes)

        task_id = task_ids.get(category)
        if not task_id:
            skipped += 1
            continue

        # Skip if already using this task
        if entry["task"]["id"] == task_id:
            skipped += 1
            continue

        project_id = entry["project"]["id"]

        # Ensure task is assigned to project
        if (project_id, task_id) not in project_task_assignments:
            try:
                harvest.assign_task_to_project(project_id, task_id)
                project_task_assignments.add((project_id, task_id))
            except Exception:
                pass

        # Update the entry
        try:
            harvest.update_time_entry(entry["id"], task_id=task_id)
            updated += 1
        except Exception as e:
            failed += 1
            if failed <= 5:
                print(f"  Failed: {notes[:40]} -> {category}: {e}")

        if (i + 1) % 100 == 0:
            print(f"  Progress: {i + 1}/{len(entries)} ({updated} updated)")

    print(f"\nComplete!")
    print(f"  Updated: {updated}")
    print(f"  Skipped: {skipped}")
    print(f"  Failed: {failed}")

    return categorization


def main():
    parser = argparse.ArgumentParser(
        description="Categorize Harvest time entries based on description patterns"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview categorization without making changes"
    )
    parser.add_argument(
        "--analyze-only",
        action="store_true",
        help="Only analyze descriptions, don't update tasks"
    )
    args = parser.parse_args()

    load_dotenv()

    harvest_access_token = os.getenv("HARVEST_ACCESS_TOKEN")
    harvest_account_id = os.getenv("HARVEST_ACCOUNT_ID")

    if not harvest_access_token or not harvest_account_id:
        print("Error: HARVEST_ACCESS_TOKEN and HARVEST_ACCOUNT_ID must be set")
        exit(1)

    harvest = HarvestClient(harvest_access_token, harvest_account_id)

    if args.analyze_only:
        print("Analyzing time entry descriptions...")
        entries = harvest.get_time_entries()

        descriptions = Counter()
        for entry in entries:
            notes = entry.get("notes", "") or ""
            if notes:
                descriptions[notes] += 1

        print(f"\nUnique descriptions ({len(descriptions)} total):")
        for desc, count in descriptions.most_common(50):
            print(f"  {count:3d}x  {desc[:60]}")
    else:
        categorize_entries(harvest, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
