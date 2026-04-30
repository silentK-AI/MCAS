from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from mme.repositories.db import get_db

SCHEMA = """
CREATE TABLE IF NOT EXISTS attempts (
  id TEXT PRIMARY KEY,
  created_at TEXT NOT NULL,
  student_name TEXT,
  student_grade TEXT,
  student_class TEXT,
  mode TEXT NOT NULL,
  n_questions INTEGER NOT NULL,
  score_120 REAL NOT NULL,
  pct REAL NOT NULL,
  theta_raw REAL NOT NULL,
  result_json TEXT NOT NULL
);
"""


class AttemptRepository:
    def init_db(self) -> None:
        db = get_db()
        db.executescript(SCHEMA)
        db.commit()

    def migrate_legacy_history(self, legacy_path: Path) -> None:
        if not legacy_path.exists():
            return
        db = get_db()
        row = db.execute("SELECT COUNT(*) AS c FROM attempts").fetchone()
        if row and row["c"]:
            return
        try:
            records = json.loads(legacy_path.read_text(encoding="utf-8"))
        except Exception:
            return
        for rec in records:
            self.save_attempt(rec)
        db.commit()

    def save_attempt(self, record: Dict[str, Any]) -> None:
        db = get_db()
        student = record.get("student", {}) or {}
        db.execute(
            """
            INSERT OR REPLACE INTO attempts
            (id, created_at, student_name, student_grade, student_class, mode, n_questions, score_120, pct, theta_raw, result_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["id"],
                record["time"],
                student.get("name", ""),
                student.get("grade", ""),
                student.get("class_name", ""),
                record.get("mode", "standard"),
                record.get("n_questions", 0),
                record["score_120"],
                record["pct"],
                record["theta_raw"],
                json.dumps(record["result"], ensure_ascii=False),
            ),
        )
        db.commit()

    def list_attempts(self) -> List[Dict[str, Any]]:
        db = get_db()
        rows = db.execute(
            "SELECT * FROM attempts ORDER BY datetime(created_at) DESC, rowid DESC"
        ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def get_attempt(self, rid: str) -> Optional[Dict[str, Any]]:
        db = get_db()
        row = db.execute("SELECT * FROM attempts WHERE id = ?", (rid,)).fetchone()
        return self._row_to_record(row) if row else None

    def _row_to_record(self, row) -> Dict[str, Any]:
        result = json.loads(row["result_json"])
        return {
            "id": row["id"],
            "time": row["created_at"],
            "score_120": row["score_120"],
            "pct": row["pct"],
            "theta_raw": row["theta_raw"],
            "module_summary": result.get("module_summary", []),
            "n_questions": row["n_questions"],
            "mode": row["mode"],
            "student": {
                "name": row["student_name"] or "",
                "grade": row["student_grade"] or "",
                "class_name": row["student_class"] or "",
            },
            "result": result,
        }
