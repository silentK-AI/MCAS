from __future__ import annotations

import math
from typing import Dict, List

from adaptive_engine import AdaptiveEngine
from run_mme_pipeline import score_exam
from mme.services.analysis_service import build_analysis


def theta_to_score(theta: float, mu: float = 0.0, sigma: float = 1.2) -> float:
    """
    基于正态 CDF 的 θ→分数 映射
    θ ∈ [-4, 4] → Score ∈ [0, 120]

    使用 Abramowitz & Stegun 近似计算正态 CDF（避免 scipy 依赖）
    """
    z = (theta - mu) / sigma
    # Zelen & Severo 近似
    t = 1.0 / (1.0 + 0.2316419 * abs(z))
    d = 0.3989422804014327  # 1/sqrt(2*pi)
    p = d * math.exp(-0.5 * z * z) * (
        t * (0.319381530
             + t * (-0.356563782
                    + t * (1.781477937
                           + t * (-1.821255978
                                  + t * 1.330274429))))
    )
    if z > 0:
        cdf = 1.0 - p
    else:
        cdf = p
    score = 120.0 * cdf
    return round(max(0.0, min(120.0, score)), 1)


class ScoringService:
    def score_standard(self, question_bank: Dict[str, dict], responses: Dict[str, List[str]]) -> dict:
        result = score_exam(question_bank, responses)
        return build_analysis(result, question_bank)

    def score_adaptive(
        self,
        question_bank: Dict[str, dict],
        asked_qids: List[str],
        responses: Dict[str, List[str]],
        adaptive_engine: AdaptiveEngine,
        module_coverage: Dict[str, int],
        theta_history: List[float] | None = None,
    ) -> dict:
        subset_bank = {qid: question_bank[qid] for qid in asked_qids if qid in question_bank}
        subset_resp = {qid: sorted(set(responses.get(qid, []))) for qid in subset_bank.keys()}

        # IRT EAP 能力估计
        adaptive_theta = adaptive_engine.estimate_ability(subset_resp)
        adaptive_se = adaptive_engine.calculate_standard_error(subset_resp)
        ci_low = round(adaptive_theta - 1.96 * adaptive_se, 2)
        ci_high = round(adaptive_theta + 1.96 * adaptive_se, 2)

        # θ→分数映射（正态 CDF）
        adaptive_score_120 = theta_to_score(adaptive_theta)

        # 模块级 θ
        module_thetas = adaptive_engine.get_module_theta(subset_resp)

        result = score_exam(subset_bank, subset_resp)
        result = build_analysis(result, subset_bank)

        # 全对检测
        all_correct = bool(result.get("details")) and all(
            d.get("partial", 0) >= 1.0 for d in result["details"]
        )
        final_score_120 = 120.0 if all_correct else adaptive_score_120

        result["score_120"] = final_score_120
        result["theta_raw"] = round(adaptive_theta, 4)
        result["pct"] = round(final_score_120 / 120 * 100, 1)
        result["assessment_mode"] = "adaptive"
        result["adaptive_meta"] = {
            "n_questions": len(subset_bank),
            "theta": adaptive_theta,
            "se": adaptive_se,
            "ci_low": ci_low,
            "ci_high": ci_high,
            "score_ci_low": theta_to_score(ci_low),
            "score_ci_high": theta_to_score(ci_high),
            "asked_qids": asked_qids,
            "module_coverage": module_coverage,
            "theta_history": theta_history or [],
            "module_thetas": {
                mod: {"theta": round(t, 3), "se": round(s, 3)}
                for mod, (t, s) in module_thetas.items()
            },
        }
        return result
