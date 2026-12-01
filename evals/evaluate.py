"""Score extracted action items against a human-labeled set.

Usage:
    python evals/evaluate.py <meeting_id> evals/labeled.json
"""

import json
import sys
from difflib import SequenceMatcher

import requests

API = "http://localhost:8000"


def evaluate(meeting_id: str, labeled_path: str) -> dict:
    meeting = requests.get(f"{API}/api/meetings/{meeting_id}", timeout=30).json()
    gold = json.loads(open(labeled_path, encoding="utf-8").read())
    predicted = [item for item in meeting["items"] if item["kind"] == "action"]

    used: set[int] = set()
    true_positives = 0
    owner_hits = 0
    due_hits = 0

    for expected in gold:
        best_score, best_index = 0.0, -1
        for index, item in enumerate(predicted):
            if index in used:
                continue
            score = SequenceMatcher(
                None, expected["text"].lower(), item["text"].lower()
            ).ratio()
            if score > best_score:
                best_score, best_index = score, index
        if best_score >= 0.55 and best_index >= 0:
            used.add(best_index)
            true_positives += 1
            item = predicted[best_index]
            if expected.get("owner") and item.get("owner"):
                owner_hits += int(
                    expected["owner"].lower() == item["owner"].lower()
                )
            if expected.get("due_date") and item.get("due_date"):
                due_hits += 1

    precision = true_positives / len(predicted) if predicted else 0.0
    recall = true_positives / len(gold) if gold else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    report = {
        "gold_items": len(gold),
        "predicted_items": len(predicted),
        "true_positives": true_positives,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "owner_accuracy": round(owner_hits / len(gold), 3) if gold else 0.0,
        "due_date_coverage": round(due_hits / len(gold), 3) if gold else 0.0,
        "human_override_rate": "measure from your review UI (rejects / total items)",
    }
    return report


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("Usage: python evals/evaluate.py <meeting_id> [labeled.json]")
    labeled = sys.argv[2] if len(sys.argv) > 2 else "evals/labeled.json"
    print(json.dumps(evaluate(sys.argv[1], labeled), indent=2))
