"""Jira client with a file-backed mock mode.

Mock mode is the default so you can run the whole project without credentials.
Set JIRA_MOCK=false and fill in JIRA_* vars to use a real Jira instance.
"""

import json
from pathlib import Path

import requests

from app.config import settings


def _mock_file() -> Path:
    path = settings.data_path / "mock_jira.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text("[]", encoding="utf-8")
    return path


def _read_mock() -> list[dict]:
    return json.loads(_mock_file().read_text(encoding="utf-8"))


def _write_mock(issues: list[dict]) -> None:
    _mock_file().write_text(json.dumps(issues, indent=2, ensure_ascii=False), encoding="utf-8")


def _auth() -> tuple[str, str]:
    return (settings.JIRA_EMAIL, settings.JIRA_TOKEN)


def search_issues(query: str) -> list[dict]:
    """Return [{key, summary, status}] of candidate existing issues."""
    if settings.JIRA_MOCK:
        needle = query.lower()
        return [
            {"key": i["key"], "summary": i["summary"], "status": i.get("status", "To Do")}
            for i in _read_mock()
            if needle in i["summary"].lower()
        ]

    if not settings.JIRA_URL:
        return []
    url = f"{settings.JIRA_URL.rstrip('/')}/rest/api/2/search"
    safe = query.replace('"', '\\"')
    jql = f'project = {settings.JIRA_PROJECT_KEY} AND text ~ "{safe}" ORDER BY updated DESC'
    try:
        resp = requests.get(
            url,
            params={"jql": jql, "maxResults": 10},
            auth=_auth(),
            timeout=20,
        )
        resp.raise_for_status()
        return [
            {
                "key": i["key"],
                "summary": i["fields"]["summary"],
                "status": i["fields"].get("status", {}).get("name", ""),
            }
            for i in resp.json().get("issues", [])
        ]
    except Exception:
        return []


def _description(payload: dict) -> str:
    return "\n".join(
        [
            f"Task: {payload.get('text', '')}",
            f"Owner: {payload.get('owner') or 'Unassigned'}",
            f"Due: {payload.get('due_date') or 'Not specified'}",
            f"Source quote: {payload.get('source_quote', '')}",
            f"Meeting timestamp: {payload.get('timestamp_sec')}s",
            f"Screen evidence: {payload.get('frame_ref') or 'None'}",
            "Created automatically by Meeting-to-Action Agent.",
        ]
    )


def create_issue(payload: dict) -> dict:
    """Create a new issue. Returns {key, url, status}."""
    summary = payload.get("text", "Meeting action item")[:120]
    description = _description(payload)

    if settings.JIRA_MOCK:
        issues = _read_mock()
        number = len(issues) + 1
        key = f"{settings.JIRA_PROJECT_KEY}-{number}"
        issue = {
            "key": key,
            "summary": summary,
            "description": description,
            "status": "To Do",
            "owner": payload.get("owner"),
            "due": payload.get("due_date"),
        }
        issues.append(issue)
        _write_mock(issues)
        return {"key": key, "url": f"mock://jira/{key}", "status": "To Do"}

    url = f"{settings.JIRA_URL.rstrip('/')}/rest/api/2/issue"
    body = {
        "fields": {
            "project": {"key": settings.JIRA_PROJECT_KEY},
            "summary": summary,
            "description": description,
            "issuetype": {"name": "Task"},
        }
    }
    resp = requests.post(url, json=body, auth=_auth(), timeout=20)
    resp.raise_for_status()
    data = resp.json()
    return {
        "key": data.get("key", ""),
        "url": data.get("self", ""),
        "status": "To Do",
    }


def update_status(key: str, target: str = "Done") -> dict:
    """Transition an existing issue. Returns {key, status, note}."""
    if settings.JIRA_MOCK:
        issues = _read_mock()
        for issue in issues:
            if issue["key"] == key:
                issue["status"] = target
                _write_mock(issues)
                return {"key": key, "status": target, "note": "updated"}
        return {"key": key, "status": "not-found", "note": "issue not found in mock store"}

    base = settings.JIRA_URL.rstrip("/")
    transitions_url = f"{base}/rest/api/2/issue/{key}/transitions"
    try:
        resp = requests.get(transitions_url, auth=_auth(), timeout=20)
        resp.raise_for_status()
        transitions = resp.json().get("transitions", [])
        chosen = next(
            (t for t in transitions if t.get("name", "").lower() == target.lower()),
            None,
        )
        if chosen is None and target == "Done":
            chosen = next(
                (t for t in transitions if t.get("id") == settings.JIRA_DONE_TRANSITION_ID),
                None,
            )
        if chosen is None:
            return {"key": key, "status": "unchanged", "note": f"no transition named {target}"}
        requests.post(
            transitions_url,
            json={"transition": {"id": chosen["id"]}},
            auth=_auth(),
            timeout=20,
        ).raise_for_status()
        return {"key": key, "status": target, "note": "updated"}
    except Exception as exc:
        return {"key": key, "status": "error", "note": str(exc)}
