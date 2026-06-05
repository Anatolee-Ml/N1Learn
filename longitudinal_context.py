from __future__ import annotations

from collections import Counter
from typing import Any

from storage import load_user_json, now_text


def build_user_memory_summary(user_id: str) -> dict[str, Any]:
    hypotheses = _load_list(user_id, "hypothesis_queue.json")
    sessions = _load_list(user_id, "sessions.json")
    artifacts = _load_list(user_id, "artifacts.json")
    evidence_states = _load_list(user_id, "evidence_states.json")
    strategy_timeline = _load_list(user_id, "strategy_timeline.json")
    user_profile = load_user_json(user_id, "user_profile.json", {}) or {}
    agenda = load_user_json(user_id, "agent_agenda.json", {}) or {}

    active = _active_hypothesis(hypotheses)
    status_counts = Counter(str(item.get("status", "unknown")) for item in hypotheses)
    hypothesis_id = active.get("hypothesis_id") if active else ""
    active_evidence = _find_evidence(evidence_states, hypothesis_id)

    return {
        "user_id": user_id,
        "total_sessions": len(sessions),
        "hypothesis_status_counts": {
            "active": status_counts.get("active", 0),
            "pending": status_counts.get("pending", 0),
            "completed": status_counts.get("completed", 0),
            "paused": status_counts.get("paused", 0),
            "inconclusive": status_counts.get("inconclusive", 0),
        },
        "active_hypothesis": _compact_hypothesis(active),
        "active_evidence_level": active_evidence.get("evidence_level", "") if active_evidence else "",
        "active_next_needed_data": active_evidence.get("next_needed_data", "") if active_evidence else "",
        "frequent_tasks": user_profile.get("frequent_tasks", []),
        "frequent_confounders": _top_counter_values(_confounder_counter(sessions)),
        "frequent_distraction_tags": _top_counter_values(
            _distraction_counter(sessions),
            min_count=1,
        ),
        "recent_average_focus": _recent_average_focus(sessions),
        "low_focus_contexts": user_profile.get("common_low_focus_context", []),
        "high_focus_contexts": user_profile.get("common_high_focus_context", []),
        "last_active_hypothesis_id": user_profile.get("last_active_hypothesis_id", hypothesis_id),
        "latest_artifact": _compact_artifact(artifacts[-1]) if artifacts else {},
        "latest_strategy_versions": [
            item.get("version", "") for item in strategy_timeline[-3:]
        ],
        "agenda_reason": agenda.get("reason", ""),
        "updated_at": user_profile.get("updated_at", ""),
    }


def build_active_experiment_summary(user_id: str) -> dict[str, Any]:
    hypotheses = _load_list(user_id, "hypothesis_queue.json")
    sessions = _load_list(user_id, "sessions.json")
    evidence_states = _load_list(user_id, "evidence_states.json")
    agenda = load_user_json(user_id, "agent_agenda.json", {}) or {}

    active = _active_hypothesis(hypotheses)
    if not active:
        return {
            "active_hypothesis": {},
            "total_sessions": 0,
            "condition_counts": {},
            "evidence_level": "",
            "next_needed_data": "",
            "data_gap": "当前还没有 active hypothesis。",
            "agenda": _compact_agenda(agenda),
        }

    hypothesis_id = active.get("hypothesis_id")
    related_sessions = [
        item for item in sessions if item.get("hypothesis_id") == hypothesis_id
    ]
    condition_counts = _condition_counts(active, related_sessions)
    evidence = _find_evidence(evidence_states, hypothesis_id)

    return {
        "active_hypothesis": _compact_hypothesis(active),
        "total_sessions": len(related_sessions),
        "condition_counts": condition_counts,
        "condition_focus_averages": evidence.get("condition_focus_averages", {}) if evidence else {},
        "condition_interruption_averages": evidence.get("condition_interruption_averages", {}) if evidence else {},
        "higher_focus_condition": _higher_focus_condition(
            evidence.get("condition_focus_averages", {}) if evidence else {}
        ),
        "evidence_level": evidence.get("evidence_level", "") if evidence else "",
        "supporting_signals": evidence.get("supporting_signals", [])[:3] if evidence else [],
        "weakening_factors": evidence.get("weakening_factors", [])[:3] if evidence else [],
        "next_needed_data": evidence.get("next_needed_data", "") if evidence else "",
        "data_gap": _condition_gap_text(condition_counts),
        "agenda": _compact_agenda(agenda),
    }


def build_recent_sessions_summary(
    user_id: str,
    hypothesis_id: str,
    limit: int = 5,
) -> dict[str, Any]:
    sessions = _load_list(user_id, "sessions.json")
    related_sessions = [
        item for item in sessions if item.get("hypothesis_id") == hypothesis_id
    ]
    compact_sessions = [
        _compact_session(item) for item in related_sessions[-max(1, limit) :]
    ]
    return {
        "hypothesis_id": hypothesis_id,
        "total_related_sessions": len(related_sessions),
        "recent_sessions": compact_sessions,
        "frequent_confounders": _top_counter_values(_confounder_counter(related_sessions)),
        "frequent_distraction_tags": _top_counter_values(
            _distraction_counter(related_sessions),
            min_count=1,
        ),
        "recent_average_focus": _recent_average_focus(related_sessions),
    }


def build_strategy_summary(user_id: str, limit: int = 3) -> dict[str, Any]:
    strategy_timeline = _load_list(user_id, "strategy_timeline.json")
    recent = strategy_timeline[-max(1, limit) :]
    return {
        "total_versions": len(strategy_timeline),
        "recent_strategies": [
            {
                "version": item.get("version", ""),
                "strategy": _truncate(item.get("strategy", ""), 220),
                "based_on": item.get("based_on", ""),
                "created_at": item.get("created_at", ""),
            }
            for item in recent
        ],
    }


def build_longitudinal_context_for_problem(
    user_id: str,
    user_text: str,
) -> dict[str, Any]:
    active_summary = build_active_experiment_summary(user_id)
    active_id = active_summary.get("active_hypothesis", {}).get("hypothesis_id", "")
    return {
        "instruction": "请优先参考长期上下文，不要把用户当作第一次使用系统。",
        "current_user_problem": _truncate(user_text, 220),
        "user_memory": build_user_memory_summary(user_id),
        "active_experiment": active_summary,
        "recent_sessions_for_active": (
            build_recent_sessions_summary(user_id, active_id, limit=5)
            if active_id
            else {}
        ),
        "recent_strategy": build_strategy_summary(user_id, limit=3),
    }


def build_longitudinal_context_for_reflection(
    user_id: str,
    hypothesis_id: str,
) -> dict[str, Any]:
    return {
        "instruction": "请优先参考长期上下文，不要把用户当作第一次使用系统。",
        "user_memory": build_user_memory_summary(user_id),
        "active_experiment": build_active_experiment_summary(user_id),
        "recent_sessions_for_hypothesis": build_recent_sessions_summary(
            user_id, hypothesis_id, limit=5
        ),
        "recent_strategy": build_strategy_summary(user_id, limit=3),
    }


def build_user_profile_from_history(
    user_id: str,
    existing_profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    sessions = _load_list(user_id, "sessions.json")
    hypotheses = _load_list(user_id, "hypothesis_queue.json")
    profile = dict(existing_profile or {})
    task_counts = Counter(
        str(item.get("task_type", "")).strip()
        for item in sessions
        if str(item.get("task_type", "")).strip()
    )
    confounder_counts = _confounder_counter(sessions)
    distraction_counts = _distraction_counter(sessions)
    active = _active_hypothesis(hypotheses)

    low_context_counter: Counter[str] = Counter()
    high_context_counter: Counter[str] = Counter()
    low_focus_counter: Counter[str] = Counter()
    high_focus_counter: Counter[str] = Counter()
    for session in sessions:
        context_items = _session_context_items(session)
        completion_rate = int(session.get("completion_rate", 0) or 0)
        focus_rating = int(session.get("focus_rating", 0) or 0)
        if completion_rate <= 60 or focus_rating <= 3:
            low_context_counter.update(context_items)
        if completion_rate >= 80 and focus_rating >= 5:
            high_context_counter.update(context_items)
        if focus_rating <= 3:
            low_focus_counter.update(context_items)
        if focus_rating >= 5:
            high_focus_counter.update(context_items)

    profile.update(
        {
            "user_id": user_id,
            "frequent_tasks": _top_counter_values(task_counts, limit=6, min_count=1),
            "common_low_efficiency_context": _top_counter_values(
                low_context_counter, limit=6, min_count=1
            ),
            "common_high_efficiency_context": _top_counter_values(
                high_context_counter, limit=6, min_count=1
            ),
            "frequent_confounders": _top_counter_values(
                confounder_counts, limit=8, min_count=1
            ),
            "frequent_distraction_tags": _top_counter_values(
                distraction_counts, limit=8, min_count=1
            ),
            "common_low_focus_context": _top_counter_values(
                low_focus_counter, limit=8, min_count=1
            ),
            "common_high_focus_context": _top_counter_values(
                high_focus_counter, limit=8, min_count=1
            ),
            "recent_average_focus": _recent_average_focus(sessions),
            "last_active_hypothesis_id": active.get("hypothesis_id") if active else "",
            "total_sessions": len(sessions),
            "updated_at": now_text(),
        }
    )
    return profile


def _load_list(user_id: str, filename: str) -> list[dict[str, Any]]:
    value = load_user_json(user_id, filename, [])
    return value if isinstance(value, list) else []


def _active_hypothesis(hypotheses: list[dict[str, Any]]) -> dict[str, Any] | None:
    active = [item for item in hypotheses if item.get("status") == "active"]
    if not active:
        return None
    return sorted(active, key=lambda item: item.get("priority", 999))[0]


def _find_evidence(
    evidence_states: list[dict[str, Any]],
    hypothesis_id: str | None,
) -> dict[str, Any]:
    if not hypothesis_id:
        return {}
    for item in evidence_states:
        if item.get("hypothesis_id") == hypothesis_id:
            return item
    return {}


def _compact_hypothesis(hypothesis: dict[str, Any] | None) -> dict[str, Any]:
    if not hypothesis:
        return {}
    return {
        "hypothesis_id": hypothesis.get("hypothesis_id", ""),
        "text": _truncate(hypothesis.get("text", ""), 180),
        "status": hypothesis.get("status", ""),
        "conditions": hypothesis.get("conditions", [])[:3],
        "target_metrics": hypothesis.get("target_metrics", [])[:4],
        "confounders_to_track": hypothesis.get("confounders_to_track", [])[:5],
    }


def _compact_agenda(agenda: dict[str, Any]) -> dict[str, Any]:
    return {
        "current_hypothesis_id": agenda.get("current_hypothesis_id", ""),
        "next_condition": agenda.get("next_condition", ""),
        "next_task_suggestion": _truncate(agenda.get("next_task_suggestion", ""), 180),
        "reason": _truncate(agenda.get("reason", ""), 220),
        "updated_at": agenda.get("updated_at", ""),
    }


def _compact_session(session: dict[str, Any]) -> dict[str, Any]:
    return {
        "session_id": session.get("session_id", ""),
        "date": str(session.get("end_time") or session.get("start_time") or "")[:10],
        "condition": session.get("condition", ""),
        "task_type": session.get("task_type", ""),
        "duration": session.get("duration", ""),
        "completion_rate": session.get("completion_rate", ""),
        "focus_rating": session.get("focus_rating", ""),
        "interruption_count": session.get("interruption_count", ""),
        "distraction_tags": session.get("distraction_tags", [])[:5],
        "difficulty": session.get("difficulty", ""),
        "outcome_metric_value": session.get("outcome_metric_value", ""),
        "confounder_tags": session.get("confounder_tags", [])[:5],
        "artifact_id": session.get("artifact_id", ""),
    }


def _compact_artifact(artifact: dict[str, Any]) -> dict[str, Any]:
    vlm_output = artifact.get("vlm_output", {}) or {}
    metrics = artifact.get("user_confirmed_metrics", {}) or {}
    return {
        "artifact_id": artifact.get("artifact_id", ""),
        "session_id": artifact.get("session_id", ""),
        "analysis_source": artifact.get("analysis_source", ""),
        "user_confirmed_metrics": {
            "completed_items": metrics.get("completed_items", ""),
            "is_main_artifact": metrics.get("is_main_artifact", ""),
        },
        "vlm_output_summary": {
            "artifact_type": _truncate(vlm_output.get("artifact_type", ""), 80),
            "estimated_completed_items": _truncate(
                vlm_output.get("estimated_completed_items", ""), 120
            ),
            "uncertainty": _truncate(vlm_output.get("uncertainty", ""), 160),
        },
    }


def _condition_counts(
    hypothesis: dict[str, Any],
    sessions: list[dict[str, Any]],
) -> dict[str, int]:
    return {
        condition: sum(
            1 for session in sessions if session.get("condition") == condition
        )
        for condition in hypothesis.get("conditions", [])
    }


def _condition_gap_text(condition_counts: dict[str, int]) -> str:
    if not condition_counts:
        return "当前还没有 session 记录。"
    missing_condition, missing_count = min(
        condition_counts.items(), key=lambda item: item[1]
    )
    max_count = max(condition_counts.values())
    if missing_count == 0:
        return f"还缺少“{missing_condition}”条件的记录。"
    if max_count - missing_count > 0:
        return f"“{missing_condition}”条件样本较少，下一轮可优先补足。"
    return "当前条件样本较均衡，可继续按 scheduler 补充记录。"


def _confounder_counter(sessions: list[dict[str, Any]]) -> Counter[str]:
    counter: Counter[str] = Counter()
    for session in sessions:
        counter.update(str(tag).strip() for tag in session.get("confounder_tags", []) if str(tag).strip())
    return counter


def _distraction_counter(sessions: list[dict[str, Any]]) -> Counter[str]:
    counter: Counter[str] = Counter()
    for session in sessions:
        counter.update(
            str(tag).strip()
            for tag in session.get("distraction_tags", [])
            if str(tag).strip()
        )
    return counter


def _recent_average_focus(
    sessions: list[dict[str, Any]],
    limit: int = 5,
) -> float | None:
    values = [
        _number_or_none(item.get("focus_rating"))
        for item in sessions[-max(1, limit) :]
    ]
    numeric_values = [value for value in values if value is not None]
    if not numeric_values:
        return None
    return round(sum(numeric_values) / len(numeric_values), 2)


def _higher_focus_condition(condition_focus_averages: dict[str, Any]) -> str:
    numeric = {
        condition: value
        for condition, value in (
            (condition, _number_or_none(raw_value))
            for condition, raw_value in condition_focus_averages.items()
        )
        if value is not None
    }
    if not numeric:
        return ""
    return max(numeric.items(), key=lambda item: item[1])[0]


def _session_context_items(session: dict[str, Any]) -> list[str]:
    items = []
    for key in ("condition", "difficulty", "task_type"):
        value = str(session.get(key, "")).strip()
        if value:
            items.append(value)
    items.extend(
        str(tag).strip()
        for tag in session.get("confounder_tags", [])
        if str(tag).strip()
    )
    items.extend(
        str(tag).strip()
        for tag in session.get("distraction_tags", [])
        if str(tag).strip()
    )
    return items


def _top_counter_values(
    counter: Counter[str],
    limit: int = 6,
    min_count: int = 2,
) -> list[str]:
    return [
        item
        for item, count in counter.most_common(limit)
        if item and count >= min_count
    ]


def _truncate(value: Any, limit: int) -> str:
    text = str(value or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _number_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
