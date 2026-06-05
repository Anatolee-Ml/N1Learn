from __future__ import annotations

from collections import Counter
from statistics import mean
from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

from display_labels import display_text


MIN_TARGET_SESSIONS_PER_CONDITION = 2


def build_current_experiment_metrics(
    hypothesis: dict[str, Any] | None,
    sessions: list[dict[str, Any]],
    evidence_state: dict[str, Any] | None,
) -> dict[str, Any]:
    if not hypothesis:
        return {
            "hypothesis_id": "",
            "hypothesis_text": "",
            "total_sessions": 0,
            "condition_counts": {},
            "recent_average_completion": None,
            "recent_average_focus": None,
            "next_needed_data": "先确认一个 active hypothesis。",
            "evidence_level": "",
        }

    hypothesis_id = hypothesis.get("hypothesis_id", "")
    related_sessions = _related_sessions(sessions, hypothesis_id)
    recent_sessions = related_sessions[-5:]
    condition_counts = (
        (evidence_state or {}).get("condition_counts")
        or _condition_counts(hypothesis, related_sessions)
    )
    return {
        "hypothesis_id": hypothesis_id,
        "hypothesis_text": hypothesis.get("text", ""),
        "total_sessions": len(related_sessions),
        "condition_counts": condition_counts,
        "recent_average_completion": _average(recent_sessions, "completion_rate"),
        "recent_average_focus": _average(recent_sessions, "focus_rating"),
        "next_needed_data": (evidence_state or {}).get(
            "next_needed_data", "继续补充可比较记录"
        ),
        "evidence_level": (evidence_state or {}).get("evidence_level", ""),
    }


def build_condition_comparison_data(
    hypothesis: dict[str, Any] | None,
    sessions: list[dict[str, Any]],
) -> pd.DataFrame:
    if not hypothesis:
        return pd.DataFrame(
            columns=[
                "condition",
                "session_count",
                "avg_completion_rate",
                "avg_focus_rating",
            ]
        )
    rows = []
    hypothesis_id = hypothesis.get("hypothesis_id", "")
    related_sessions = _related_sessions(sessions, hypothesis_id)
    for condition in hypothesis.get("conditions", []):
        condition_sessions = [
            item for item in related_sessions if item.get("condition") == condition
        ]
        rows.append(
            {
                "condition": display_text(condition),
                "session_count": len(condition_sessions),
                "avg_completion_rate": _average(
                    condition_sessions, "completion_rate"
                ),
                "avg_focus_rating": _average(condition_sessions, "focus_rating"),
            }
        )
    return pd.DataFrame(rows)


def build_recent_trend_data(
    sessions: list[dict[str, Any]],
    hypothesis_id: str,
    limit: int = 8,
) -> pd.DataFrame:
    related_sessions = _related_sessions(sessions, hypothesis_id)[-max(1, limit) :]
    rows = []
    for index, session in enumerate(related_sessions, start=1):
        rows.append(
            {
                "index": index,
                "session_id": session.get("session_id", ""),
                "condition": display_text(session.get("condition", "")),
                "completion_rate": _number_or_none(
                    session.get("completion_rate")
                ),
                "focus_rating": _number_or_none(session.get("focus_rating")),
                "start_time": session.get("start_time", ""),
            }
        )
    return pd.DataFrame(rows)


def build_confounder_frequency_data(
    sessions: list[dict[str, Any]],
    hypothesis_id: str,
) -> pd.DataFrame:
    related_sessions = _related_sessions(sessions, hypothesis_id)
    counter: Counter[tuple[str, str]] = Counter()
    for session in related_sessions:
        for tag in session.get("confounder_tags", []):
            if str(tag).strip():
                counter[(str(tag).strip(), "混杂变量")] += 1
        for tag in session.get("distraction_tags", []):
            if str(tag).strip():
                counter[(str(tag).strip(), "分心来源")] += 1
    rows = [
        {"tag": tag, "type": tag_type, "count": count}
        for (tag, tag_type), count in counter.most_common(5)
    ]
    return pd.DataFrame(rows)


def render_longitudinal_evidence_panel(
    hypothesis: dict[str, Any] | None,
    sessions: list[dict[str, Any]],
    evidence_state: dict[str, Any] | None,
) -> None:
    st.subheader("长期证据摘要")
    metrics = build_current_experiment_metrics(hypothesis, sessions, evidence_state)

    with st.container(border=True):
        if not hypothesis:
            st.info("当前还没有 active hypothesis。输入学习困惑并采用一个候选实验后，这里会显示长期证据。")
            return
        if metrics["total_sessions"] == 0:
            st.info("当前实验还没有 session 记录。完成至少 2 次 session 后，这里会显示最近趋势。")
            st.caption(f"当前 hypothesis：{metrics['hypothesis_id']}｜{display_text(metrics['hypothesis_text'])}")
            return

        st.markdown(f"**当前 hypothesis：** {metrics['hypothesis_id']}｜{display_text(metrics['hypothesis_text'])}")
        cols = st.columns(4)
        cols[0].metric("记录数", metrics["total_sessions"])
        cols[1].metric(
            "最近自我评价",
            _format_percent(metrics["recent_average_completion"]),
        )
        cols[2].metric(
            "最近专注度",
            _format_focus(metrics["recent_average_focus"]),
        )
        cols[3].metric("证据等级", metrics["evidence_level"] or "收集中")

        st.caption(f"下一步缺口：{display_text(metrics['next_needed_data'])}")

        _render_recent_trend_chart(
            build_recent_trend_data(
                sessions,
                hypothesis.get("hypothesis_id", ""),
                limit=8,
            )
        )

        with st.expander("混杂变量与分心来源", expanded=False):
            _render_confounder_frequency_chart(
                build_confounder_frequency_data(
                    sessions,
                    hypothesis.get("hypothesis_id", ""),
                )
            )

        with st.expander("历史 session 表格", expanded=False):
            _render_history_table(
                _related_sessions(sessions, hypothesis.get("hypothesis_id", ""))
            )


def _render_sample_count_chart(condition_counts: dict[str, int]) -> None:
    if not condition_counts:
        st.info("暂无条件样本数。")
        return
    frame = pd.DataFrame(
        [
            {
                "condition": display_text(condition),
                "count": count,
            }
            for condition, count in condition_counts.items()
        ]
    )
    bars = (
        alt.Chart(frame)
        .mark_bar(color="#64748b")
        .encode(
            x=alt.X("condition:N", title="条件", sort=None),
            y=alt.Y("count:Q", title="session 数", scale=alt.Scale(domainMin=0)),
            tooltip=["condition", "count"],
        )
        .properties(height=220, title="条件样本数")
    )
    target = (
        alt.Chart(pd.DataFrame({"target": [MIN_TARGET_SESSIONS_PER_CONDITION]}))
        .mark_rule(color="#94a3b8", strokeDash=[4, 4])
        .encode(y="target:Q")
    )
    st.altair_chart(bars + target, use_container_width=True)
    st.caption("虚线表示每个条件最低 2 次记录；样本量较小，仅表示当前个人记录趋势。")


def _render_condition_comparison_chart(frame: pd.DataFrame) -> None:
    if frame.empty or frame["session_count"].sum() == 0:
        st.info("还没有可对比的条件记录。")
        return

    left, right = st.columns(2)
    with left:
        completion_frame = frame.dropna(subset=["avg_completion_rate"])
        if completion_frame.empty:
            st.info("暂无自我评价记录。")
        else:
            chart = (
                alt.Chart(completion_frame)
                .mark_bar(color="#64748b")
                .encode(
                    x=alt.X("condition:N", title="条件", sort=None),
                    y=alt.Y("avg_completion_rate:Q", title="平均自我评价（%）"),
                    tooltip=["condition", "session_count", "avg_completion_rate"],
                )
                .properties(height=220, title="平均自我评价")
            )
            st.altair_chart(chart, use_container_width=True)
    with right:
        focus_frame = frame.dropna(subset=["avg_focus_rating"])
        if focus_frame.empty:
            st.info("暂无专注度记录。")
        else:
            chart = (
                alt.Chart(focus_frame)
                .mark_bar(color="#475569")
                .encode(
                    x=alt.X("condition:N", title="条件", sort=None),
                    y=alt.Y("avg_focus_rating:Q", title="平均专注度（1-7）"),
                    tooltip=["condition", "session_count", "avg_focus_rating"],
                )
                .properties(height=220, title="平均专注度")
            )
            st.altair_chart(chart, use_container_width=True)
    st.caption("条件对比只反映当前个人记录，不用于直接下确定结论。")


def _render_recent_trend_chart(frame: pd.DataFrame) -> None:
    if len(frame) < 2:
        st.info("最近趋势至少需要 2 条 session 记录。")
        return
    left, right = st.columns(2)
    with left:
        completion_frame = frame.dropna(subset=["completion_rate"])
        if completion_frame.empty:
            st.info("暂无自我评价趋势。")
        else:
            chart = (
                alt.Chart(completion_frame)
                .mark_line(point=True, color="#64748b")
                .encode(
                    x=alt.X("index:O", title="最近 session"),
                    y=alt.Y("completion_rate:Q", title="自我评价（%）"),
                    tooltip=["session_id", "condition", "completion_rate"],
                )
                .properties(height=220, title="自我评价趋势")
            )
            st.altair_chart(chart, use_container_width=True)
    with right:
        focus_frame = frame.dropna(subset=["focus_rating"])
        if focus_frame.empty:
            st.info("暂无专注度趋势。")
        else:
            chart = (
                alt.Chart(focus_frame)
                .mark_line(point=True, color="#475569")
                .encode(
                    x=alt.X("index:O", title="最近 session"),
                    y=alt.Y("focus_rating:Q", title="专注度（1-7）"),
                    tooltip=["session_id", "condition", "focus_rating"],
                )
                .properties(height=220, title="专注度趋势")
            )
            st.altair_chart(chart, use_container_width=True)
    st.caption("趋势图最多显示最近 8 次 session；样本量较小，仅表示当前个人记录趋势。")


def _render_confounder_frequency_chart(frame: pd.DataFrame) -> None:
    if frame.empty:
        st.info("暂无高频混杂变量。")
        return
    chart = (
        alt.Chart(frame)
        .mark_bar(color="#64748b")
        .encode(
            x=alt.X("count:Q", title="出现次数"),
            y=alt.Y("tag:N", title="标签", sort="-x"),
            tooltip=["tag", "type", "count"],
        )
        .properties(height=220, title="Top 5 标签")
    )
    st.altair_chart(chart, use_container_width=True)
    st.caption("这些标签用于提醒控制背景因素，不表示单一原因。")


def _render_history_table(sessions: list[dict[str, Any]]) -> None:
    if not sessions:
        st.info("暂无历史 session。")
        return
    frame = pd.DataFrame(
        [
            {
                "session_id": session.get("session_id", ""),
                "condition": display_text(session.get("condition", "")),
                "self_evaluation": session.get("completion_rate", ""),
                "focus_rating": session.get("focus_rating", ""),
                "difficulty": session.get("difficulty", ""),
                "outcome_metric_value": session.get("outcome_metric_value", ""),
                "confounder_tags": " / ".join(session.get("confounder_tags", [])),
                "created_at / start_time": session.get("created_at")
                or session.get("start_time", ""),
            }
            for session in sessions
        ]
    )
    st.dataframe(frame, use_container_width=True, hide_index=True)


def _related_sessions(
    sessions: list[dict[str, Any]],
    hypothesis_id: str,
) -> list[dict[str, Any]]:
    return [
        item for item in sessions if item.get("hypothesis_id") == hypothesis_id
    ]


def _condition_counts(
    hypothesis: dict[str, Any],
    sessions: list[dict[str, Any]],
) -> dict[str, int]:
    return {
        condition: sum(1 for session in sessions if session.get("condition") == condition)
        for condition in hypothesis.get("conditions", [])
    }


def _average(sessions: list[dict[str, Any]], key: str) -> float | None:
    values = [
        value
        for value in (_number_or_none(session.get(key)) for session in sessions)
        if value is not None
    ]
    if not values:
        return None
    return round(mean(values), 2)


def _number_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _format_percent(value: float | None) -> str:
    if value is None:
        return "暂无"
    return f"{value:.1f}%"


def _format_focus(value: float | None) -> str:
    if value is None:
        return "暂无"
    return f"{value:.1f}/7"
