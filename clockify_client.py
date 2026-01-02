"""Clockify API client for exporting data."""

import requests
from typing import Optional


class ClockifyClient:
    BASE_URL = "https://api.clockify.me/api/v1"

    def __init__(self, api_key: str, workspace_id: str):
        self.api_key = api_key
        self.workspace_id = workspace_id
        self.session = requests.Session()
        self.session.headers.update({
            "X-Api-Key": api_key,
            "Content-Type": "application/json"
        })

    def _get_paginated(self, endpoint: str, params: Optional[dict] = None) -> list:
        """Fetch all pages of a paginated endpoint."""
        results = []
        page = 1
        page_size = 100

        while True:
            request_params = {"page": page, "page-size": page_size}
            if params:
                request_params.update(params)

            response = self.session.get(
                f"{self.BASE_URL}{endpoint}",
                params=request_params
            )
            response.raise_for_status()
            data = response.json()

            if not data:
                break

            results.extend(data)

            if len(data) < page_size:
                break

            page += 1

        return results

    def get_clients(self) -> list:
        """Fetch all clients from the workspace."""
        endpoint = f"/workspaces/{self.workspace_id}/clients"
        return self._get_paginated(endpoint)

    def get_projects(self) -> list:
        """Fetch all projects from the workspace."""
        endpoint = f"/workspaces/{self.workspace_id}/projects"
        return self._get_paginated(endpoint)

    def get_time_entries(self, user_id: str, start_date: Optional[str] = None, end_date: Optional[str] = None) -> list:
        """Fetch all time entries for a user."""
        endpoint = f"/workspaces/{self.workspace_id}/user/{user_id}/time-entries"
        params = {}
        if start_date:
            params["start"] = start_date
        if end_date:
            params["end"] = end_date
        return self._get_paginated(endpoint, params)

    def get_current_user(self) -> dict:
        """Get the current authenticated user."""
        response = self.session.get(f"{self.BASE_URL}/user")
        response.raise_for_status()
        return response.json()

    def get_workspace_users(self) -> list:
        """Fetch all users in the workspace."""
        endpoint = f"/workspaces/{self.workspace_id}/users"
        return self._get_paginated(endpoint)

    def get_tasks(self, project_id: str) -> list:
        """Fetch all tasks for a project."""
        endpoint = f"/workspaces/{self.workspace_id}/projects/{project_id}/tasks"
        return self._get_paginated(endpoint)

    def export_all(self) -> dict:
        """Export all clients, projects, and time entries."""
        print("Fetching clients...")
        clients = self.get_clients()
        print(f"  Found {len(clients)} clients")

        print("Fetching projects...")
        projects = self.get_projects()
        print(f"  Found {len(projects)} projects")

        print("Fetching tasks for each project...")
        tasks_by_project = {}
        for project in projects:
            project_tasks = self.get_tasks(project["id"])
            if project_tasks:
                tasks_by_project[project["id"]] = project_tasks
        print(f"  Found tasks for {len(tasks_by_project)} projects")

        print("Fetching workspace users...")
        users = self.get_workspace_users()
        print(f"  Found {len(users)} users")

        print("Fetching time entries for all users...")
        all_time_entries = []
        for user in users:
            user_entries = self.get_time_entries(user["id"])
            all_time_entries.extend(user_entries)
            print(f"  User {user.get('name', user['id'])}: {len(user_entries)} entries")

        print(f"  Total: {len(all_time_entries)} time entries")

        return {
            "clients": clients,
            "projects": projects,
            "tasks_by_project": tasks_by_project,
            "time_entries": all_time_entries,
            "users": users
        }
