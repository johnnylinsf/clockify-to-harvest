#!/usr/bin/env python3
"""
Clockify to Harvest Migration Tool

Migrates clients, projects, tasks, and time entries from Clockify to Harvest.
"""

import os
import sys
import json
import argparse
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

from clockify_client import ClockifyClient
from harvest_client import HarvestClient


def get_target_timezone() -> ZoneInfo:
    """Get target timezone from environment or default to America/Los_Angeles."""
    tz_name = os.getenv("TARGET_TIMEZONE", "America/Los_Angeles")
    return ZoneInfo(tz_name)


def parse_clockify_duration(duration_str: str) -> float:
    """Convert Clockify ISO 8601 duration (PT1H30M) to hours."""
    if not duration_str:
        return 0.0

    hours = 0.0
    duration = duration_str.replace("PT", "")

    if "H" in duration:
        h_parts = duration.split("H")
        hours += float(h_parts[0])
        duration = h_parts[1] if len(h_parts) > 1 else ""

    if "M" in duration:
        m_parts = duration.split("M")
        hours += float(m_parts[0]) / 60
        duration = m_parts[1] if len(m_parts) > 1 else ""

    if "S" in duration:
        s_parts = duration.split("S")
        hours += float(s_parts[0]) / 3600

    return round(hours, 2)


def parse_clockify_datetime(dt_str: str, target_tz: ZoneInfo = None) -> tuple[str, str]:
    """Parse Clockify datetime (UTC) to local date and time strings."""
    if not dt_str:
        return None, None

    if target_tz is None:
        target_tz = get_target_timezone()

    # Parse UTC datetime from Clockify
    dt_utc = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))

    # Convert to target timezone
    dt_local = dt_utc.astimezone(target_tz)

    date_str = dt_local.strftime("%Y-%m-%d")
    time_str = dt_local.strftime("%H:%M")
    return date_str, time_str


class Migrator:
    def __init__(self, clockify: ClockifyClient, harvest: HarvestClient, dry_run: bool = False):
        self.clockify = clockify
        self.harvest = harvest
        self.dry_run = dry_run

        # Mappings from Clockify IDs to Harvest IDs
        self.client_map = {}  # clockify_id -> harvest_id
        self.project_map = {}  # clockify_id -> harvest_id
        self.task_map = {}  # clockify_task_id -> harvest_task_id
        self.project_task_map = {}  # (harvest_project_id, harvest_task_id) -> task_assignment_id

        # Stats
        self.stats = {
            "clients_created": 0,
            "clients_skipped": 0,
            "projects_created": 0,
            "projects_skipped": 0,
            "tasks_created": 0,
            "tasks_skipped": 0,
            "time_entries_created": 0,
            "time_entries_skipped": 0,
            "time_entries_failed": 0
        }

    def migrate_clients(self, clockify_clients: list):
        """Migrate clients from Clockify to Harvest."""
        print("\n--- Migrating Clients ---")

        existing_clients = self.harvest.get_clients()
        existing_names = {c["name"].lower(): c for c in existing_clients}

        for client in clockify_clients:
            name = client["name"]

            if name.lower() in existing_names:
                print(f"  [SKIP] Client '{name}' already exists")
                self.client_map[client["id"]] = existing_names[name.lower()]["id"]
                self.stats["clients_skipped"] += 1
                continue

            if self.dry_run:
                print(f"  [DRY-RUN] Would create client: {name}")
                # Use a placeholder ID for dry-run mapping
                self.client_map[client["id"]] = f"dry-run-{client['id']}"
                self.stats["clients_created"] += 1
                continue

            try:
                new_client = self.harvest.create_client(name)
                self.client_map[client["id"]] = new_client["id"]
                print(f"  [OK] Created client: {name}")
                self.stats["clients_created"] += 1
            except Exception as e:
                print(f"  [ERROR] Failed to create client '{name}': {e}")

    def migrate_tasks(self, tasks_by_project: dict):
        """Migrate tasks from Clockify to Harvest."""
        print("\n--- Migrating Tasks ---")

        existing_tasks = self.harvest.get_tasks()
        existing_names = {t["name"].lower(): t for t in existing_tasks}

        # Collect all unique task names
        unique_tasks = {}
        for project_id, tasks in tasks_by_project.items():
            for task in tasks:
                unique_tasks[task["id"]] = task["name"]

        for task_id, task_name in unique_tasks.items():
            if task_name.lower() in existing_names:
                print(f"  [SKIP] Task '{task_name}' already exists")
                self.task_map[task_id] = existing_names[task_name.lower()]["id"]
                self.stats["tasks_skipped"] += 1
                continue

            if self.dry_run:
                print(f"  [DRY-RUN] Would create task: {task_name}")
                # Use a placeholder ID for dry-run mapping
                self.task_map[task_id] = f"dry-run-{task_id}"
                self.stats["tasks_created"] += 1
                continue

            try:
                new_task = self.harvest.create_task(task_name)
                self.task_map[task_id] = new_task["id"]
                existing_names[task_name.lower()] = new_task
                print(f"  [OK] Created task: {task_name}")
                self.stats["tasks_created"] += 1
            except Exception as e:
                print(f"  [ERROR] Failed to create task '{task_name}': {e}")

    def migrate_projects(self, clockify_projects: list, tasks_by_project: dict, default_client_id: int = None):
        """Migrate projects from Clockify to Harvest."""
        print("\n--- Migrating Projects ---")

        existing_projects = self.harvest.get_projects()
        existing_names = {p["name"].lower(): p for p in existing_projects}

        for project in clockify_projects:
            name = project["name"]
            clockify_client_id = project.get("clientId")

            # Get Harvest client ID
            harvest_client_id = None
            if clockify_client_id and clockify_client_id in self.client_map:
                harvest_client_id = self.client_map[clockify_client_id]
            elif default_client_id:
                harvest_client_id = default_client_id

            if not harvest_client_id:
                print(f"  [SKIP] Project '{name}' has no client mapping and no default client")
                self.stats["projects_skipped"] += 1
                continue

            if name.lower() in existing_names:
                print(f"  [SKIP] Project '{name}' already exists")
                self.project_map[project["id"]] = existing_names[name.lower()]["id"]
                self.stats["projects_skipped"] += 1
                continue

            if self.dry_run:
                print(f"  [DRY-RUN] Would create project: {name}")
                # Use a placeholder ID for dry-run mapping
                self.project_map[project["id"]] = f"dry-run-{project['id']}"
                self.stats["projects_created"] += 1
                continue

            try:
                # Get hourly rate from Clockify (stored in cents)
                hourly_rate_data = project.get("hourlyRate", {})
                hourly_rate = hourly_rate_data.get("amount", 0) / 100 if hourly_rate_data else 0

                new_project = self.harvest.create_project(
                    name=name,
                    client_id=harvest_client_id,
                    is_billable=project.get("billable", True),
                    notes=project.get("note", ""),
                    hourly_rate=hourly_rate
                )
                self.project_map[project["id"]] = new_project["id"]
                print(f"  [OK] Created project: {name}")
                self.stats["projects_created"] += 1

                # Assign tasks to project
                project_tasks = tasks_by_project.get(project["id"], [])
                for task in project_tasks:
                    if task["id"] in self.task_map:
                        harvest_task_id = self.task_map[task["id"]]
                        try:
                            assignment = self.harvest.assign_task_to_project(
                                new_project["id"],
                                harvest_task_id
                            )
                            self.project_task_map[(new_project["id"], harvest_task_id)] = assignment["id"]
                            print(f"      Assigned task '{task['name']}' to project")
                        except Exception as e:
                            print(f"      [ERROR] Failed to assign task: {e}")

            except Exception as e:
                print(f"  [ERROR] Failed to create project '{name}': {e}")

    def migrate_time_entries(self, clockify_entries: list, default_task_id: int = None):
        """Migrate time entries from Clockify to Harvest."""
        print("\n--- Migrating Time Entries ---")

        # Build a lookup of existing project task assignments
        for harvest_project_id in self.project_map.values():
            try:
                assignments = self.harvest.get_project_task_assignments(harvest_project_id)
                for assignment in assignments:
                    key = (harvest_project_id, assignment["task"]["id"])
                    self.project_task_map[key] = assignment["id"]
            except Exception:
                pass

        for entry in clockify_entries:
            clockify_project_id = entry.get("projectId")
            description = entry.get("description", "")

            if not clockify_project_id:
                print(f"  [SKIP] Entry has no project: {description[:50]}")
                self.stats["time_entries_skipped"] += 1
                continue

            if clockify_project_id not in self.project_map:
                print(f"  [SKIP] Entry project not mapped: {description[:50]}")
                self.stats["time_entries_skipped"] += 1
                continue

            harvest_project_id = self.project_map[clockify_project_id]

            # Get task ID
            clockify_task_id = entry.get("taskId")
            harvest_task_id = None

            if clockify_task_id and clockify_task_id in self.task_map:
                harvest_task_id = self.task_map[clockify_task_id]
            elif default_task_id:
                harvest_task_id = default_task_id

            if not harvest_task_id:
                print(f"  [SKIP] Entry has no task mapping: {description[:50]}")
                self.stats["time_entries_skipped"] += 1
                continue

            # Check if task is assigned to project
            if (harvest_project_id, harvest_task_id) not in self.project_task_map:
                if self.dry_run:
                    # Mark as assigned for dry-run
                    self.project_task_map[(harvest_project_id, harvest_task_id)] = True
                else:
                    try:
                        self.harvest.assign_task_to_project(harvest_project_id, harvest_task_id)
                        self.project_task_map[(harvest_project_id, harvest_task_id)] = True
                    except Exception as e:
                        print(f"  [ERROR] Could not assign task to project: {e}")
                        self.stats["time_entries_failed"] += 1
                        continue

            # Parse time data
            start_date, start_time = parse_clockify_datetime(entry.get("timeInterval", {}).get("start"))
            end_date, end_time = parse_clockify_datetime(entry.get("timeInterval", {}).get("end"))
            duration = entry.get("timeInterval", {}).get("duration")
            hours = parse_clockify_duration(duration)

            if not start_date:
                print(f"  [SKIP] Entry has no start date: {description[:50]}")
                self.stats["time_entries_skipped"] += 1
                continue

            if self.dry_run:
                print(f"  [DRY-RUN] Would create entry: {start_date} - {hours}h - {description[:30]}")
                self.stats["time_entries_created"] += 1
                continue

            try:
                # Get billable status from Clockify entry
                is_billable = entry.get("billable", True)

                # Use hours if available, otherwise use start/end times
                if hours and hours > 0:
                    self.harvest.create_time_entry(
                        project_id=harvest_project_id,
                        task_id=harvest_task_id,
                        spent_date=start_date,
                        hours=hours,
                        notes=description,
                        started_time=start_time,
                        ended_time=end_time,
                        is_billable=is_billable
                    )
                else:
                    # Entry with no duration - use start/end times
                    self.harvest.create_time_entry(
                        project_id=harvest_project_id,
                        task_id=harvest_task_id,
                        spent_date=start_date,
                        started_time=start_time,
                        ended_time=end_time,
                        notes=description,
                        is_billable=is_billable
                    )
                billable_str = "" if is_billable else " [non-billable]"
                print(f"  [OK] Created entry: {start_date} - {hours}h - {start_time}-{end_time} - {description[:30]}{billable_str}")
                self.stats["time_entries_created"] += 1
            except Exception as e:
                print(f"  [ERROR] Failed to create entry: {e}")
                self.stats["time_entries_failed"] += 1

    def print_stats(self):
        """Print migration statistics."""
        print("\n" + "=" * 50)
        print("MIGRATION SUMMARY")
        print("=" * 50)
        print(f"Clients:      {self.stats['clients_created']} created, {self.stats['clients_skipped']} skipped")
        print(f"Tasks:        {self.stats['tasks_created']} created, {self.stats['tasks_skipped']} skipped")
        print(f"Projects:     {self.stats['projects_created']} created, {self.stats['projects_skipped']} skipped")
        print(f"Time Entries: {self.stats['time_entries_created']} created, {self.stats['time_entries_skipped']} skipped, {self.stats['time_entries_failed']} failed")
        print("=" * 50)


def main():
    parser = argparse.ArgumentParser(description="Migrate data from Clockify to Harvest")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without making them")
    parser.add_argument("--export-only", action="store_true", help="Only export from Clockify, save to JSON")
    parser.add_argument("--import-from", type=str, help="Import from a previously exported JSON file")
    parser.add_argument("--default-client", type=str, help="Default Harvest client name for projects without clients")
    parser.add_argument("--default-task", type=str, help="Default Harvest task name for entries without tasks")
    args = parser.parse_args()

    # Load environment variables
    load_dotenv()

    clockify_api_key = os.getenv("CLOCKIFY_API_KEY")
    clockify_workspace_id = os.getenv("CLOCKIFY_WORKSPACE_ID")
    harvest_access_token = os.getenv("HARVEST_ACCESS_TOKEN")
    harvest_account_id = os.getenv("HARVEST_ACCOUNT_ID")

    # Validate Clockify credentials
    if not args.import_from:
        if not clockify_api_key or not clockify_workspace_id:
            print("Error: CLOCKIFY_API_KEY and CLOCKIFY_WORKSPACE_ID must be set")
            print("Copy .env.example to .env and fill in your credentials")
            sys.exit(1)

    # Validate Harvest credentials
    if not args.export_only:
        if not harvest_access_token or not harvest_account_id:
            print("Error: HARVEST_ACCESS_TOKEN and HARVEST_ACCOUNT_ID must be set")
            print("Copy .env.example to .env and fill in your credentials")
            sys.exit(1)

    # Export from Clockify or load from file
    if args.import_from:
        print(f"Loading data from {args.import_from}...")
        with open(args.import_from, "r") as f:
            data = json.load(f)
    else:
        print("Connecting to Clockify...")
        clockify = ClockifyClient(clockify_api_key, clockify_workspace_id)

        print("Exporting data from Clockify...")
        data = clockify.export_all()

        if args.export_only:
            filename = f"clockify_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            with open(filename, "w") as f:
                json.dump(data, f, indent=2)
            print(f"\nData exported to {filename}")
            return

    # Connect to Harvest
    print("\nConnecting to Harvest...")
    harvest = HarvestClient(harvest_access_token, harvest_account_id)

    # Verify connection
    try:
        user = harvest.get_current_user()
        print(f"Authenticated as: {user.get('first_name', '')} {user.get('last_name', '')}")
    except Exception as e:
        print(f"Error connecting to Harvest: {e}")
        sys.exit(1)

    # Set up default client if specified
    default_client_id = None
    if args.default_client:
        existing_clients = harvest.get_clients()
        client = harvest.find_or_create_client(args.default_client, existing_clients)
        default_client_id = client["id"]
        print(f"Using default client: {args.default_client} (ID: {default_client_id})")

    # Set up default task if specified
    default_task_id = None
    if args.default_task:
        existing_tasks = harvest.get_tasks()
        task = harvest.find_or_create_task(args.default_task, existing_tasks)
        default_task_id = task["id"]
        print(f"Using default task: {args.default_task} (ID: {default_task_id})")

    # Run migration
    if args.dry_run:
        print("\n*** DRY RUN MODE - No changes will be made ***\n")

    migrator = Migrator(None, harvest, dry_run=args.dry_run)

    migrator.migrate_clients(data["clients"])
    migrator.migrate_tasks(data.get("tasks_by_project", {}))
    migrator.migrate_projects(data["projects"], data.get("tasks_by_project", {}), default_client_id)
    migrator.migrate_time_entries(data["time_entries"], default_task_id)

    migrator.print_stats()


if __name__ == "__main__":
    main()
