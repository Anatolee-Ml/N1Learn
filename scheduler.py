from __future__ import annotations

from typing import Any

from display_labels import display_text
from storage import now_text


def get_active_hypothesis(hypotheses: list[dict[str, Any]]) -> dict[str, Any] | None:
    active = [item for item in hypotheses if item.get("status") == "active"]
    if active:
        return sorted(active, key=lambda item: item.get("priority", 999))[0]
    pending = [item for item in hypotheses if item.get("status") == "pending"]
    if pending:
        pending = sorted(pending, key=lambda item: item.get("priority", 999))
        pending[0]["status"] = "active"
        pending[0]["evidence_state"] = "collecting"
        return pending[0]
    return None


def build_next_agenda(
    hypotheses: list[dict[str, Any]],
    sessions: list[dict[str, Any]],
) -> dict[str, Any]:
    hypothesis = get_active_hypothesis(hypotheses)
    if not hypothesis:
        return {
            "user_id": "u001",
            "current_hypothesis_id": None,
            "next_condition": "待定",
            "next_task_suggestion": "先在对话中描述一个具体学习困惑",
            "reason": "还没有可调度的学习假设",
            "due": "next_session",
            "updated_at": now_text(),
        }

    conditions = hypothesis.get("conditions", ["条件A", "条件B"])
    counts = {
        condition: sum(
            1
            for item in sessions
            if item.get("hypothesis_id") == hypothesis.get("hypothesis_id")
            and item.get("condition") == condition
        )
        for condition in conditions
    }
    next_condition = min(counts.items(), key=lambda item: item[1])[0]
    total = sum(counts.values())

    if total == 0:
        reason = "这是该假设的第一条记录，先从一个容易执行的条件开始"
    else:
        reason = f"当前条件记录数为 {counts}，下一轮优先补足样本较少的条件"

    return {
        "user_id": "u001",
        "current_hypothesis_id": hypothesis.get("hypothesis_id"),
        "next_condition": next_condition,
        "next_task_suggestion": "选择与上次尽量相似、难度中等、成果可拍照的学习任务",
        "reason": reason,
        "due": "next_session",
        "updated_at": now_text(),
    }


def build_reflection(
    hypothesis: dict[str, Any],
    session: dict[str, Any],
    evidence: dict[str, Any],
    agenda: dict[str, Any],
) -> str:
    return (
        f"本次记录属于“{session.get('condition')}”条件，自我评价 "
        f"{session.get('completion_rate')}%，专注度 {session.get('focus_rating')}/7，"
        f"成果数量 {session.get('outcome_metric_value')}。\n\n"
        f"当前假设：{display_text(hypothesis.get('text'))}。\n"
        f"规则系统给出的证据等级：{evidence.get('evidence_level')}。\n"
        f"支持信号：{display_text('；'.join(evidence.get('supporting_signals', [])))}。\n"
        f"削弱因素：{display_text('；'.join(evidence.get('weakening_factors', [])))}。\n\n"
        f"下一轮建议：{agenda.get('next_condition')}，{agenda.get('next_task_suggestion')}。"
    )


def next_strategy_item(
    strategy_timeline: list[dict[str, Any]],
    hypothesis: dict[str, Any],
    evidence: dict[str, Any],
) -> dict[str, Any]:
    version_number = len(strategy_timeline) + 1
    level = evidence.get("evidence_level", "弱")
    next_data = display_text(evidence.get("next_needed_data", "继续补充对照记录"))
    supporting = display_text("；".join(evidence.get("supporting_signals", [])[:2])) or "暂无稳定支持信号"
    weakening = display_text("；".join(evidence.get("weakening_factors", [])[:2])) or "暂无明显削弱因素"
    return {
        "version": f"v{version_number}",
        "strategy": (
            f"围绕“{display_text(hypothesis.get('text'))}”暂按低成本对照记录推进。"
            f"当前证据等级：{level}。"
            f"可参考信号：{supporting}。"
            f"需要保留的不确定性：{weakening}。"
            f"下一轮重点：{next_data}。"
        ),
        "based_on": f"{hypothesis.get('hypothesis_id')} evidence update",
        "created_at": now_text(),
    }
