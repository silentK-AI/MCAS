from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Tuple

from mme.utils.json_io import read_json
from adaptive_engine import AdaptiveEngine


class QuestionService:
    def __init__(self, bank_path: Path):
        self.bank_path = bank_path
        self._bank: Dict[str, dict] = {}
        self._ordered_ids: list[str] = []
        self._engine: AdaptiveEngine | None = None
        self.reload()

    def reload(self) -> None:
        data = read_json(self.bank_path)
        questions = data.get("questions", [])
        self._bank = {item["id"]: item for item in questions}
        self._ordered_ids = [item["id"] for item in questions]
        self._engine = AdaptiveEngine(self._bank)

    @property
    def question_bank(self) -> Dict[str, dict]:
        return self._bank

    @property
    def ordered_ids(self) -> list[str]:
        return self._ordered_ids

    @property
    def adaptive_engine(self) -> AdaptiveEngine:
        assert self._engine is not None
        return self._engine

    def get_question(self, qid: str) -> dict:
        return self._bank[qid]

    def get_all(self) -> Tuple[Dict[str, dict], list[str]]:
        return self._bank, self._ordered_ids
