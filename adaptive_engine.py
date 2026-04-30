# -*- coding: utf-8 -*-
"""
自适应测评引擎 (CAT - Computerized Adaptive Testing)
基于 IRT 2PL 模型 + EAP 贝叶斯估计 + 多目标选题
"""

import math
import random
from collections import defaultdict
from typing import Dict, List, Tuple, Optional

# --------------- IRT 概率模型 ---------------

def irt_prob(theta: float, a: float, b: float) -> float:
    """
    IRT 2PL 模型：给定能力 θ、区分度 a、难度 b 时答对概率
    P(θ) = 1 / (1 + exp(-a(θ - b)))
    """
    z = a * (theta - b)
    if z > 30:
        return 1.0
    if z < -30:
        return 0.0
    return 1.0 / (1.0 + math.exp(-z))


def irt_info(theta: float, a: float, b: float) -> float:
    """
    Fisher 信息函数
    I(θ) = a² · P(θ) · (1 - P(θ))
    信息量在 P = 0.5 (θ = b) 时最大
    """
    p = irt_prob(theta, a, b)
    return a * a * p * (1.0 - p)


# --------------- 积分节点（EAP 用） ---------------

N_QUAD = 61
_QUAD_POINTS = [(-4.0 + 8.0 * i / (N_QUAD - 1)) for i in range(N_QUAD)]
_QUAD_STEP = 8.0 / (N_QUAD - 1)


class AdaptiveEngine:
    """IRT 2PL 自适应测评引擎"""

    # -- 超参 --
    MIN_PER_MODULE = 3       # 每模块最少出题
    MAX_PER_MODULE = 15      # 每模块最多出题
    STARTUP_DIFF = 3.0       # 起始定标难度（原始）
    MIN_QUESTIONS = 15       # 至少答题数
    MAX_QUESTIONS = 45       # 最多答题数
    SE_THRESHOLD = 0.30      # 精度目标
    STABLE_WINDOW = 5        # θ 稳定窗口
    STABLE_DELTA = 0.05      # θ 稳定阈值

    # 选题目标函数权重
    W_INFO = 0.50            # 信息量权重
    W_MODULE = 0.25          # 模块覆盖权重
    W_ERROR = 0.15           # 错因追问权重
    W_EXPOSURE = 0.10        # 曝光惩罚权重

    def __init__(self, question_bank: Dict):
        """
        question_bank: {qid: {id, text, options, answer, difficulty, irt_a, irt_b, tags, module, ...}}
        """
        self.question_bank = question_bank
        self.build_indices()

    def build_indices(self):
        """构建题库索引"""
        self.by_module: Dict[str, List[str]] = defaultdict(list)
        self.by_tag: Dict[str, List[str]] = defaultdict(list)

        for qid, q in self.question_bank.items():
            module = q.get("module", "")
            tags = q.get("tags", [])
            self.by_module[module].append(qid)
            for tag in tags:
                self.by_tag[tag].append(qid)

    # --------------- IRT 参数提取 ---------------

    def _get_irt_params(self, qid: str) -> Tuple[float, float]:
        """获取题目的 IRT 参数 (a, b)"""
        q = self.question_bank[qid]
        a = q.get("irt_a", 1.0)
        b = q.get("irt_b", 0.0)
        return a, b

    # --------------- 得分计算 ---------------

    @staticmethod
    def compute_score(correct: set, selected: set) -> float:
        """
        多选题得分：选项级二值判断
        每个选项都视为一个判断：正确选中/正确未选 = 1，错选/漏选 = 0
        得分 = 正确判断数 / 选项总数(4)
        """
        all_opts = {"A", "B", "C", "D"}
        n_correct_judgements = 0
        for opt in all_opts:
            should_select = opt in correct
            did_select = opt in selected
            if should_select == did_select:
                n_correct_judgements += 1
        return n_correct_judgements / len(all_opts)

    # --------------- 能力估计 ---------------

    def estimate_ability(self, responses: Dict[str, List[str]]) -> float:
        """
        EAP (Expected A Posteriori) 贝叶斯能力估计
        先验: N(0, 1)
        返回 θ 的后验期望
        """
        if not responses:
            return 0.0
        theta, _ = self._eap(responses)
        return theta

    def calculate_standard_error(self, responses: Dict[str, List[str]]) -> float:
        """
        基于 EAP 后验分布的标准误
        """
        if not responses:
            return 3.0
        _, se = self._eap(responses)
        return se

    def _eap(self, responses: Dict[str, List[str]]) -> Tuple[float, float]:
        """
        EAP 贝叶斯后验期望估计

        在 θ ∈ [-4, 4] 上取 N_QUAD 个积分节点：
        1) 对每个节点计算 log-likelihood
        2) 加上先验 N(0, 1)
        3) 归一化得到后验分布
        4) 计算后验期望和后验标准差
        """
        # 预计算每道题的得分和 IRT 参数
        scored_items = []
        for qid, selected in responses.items():
            if qid not in self.question_bank:
                continue
            q = self.question_bank[qid]
            correct = set(q.get("answer", []))
            selected_set = set(selected)
            score = self.compute_score(correct, selected_set)
            a, b = self._get_irt_params(qid)
            scored_items.append((score, a, b))

        if not scored_items:
            return 0.0, 3.0

        # 计算每个积分节点的 log 后验
        log_posteriors = []
        for t in _QUAD_POINTS:
            # log 先验 N(0, 1)
            log_prior = -0.5 * t * t

            # log 似然
            log_lik = 0.0
            for score, a, b in scored_items:
                p = irt_prob(t, a, b)
                # 避免 log(0)
                p = max(1e-10, min(1.0 - 1e-10, p))
                log_lik += score * math.log(p) + (1.0 - score) * math.log(1.0 - p)

            log_posteriors.append(log_prior + log_lik)

        # 数值稳定的归一化
        max_lp = max(log_posteriors)
        posteriors = [math.exp(lp - max_lp) for lp in log_posteriors]
        total = sum(posteriors)
        if total == 0:
            return 0.0, 3.0
        posteriors = [p / total for p in posteriors]

        # 后验期望
        theta_hat = sum(t * p for t, p in zip(_QUAD_POINTS, posteriors))
        # 后验标准差
        var = sum((t - theta_hat) ** 2 * p for t, p in zip(_QUAD_POINTS, posteriors))
        se = math.sqrt(max(var, 1e-10))

        return round(theta_hat, 3), round(se, 3)

    # --------------- 起始选题 ---------------

    def get_startup_questions(self) -> List[str]:
        """
        模块定标策略：每个模块选 1 道难度≈3（中等）的题
        共 5 题作为初始定标池
        """
        if not self.question_bank:
            return []

        startup = []
        for module, qids in self.by_module.items():
            if not qids:
                continue
            best = min(qids, key=lambda qid:
                abs(self.question_bank[qid].get("difficulty", 3.0) - self.STARTUP_DIFF))
            startup.append(best)

        random.shuffle(startup)
        return startup

    # --------------- 选题策略 ---------------

    def select_next_question(
        self,
        responses: Dict[str, List[str]],
        theta: float,
        module_coverage: Dict[str, int],
        tag_errors: Dict[str, int],
        used_qids: set
    ) -> Optional[str]:
        """
        多目标选题：
        Score(q) = w1 × Info(θ,q) + w2 × ModuleBonus(q) + w3 × ErrorProbe(q) - w4 × Exposure(q)
        """
        available = set(self.question_bank.keys()) - used_qids
        if not available:
            return None

        best_qid = None
        best_score = -float("inf")

        # 预计算模块覆盖状态
        under_covered = {
            mod for mod, count in module_coverage.items()
            if count < self.MIN_PER_MODULE
        }
        over_covered = {
            mod for mod, count in module_coverage.items()
            if count >= self.MAX_PER_MODULE
        }

        # 有连续错误的标签
        hot_tags = {tag for tag, cnt in tag_errors.items() if cnt >= 2}

        for qid in available:
            q = self.question_bank[qid]
            a, b = self._get_irt_params(qid)
            mod = q.get("module", "")

            # 模块上限过滤
            if mod in over_covered:
                continue

            # 1) 信息量
            info = irt_info(theta, a, b)
            # 归一化到 [0, 1]（a² / 4 是理论最大值）
            max_info = a * a / 4.0
            norm_info = info / max_info if max_info > 0 else 0

            # 2) 模块覆盖奖励
            if mod in under_covered:
                mod_bonus = 1.0
            else:
                mod_bonus = 0.0

            # 3) 错因追问
            q_tags = set(q.get("tags", []))
            if hot_tags & q_tags:
                error_bonus = 1.0
            else:
                error_bonus = 0.0

            # 4) 曝光惩罚（当前无历史数据，暂用随机扰动）
            exposure_penalty = random.random() * 0.3

            # 综合评分
            score = (
                self.W_INFO * norm_info
                + self.W_MODULE * mod_bonus
                + self.W_ERROR * error_bonus
                - self.W_EXPOSURE * exposure_penalty
            )

            if score > best_score:
                best_score = score
                best_qid = qid

        return best_qid

    # --------------- 停止条件 ---------------

    def check_stopping_condition(
        self,
        responses: Dict[str, List[str]],
        module_coverage: Dict[str, int],
        standard_error: float,
        theta_history: Optional[List[float]] = None,
        max_questions: int = 0,
    ) -> Tuple[bool, str]:
        """
        三级停止条件：
        1) 精度达标 + 模块全覆盖 → 正常结束
        2) 答题上限 → 强制结束
        3) θ 估计稳定 + 模块覆盖 → 信息饱和结束
        """
        n_answered = len(responses)
        max_q = max_questions if max_questions > 0 else self.MAX_QUESTIONS
        all_covered = all(v >= self.MIN_PER_MODULE for v in module_coverage.values())

        # 优先级 1：精度达标 + 覆盖达标
        if n_answered >= self.MIN_QUESTIONS and standard_error <= self.SE_THRESHOLD and all_covered:
            return True, f"✅ 精度与覆盖均已达标 (SE={standard_error:.3f}, n={n_answered})"

        # 优先级 2：答题上限
        if n_answered >= max_q:
            return True, f"⏹️ 已达最大答题数限制 ({max_q}题)"

        # 优先级 3：θ 稳定 + 覆盖
        if theta_history and len(theta_history) >= self.STABLE_WINDOW and all_covered:
            recent = theta_history[-self.STABLE_WINDOW:]
            delta = max(recent) - min(recent)
            if delta < self.STABLE_DELTA and n_answered >= self.MIN_QUESTIONS:
                return True, f"📊 能力估计已稳定 (Δθ={delta:.3f}, n={n_answered})"

        return False, ""

    # --------------- 工具方法 ---------------

    def update_tag_errors(
        self,
        qid: str,
        is_correct: bool,
        tag_errors: Dict[str, int]
    ) -> Dict[str, int]:
        """更新知识点错误计数"""
        if qid not in self.question_bank:
            return tag_errors
        tags = self.question_bank[qid].get("tags", [])
        for tag in tags:
            if is_correct:
                tag_errors[tag] = 0
            else:
                tag_errors[tag] = tag_errors.get(tag, 0) + 1
        return tag_errors

    def get_module_theta(
        self,
        responses: Dict[str, List[str]]
    ) -> Dict[str, Tuple[float, float]]:
        """
        分模块估计 θ
        返回 {module_label: (theta, se)}
        """
        mod_resp: Dict[str, Dict[str, List[str]]] = defaultdict(dict)
        for qid, selected in responses.items():
            if qid not in self.question_bank:
                continue
            mod = self.question_bank[qid].get("module", "")
            mod_resp[mod][qid] = selected

        result = {}
        for mod, resp in mod_resp.items():
            if len(resp) < 2:
                result[mod] = (0.0, 3.0)
            else:
                theta, se = self._eap(resp)
                result[mod] = (theta, se)
        return result
