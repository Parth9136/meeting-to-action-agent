"""Live end-to-end smoke test. Starts the API, runs the full flow, then stops it.

Run from the project root:  python tests/smoke.py
"""

import subprocess
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
BASE = "http://127.0.0.1:8000"

TRANSCRIPT = (
    "[12.0s] Sarah: I'll send the revised budget to the client by Friday.\n"
    "[15.0s] John: Let's go with option B then.\n"
    "[20.0s] Sarah: I have completed the API integration that was assigned to me.\n"
    "[25.0s] John: Can someone book the venue? I'm blocked on the guest list."
)


def wait_for_server() -> None:
    for _ in range(80):
        try:
            requests.get(f"{BASE}/health", timeout=1)
            return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError("Backend did not start")


def main() -> None:
    process = subprocess.Popen(
        [str(PYTHON), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_for_server()
        health = requests.get(f"{BASE}/health", timeout=5).json()
        print("health:", health)

        created = requests.post(
            f"{BASE}/api/meetings/transcript",
            json={"title": "Smoke test sprint planning", "text": TRANSCRIPT},
            timeout=30,
        )
        created.raise_for_status()
        meeting_id = created.json()["id"]
        print("meeting:", meeting_id)

        for _ in range(80):
            meeting = requests.get(f"{BASE}/api/meetings/{meeting_id}", timeout=10).json()
            if meeting["status"] != "queued":
                break
            time.sleep(0.5)

        print("status:", meeting["status"])
        print("summary:", meeting["summary"])
        print("items:", len(meeting["items"]))
        for item in meeting["items"]:
            print(f"  [{item['kind']}] {item['text']} (confidence {item['confidence']})")

        actions = [item for item in meeting["items"] if item["kind"] == "action"]
        assert actions, "No action items were extracted"

        approved = requests.post(f"{BASE}/api/items/{actions[0]['id']}/approve", timeout=30).json()
        print("approved -> jira:", approved["jira_key"], "status:", approved["status"])

        finalized = requests.post(
            f"{BASE}/api/meetings/{meeting_id}/finalize",
            json={"channel": "both", "recipients": ["team@example.com"]},
            timeout=30,
        ).json()
        print("finalized:", finalized["channel"], finalized["results"])

        events = requests.get(f"{BASE}/api/meetings/{meeting_id}/events", timeout=10).json()
        print("trace steps:", [event["step"] for event in events])
        print("SMOKE TEST PASSED")
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except Exception:
            process.kill()


if __name__ == "__main__":
    main()
