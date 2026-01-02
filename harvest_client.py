"""Harvest API client for importing data."""

import requests
from datetime import datetime
from typing import Optional


class HarvestClient:
    BASE_URL = "https://api.harvestapp.com/v2"

    def __init__(self, access_token: str, account_id: str):
        self.access_token = access_token
        self.account_id = account_id
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {access_token}",
            "Harvest-Account-Id": account_id,
            "Content-Type": "application/json",
            "User-Agent": "Clockify-Migration-Tool"
        })

    def _get_paginated(self, endpoint: str, key: str) -> list:
        """Fetch all pages of a paginated endpoint."""
        results = []
        url = f"{self.BASE_URL}{endpoint}"

        while url:
            response = self.session.get(url)
            response.raise_for_status()
            data = response.json()
            results.extend(data.get(key, []))
            url = data.get("links", {}).get("next")

        return results

    def get_clients(self) -> list:
        """Fetch all existing clients."""
        return self._get_paginated("/clients", "clients")

    def get_projects(self) -> list:
        """Fetch all existing projects."""
        return self._get_paginated("/projects", "projects")

    def get_tasks(self) -> list:
        """Fetch all existing tasks."""
        return self._get_paginated("/tasks", "tasks")

    def get_users(self) -> list:
        """Fetch all users."""
        return self._get_paginated("/users", "users")

    def get_current_user(self) -> dict:
        """Get the current authenticated user."""
        response = self.session.get(f"{self.BASE_URL}/users/me")
        response.raise_for_status()
        return response.json()

    def create_client(self, name: str, address: Optional[str] = None, currency: str = "USD") -> dict:
        """Create a new client."""
        data = {"name": name, "currency": currency}
        if address:
            data["address"] = address

        response = self.session.post(f"{self.BASE_URL}/clients", json=data)
        response.raise_for_status()
        return response.json()

    def create_task(self, name: str, default_hourly_rate: Optional[float] = None, is_default: bool = False) -> dict:
        """Create a new task."""
        data = {
            "name": name,
            "is_default": is_default
        }
        if default_hourly_rate is not None:
            data["default_hourly_rate"] = default_hourly_rate

        response = self.session.post(f"{self.BASE_URL}/tasks", json=data)
        response.raise_for_status()
        return response.json()

    def create_project(
        self,
        name: str,
        client_id: int,
        is_billable: bool = True,
        bill_by: str = "none",
        budget_by: str = "none",
        is_active: bool = True,
        notes: Optional[str] = None,
        hourly_rate: Optional[float] = None
    ) -> dict:
        """Create a new project."""
        data = {
            "name": name,
            "client_id": client_id,
            "is_billable": is_billable,
            "bill_by": bill_by,
            "budget_by": budget_by,
            "is_active": is_active
        }
        if notes:
            data["notes"] = notes
        if hourly_rate and hourly_rate > 0:
            data["hourly_rate"] = hourly_rate
            data["bill_by"] = "Project"

        response = self.session.post(f"{self.BASE_URL}/projects", json=data)
        response.raise_for_status()
        return response.json()

    def assign_task_to_project(self, project_id: int, task_id: int) -> dict:
        """Assign a task to a project."""
        data = {"task_id": task_id}
        response = self.session.post(
            f"{self.BASE_URL}/projects/{project_id}/task_assignments",
            json=data
        )
        response.raise_for_status()
        return response.json()

    def get_project_task_assignments(self, project_id: int) -> list:
        """Get all task assignments for a project."""
        return self._get_paginated(
            f"/projects/{project_id}/task_assignments",
            "task_assignments"
        )

    def create_time_entry(
        self,
        project_id: int,
        task_id: int,
        spent_date: str,
        hours: Optional[float] = None,
        notes: Optional[str] = None,
        started_time: Optional[str] = None,
        ended_time: Optional[str] = None,
        user_id: Optional[int] = None,
        is_billable: bool = True
    ) -> dict:
        """Create a new time entry."""
        data = {
            "project_id": project_id,
            "task_id": task_id,
            "spent_date": spent_date,
            "billable": is_billable
        }

        if hours is not None:
            data["hours"] = hours
        if notes:
            data["notes"] = notes
        if started_time:
            data["started_time"] = started_time
        if ended_time:
            data["ended_time"] = ended_time
        if user_id:
            data["user_id"] = user_id

        response = self.session.post(f"{self.BASE_URL}/time_entries", json=data)
        response.raise_for_status()
        return response.json()

    def find_or_create_client(self, name: str, existing_clients: list) -> dict:
        """Find an existing client by name or create a new one."""
        for client in existing_clients:
            if client["name"].lower() == name.lower():
                return client
        return self.create_client(name)

    def find_or_create_task(self, name: str, existing_tasks: list) -> dict:
        """Find an existing task by name or create a new one."""
        for task in existing_tasks:
            if task["name"].lower() == name.lower():
                return task
        return self.create_task(name)

    def get_time_entries(self, from_date: Optional[str] = None, to_date: Optional[str] = None) -> list:
        """Fetch all time entries."""
        endpoint = "/time_entries"
        if from_date or to_date:
            params = []
            if from_date:
                params.append(f"from={from_date}")
            if to_date:
                params.append(f"to={to_date}")
            endpoint += "?" + "&".join(params)
        return self._get_paginated(endpoint, "time_entries")

    def delete_time_entry(self, entry_id: int) -> None:
        """Delete a time entry."""
        response = self.session.delete(f"{self.BASE_URL}/time_entries/{entry_id}")
        response.raise_for_status()

    def update_time_entry(self, entry_id: int, **kwargs) -> dict:
        """Update a time entry."""
        response = self.session.patch(
            f"{self.BASE_URL}/time_entries/{entry_id}",
            json=kwargs
        )
        response.raise_for_status()
        return response.json()
