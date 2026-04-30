from __future__ import annotations

import random
from typing import Dict

from mme.constants import MODULE_ORDER


class SessionService:
    def start_standard(self, ordered_ids: list[str], student: Dict[str, str]) -> dict:
        order = ordered_ids.copy()
        random.shuffle(order)
        return {
            "order": order,
            "responses": {},
            "current": 0,
            "mode": "standard",
            "student": student,
        }

    def start_adaptive(self, startup_qids: list[str], student: Dict[str, str]) -> dict:
        first_qid = startup_qids[0] if startup_qids else None
        return {
            "adaptive_mode": True,
            "adaptive_qids": [first_qid] if first_qid else [],
            "adaptive_startup_pool": startup_qids[1:] if len(startup_qids) > 1 else [],
            "adaptive_current": 0,
            "adaptive_responses": {},
            "adaptive_module_coverage": {m: 0 for m in MODULE_ORDER},
            "adaptive_tag_errors": {},
            "adaptive_used_qids": [],
            "adaptive_theta_history": [],
            "mode": "adaptive",
            "student": student,
        }
