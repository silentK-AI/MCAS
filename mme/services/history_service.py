from __future__ import annotations

import uuid
from datetime import datetime
from typing import Dict


class HistoryService:
    def __init__(self, attempt_repository):
        self.attempt_repository = attempt_repository

    def build_record(self, *, result: dict, mode: str, n_questions: int, student: Dict[str, str]) -> dict:
        return {
            "id": str(uuid.uuid4())[:8],
            "time": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "score_120": result["score_120"],
            "pct": result["pct"],
            "theta_raw": result["theta_raw"],
            "module_summary": result["module_summary"],
            "n_questions": n_questions,
            "mode": mode,
            "student": student,
            "result": result,
        }

    def save_record(self, record: dict) -> None:
        self.attempt_repository.save_attempt(record)

    def list_records(self):
        return self.attempt_repository.list_attempts()

    def get_record(self, rid: str):
        return self.attempt_repository.get_attempt(rid)
