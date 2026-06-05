from __future__ import annotations

from collections import Counter, defaultdict
from statistics import mean
from typing import Any


LEVEL_ORDER = ["弱", "中等偏弱", "中等", "中等偏强"]


def evaluate_evidence(
    hypothesis: dict[str, Any],
    sessions: list[dict[str, Any]],
    artifacts: list[dict[str, Any]],
    current_session_id: str | None = None,
) -> dict[str, Any]:
    hypothesis_id = hypothesis.get("hypothesis_id")
    related_sessions = [
        item for item in sessions if item.get("hypothesis_id") == hypothesis_id
    ]
    conditions = hypothesis.get("conditions", [])
    condition_counts = {
        condition: sum(1 for item in related_sessions if item.get("condition") == condition)
        for condition in conditions
    }
    condition_focus_averages = _condition_metric_averages(
        related_sessions,
        conditions,
        "focus_rating",
    )
    condition_interruption_averages = _condition_metric_averages(
        related_sessions,
        conditions,
        "interruption_count",
    )

    supporting_signals: list[str] = []
    weakening_factors: list[str] = []
    evidence_level = "弱"
    level_cap = "中等偏强"

    if len(related_sessions) == 0:
        weakening_factors.append("还没有 session 记录")
        next_needed_data = "先完成第一条学习 session 记录"
    elif len(related_sessions) < 3:
        weakening_factors.append("记录数少于 3，不能形成稳定判断")
        next_needed_data = "继续补充至少 3 条可比较记录"
    else:
        evidence_level = "中等"
        next_needed_data = "继续补充对照条件或相似任务记录"

    nonzero_counts = [count for count in condition_counts.values() if count > 0]
    if conditions and (len(nonzero_counts) < len(conditions) or _is_unbalanced(nonzero_counts)):
        level_cap = min_level(level_cap, "中等偏弱")
        weakening_factors.append("A/B 条件样本不平衡，证据上限为中等偏弱")
        missing_or_low = _condition_needing_more_data(condition_counts)
        next_needed_data = f"下一轮优先补充“{missing_or_low}”条件"

    task_types = {item.get("task_type") for item in related_sessions if item.get("task_type")}
    if len(task_types) > 1:
        weakening_factors.append("任务类型不一致，不能直接比较所有记录")

    difficulties = {item.get("difficulty") for item in related_sessions if item.get("difficulty")}
    if "低" in difficulties and "高" in difficulties and not _conditions_include_difficulty(conditions):
        level_cap = min_level(level_cap, "中等")
        weakening_factors.append("任务难度差异明显，下一轮尽量控制任务难度")

    confounder_counts = Counter(
        tag
        for item in related_sessions
        for tag in item.get("confounder_tags", [])
        if tag
    )
    frequent_confounders = [
        tag for tag, count in confounder_counts.items() if count >= 2
    ]
    heavy_confounder_sessions = sum(
        1 for item in related_sessions if len(item.get("confounder_tags", [])) >= 2
    )
    if frequent_confounders:
        weakening_factors.append(
            "需要控制的背景因素反复出现：" + "、".join(frequent_confounders)
        )
    if len(frequent_confounders) >= 3 and heavy_confounder_sessions >= max(3, len(related_sessions) // 2):
        level_cap = min_level(level_cap, "中等")
        weakening_factors.append("多类背景因素同时反复出现，当前暂不提升到更高等级")

    if _metrics_move_together(related_sessions):
        supporting_signals.append("自我评价、专注度和成果数量方向较一致")
        if len(related_sessions) >= 3:
            evidence_level = max_level(evidence_level, "中等")

    focus_condition_signal = _condition_focus_interruption_signal(related_sessions, conditions)
    if focus_condition_signal:
        supporting_signals.append(focus_condition_signal)

    focus_conflict = _completion_focus_direction_conflict(related_sessions, conditions)
    if focus_conflict:
        weakening_factors.append(focus_conflict)

    if condition_counts:
        best_condition = _best_condition_by_completion(related_sessions)
        if best_condition:
            supporting_signals.append(f"当前记录中“{best_condition}”自我评价相对更高")

    evidence_level = min_level(evidence_level, level_cap)

    if not supporting_signals:
        supporting_signals.append("目前还没有足够一致的支持信号")
    if not weakening_factors:
        weakening_factors.append("暂无明显削弱因素，但仍需继续收集记录")

    return {
        "hypothesis_id": hypothesis_id,
        "condition_counts": condition_counts,
        "condition_focus_averages": condition_focus_averages,
        "condition_interruption_averages": condition_interruption_averages,
        "evidence_level": evidence_level,
        "supporting_signals": supporting_signals,
        "weakening_factors": weakening_factors,
        "next_needed_data": next_needed_data,
    }


def upsert_evidence_state(
    evidence_states: list[dict[str, Any]],
    evidence: dict[str, Any],
) -> list[dict[str, Any]]:
    updated = [
        item
        for item in evidence_states
        if item.get("hypothesis_id") != evidence.get("hypothesis_id")
    ]
    updated.append(evidence)
    return updated


def min_level(left: str, right: str) -> str:
    return left if LEVEL_ORDER.index(left) <= LEVEL_ORDER.index(right) else right


def max_level(left: str, right: str) -> str:
    return left if LEVEL_ORDER.index(left) >= LEVEL_ORDER.index(right) else right


def _is_unbalanced(counts: list[int]) -> bool:
    if len(counts) <= 1:
        return True
    return max(counts) - min(counts) >= 2


def _condition_needing_more_data(condition_counts: dict[str, int]) -> str:
    if not condition_counts:
        return "待定条件"
    return min(condition_counts.items(), key=lambda item: item[1])[0]


def _conditions_include_difficulty(conditions: list[str]) -> bool:
    return any(
        any(keyword in str(condition) for keyword in ["难度", "高难", "中等难", "低难"])
        for condition in conditions
    )


def _find_session(
    sessions: list[dict[str, Any]],
    session_id: str | None,
) -> dict[str, Any] | None:
    if not session_id:
        return sessions[-1] if sessions else None
    for item in sessions:
        if item.get("session_id") == session_id:
            return item
    return None


def _metrics_move_together(sessions: list[dict[str, Any]]) -> bool:
    valid = [
        item
        for item in sessions
        if item.get("completion_rate") is not None
        and item.get("focus_rating") is not None
        and item.get("outcome_metric_value") is not None
    ]
    if len(valid) < 2:
        return False
    high_completion = [item for item in valid if item["completion_rate"] >= 70]
    low_completion = [item for item in valid if item["completion_rate"] < 70]
    if not high_completion or not low_completion:
        return False
    return (
        mean(item["focus_rating"] for item in high_completion)
        >= mean(item["focus_rating"] for item in low_completion)
        and mean(item["outcome_metric_value"] for item in high_completion)
        >= mean(item["outcome_metric_value"] for item in low_completion)
    )


def _best_condition_by_completion(sessions: list[dict[str, Any]]) -> str | None:
    grouped: dict[str, list[float]] = defaultdict(list)
    for item in sessions:
        condition = item.get("condition")
        completion = item.get("completion_rate")
        if condition and completion is not None:
            grouped[condition].append(float(completion))
    if len(grouped) < 2:
        return None
    averages = {condition: mean(values) for condition, values in grouped.items()}
    return max(averages.items(), key=lambda item: item[1])[0]


def _condition_metric_averages(
    sessions: list[dict[str, Any]],
    conditions: list[str],
    metric: str,
) -> dict[str, float]:
    grouped: dict[str, list[float]] = defaultdict(list)
    for item in sessions:
        condition = item.get("condition")
        value = _number_or_none(item.get(metric))
        if condition and value is not None:
            grouped[condition].append(value)
    selected_conditions = conditions or sorted(grouped)
    return {
        condition: round(mean(grouped[condition]), 2)
        for condition in selected_conditions
        if grouped.get(condition)
    }


def _condition_metric_counts(
    sessions: list[dict[str, Any]],
    condition: str,
    metrics: list[str],
) -> bool:
    for metric in metrics:
        if not any(
            item.get("condition") == condition
            and _number_or_none(item.get(metric)) is not None
            for item in sessions
        ):
            return False
    return True


def _condition_focus_interruption_signal(
    sessions: list[dict[str, Any]],
    conditions: list[str],
) -> str | None:
    completion = _condition_metric_averages(sessions, conditions, "completion_rate")
    focus = _condition_metric_averages(sessions, conditions, "focus_rating")
    interruption = _condition_metric_averages(sessions, conditions, "interruption_count")
    common_conditions = [
        condition
        for condition in completion
        if condition in focus
        and condition in interruption
        and _condition_metric_counts(
            sessions,
            condition,
            ["completion_rate", "focus_rating", "interruption_count"],
        )
    ]
    if len(common_conditions) < 2:
        return None

    best_completion = max(common_conditions, key=lambda condition: completion[condition])
    best_focus = max(common_conditions, key=lambda condition: focus[condition])
    lowest_interruption = min(common_conditions, key=lambda condition: interruption[condition])
    if best_completion == best_focus == lowest_interruption:
        return (
            f"当前记录中“{best_completion}”同时表现为自我评价更高、"
            "专注度更高、中断次数更低"
        )
    return None


def _completion_focus_direction_conflict(
    sessions: list[dict[str, Any]],
    conditions: list[str],
) -> str | None:
    completion = _condition_metric_averages(sessions, conditions, "completion_rate")
    focus = _condition_metric_averages(sessions, conditions, "focus_rating")
    common_conditions = [condition for condition in completion if condition in focus]
    if len(common_conditions) < 2:
        return None
    best_completion = max(common_conditions, key=lambda condition: completion[condition])
    best_focus = max(common_conditions, key=lambda condition: focus[condition])
    if best_completion != best_focus:
        return (
            f"自我评价较高的条件是“{best_completion}”，但专注度较高的条件是"
            f"“{best_focus}”，两类指标方向不完全一致"
        )
    return None


def _number_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
