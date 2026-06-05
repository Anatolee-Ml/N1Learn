from __future__ import annotations

from typing import Any, Callable

import streamlit as st

from display_labels import display_list, display_text
from agent_state import (
    can_confirm_artifact,
    can_end_session,
    can_start_session,
    current_phase,
    is_processing_phase,
    phase_label,
)
from longitudinal_context import build_active_experiment_summary, build_user_memory_summary


def render_bullet_list(items: list[str], empty_text: str) -> None:
    if not items:
        st.caption(empty_text)
        return
    for item in items:
        st.write(f"- {display_text(item)}")


def version_sort_key(item: dict[str, Any]) -> int:
    raw = str(item.get("version", "")).lower().removeprefix("v")
    return int(raw) if raw.isdigit() else 999


def find_active_hypothesis_without_mutation(
    hypotheses: list[dict[str, Any]],
) -> dict[str, Any] | None:
    active = [item for item in hypotheses if item.get("status") == "active"]
    if not active:
        return None
    return sorted(active, key=lambda item: item.get("priority", 999))[0]


def find_hypothesis(
    hypotheses: list[dict[str, Any]],
    hypothesis_id: str | None,
) -> dict[str, Any] | None:
    for hypothesis in hypotheses:
        if hypothesis.get("hypothesis_id") == hypothesis_id:
            return hypothesis
    return find_active_hypothesis_without_mutation(hypotheses)


def find_evidence_state(
    evidence_states: list[dict[str, Any]],
    hypothesis_id: str | None,
) -> dict[str, Any] | None:
    for evidence in evidence_states:
        if evidence.get("hypothesis_id") == hypothesis_id:
            return evidence
    return None


def condition_counts_from_sessions(
    hypothesis: dict[str, Any],
    sessions: list[dict[str, Any]],
) -> dict[str, int]:
    hypothesis_id = hypothesis.get("hypothesis_id")
    return {
        condition: sum(
            1
            for session in sessions
            if session.get("hypothesis_id") == hypothesis_id
            and session.get("condition") == condition
        )
        for condition in hypothesis.get("conditions", [])
    }


def phase_progress_index(data: dict[str, Any]) -> int:
    phase = current_phase(st.session_state.agent_state)
    has_active = find_active_hypothesis_without_mutation(data["hypotheses"]) is not None
    if phase == "idle" or not has_active:
        return 0
    phase_to_step = {
        "problem_clarification": 1,
        "hypothesis_generation": 1,
        "experiment_planning": 1,
        "agenda_assignment": 2,
        "session_running": 2,
        "session_finished": 3,
        "artifact_analysis": 3,
        "evidence_update": 4,
        "reflection_generation": 4,
        "strategy_update": 5,
        "next_agenda_assignment": 5,
    }
    return phase_to_step.get(phase, 0)


def render_progress_steps(data: dict[str, Any]) -> None:
    steps = [
        "输入困惑",
        "生成假设",
        "开始学习",
        "成果确认",
        "证据复盘",
        "策略更新",
    ]
    active_index = phase_progress_index(data)
    st.caption("流程进度")
    columns = st.columns(len(steps))
    for index, label in enumerate(steps):
        if index < active_index:
            state = "已完成"
            border = "#38b26d"
            background = "#10251b"
            state_color = "#8ee3b2"
            label_color = "#f3fff8"
        elif index == active_index:
            state = "当前"
            border = "#60a5fa"
            background = "#10243f"
            state_color = "#93c5fd"
            label_color = "#ffffff"
        else:
            state = "待进行"
            border = "#334155"
            background = "#111827"
            state_color = "#94a3b8"
            label_color = "#e5e7eb"
        columns[index].markdown(
            (
                f"<div style='border:1px solid {border};background:{background};"
                "border-radius:8px;padding:8px 10px;min-height:58px'>"
                f"<div style='font-size:12px;color:{state_color}'>{state}</div>"
                f"<div style='font-weight:700;color:{label_color}'>{label}</div>"
                "</div>"
            ),
            unsafe_allow_html=True,
        )


def render_session_card(
    data: dict[str, Any],
    render_start_session_form: Callable[[dict[str, Any], dict[str, Any], list[dict[str, Any]]], None],
    render_end_session_form: Callable[[], None],
    render_artifact_confirmation_form: Callable[[dict[str, Any], dict[str, Any]], None],
    experiment_progress: dict[str, Any] | None = None,
    render_lifecycle_controls: Callable[[dict[str, Any], dict[str, Any]], None] | None = None,
) -> None:
    st.subheader("当前行动卡")
    agenda = data["agenda"]
    hypotheses = data["hypotheses"]
    sessions = data["sessions"]
    hypothesis = find_active_hypothesis_without_mutation(hypotheses)

    with st.container(border=True):
        if not hypothesis:
            if st.session_state.pending_candidate_experiments:
                st.info("请选择一个候选实验作为本轮实验。")
                return
            if any(item.get("status") in {"completed", "paused", "inconclusive"} for item in hypotheses):
                st.info("本实验已完成或暂停，可在左侧选择下一个 pending 实验。")
                return
            st.info("输入学习困惑，生成候选实验卡。")
            return

        st.markdown(f"**当前正在验证：** {display_text(hypothesis['text'])}")
        st.write(f"**今日条件：** {display_text(agenda.get('next_condition', '待定'))}")
        st.write(f"**建议任务：** {display_text(agenda.get('next_task_suggestion', '选择边界清楚的学习任务'))}")

        phase = current_phase(st.session_state.agent_state)
        if can_start_session(phase):
            st.success("你现在只需要按今日条件开始一轮学习。")
        elif can_end_session(phase):
            st.warning("Session 正在进行中，你现在只需要结束学习并记录结果。")
        elif can_confirm_artifact(phase):
            st.info("Session 已结束，你现在只需要确认成果，可上传或跳过图片。")
        elif is_processing_phase(phase):
            st.info("系统正在生成证据、复盘和下一轮 agenda。")
        else:
            st.caption(f"当前阶段：{phase_label(phase)}")

        if experiment_progress:
            st.caption("实验进度：" + display_text(experiment_progress.get("reason", "继续收集可比较记录")))
            st.caption("下一步建议：" + display_text(_progress_action_text(experiment_progress)))

        if can_start_session(phase):
            render_start_session_form(hypothesis, agenda, sessions)
        elif can_end_session(phase):
            render_end_session_form()
        elif can_confirm_artifact(phase):
            render_artifact_confirmation_form(data, hypothesis)
        elif phase == "idle":
            st.info("当前处于 idle：请先输入学习困惑，确认本轮 agenda 后再开始。")

        if render_lifecycle_controls and experiment_progress:
            render_lifecycle_controls(hypothesis, experiment_progress)


def render_longitudinal_memory_card(user_id: str) -> None:
    st.subheader("长期记忆摘要")
    memory = build_user_memory_summary(user_id)
    active = build_active_experiment_summary(user_id)
    active_hypothesis = active.get("active_hypothesis", {})
    total_sessions = int(memory.get("total_sessions", 0) or 0)

    with st.container(border=True):
        if total_sessions == 0:
            st.info("当前还没有长期记录。完成第一次 session 后，系统会开始形成你的个人学习证据链。")
            return

        if active_hypothesis:
            st.markdown(
                f"**当前正在验证：** {active_hypothesis.get('hypothesis_id', '')}｜"
                f"{display_text(active_hypothesis.get('text', ''))}"
            )
        else:
            st.markdown("**当前正在验证：** 暂无 active hypothesis")

        st.write(f"**已经记录：** {active.get('total_sessions', 0)} 次相关 session")
        counts = active.get("condition_counts", {})
        if counts:
            st.write("**条件样本数：** " + "；".join(f"{display_text(key)} {value} 次" for key, value in counts.items()))
        focus_average = memory.get("recent_average_focus")
        st.write(
            "**最近平均专注度：** "
            + (f"{focus_average}/7" if focus_average is not None else "暂无")
        )
        higher_focus_condition = active.get("higher_focus_condition", "")
        if higher_focus_condition:
            st.write(f"**当前专注度较高的条件：** {display_text(higher_focus_condition)}")
        interruption_averages = active.get("condition_interruption_averages", {})
        if interruption_averages:
            st.caption(
                "各条件平均中断次数："
                + "；".join(f"{display_text(key)} {value} 次" for key, value in interruption_averages.items())
            )
        st.write(f"**还缺什么数据：** {display_text(active.get('data_gap') or active.get('next_needed_data') or '继续收集可比较记录')}")

        recent_versions = memory.get("latest_strategy_versions", [])
        st.write(
            "**最近策略版本：** "
            + (" / ".join(recent_versions) if recent_versions else "完成 session 后生成")
        )

        confounders = memory.get("frequent_confounders", [])
        st.write(
            "**高频混杂变量：** "
            + (" / ".join(confounders) if confounders else "暂无反复出现的混杂变量")
        )
        distractions = memory.get("frequent_distraction_tags", [])
        st.write(
            "**高频分心来源：** "
            + (" / ".join(distractions) if distractions else "暂无高频分心来源")
        )

        if distractions:
            st.caption("下一轮建议记录并尽量控制反复出现的分心因素，避免把分心来源误认为实验条件效果。")

        agenda = active.get("agenda", {})
        if agenda.get("next_condition"):
            st.caption(
                f"下次安排“{display_text(agenda.get('next_condition'))}”，因为 {display_text(agenda.get('reason', '需要继续补充证据'))}。"
            )


def _progress_action_text(progress: dict[str, Any]) -> str:
    action = progress.get("suggested_action")
    reason = progress.get("reason", "继续收集可比较记录")
    if action == "complete_experiment":
        return "可以完成当前实验，保留当前策略版本。"
    if action == "mark_inconclusive":
        return "记录已较多但证据仍不稳定，可以标记为证据不足并暂停。"
    return reason


def render_evidence_card(data: dict[str, Any], hypothesis_id: str | None = None) -> None:
    st.subheader("当前证据状态卡")
    agenda = data["agenda"]
    hypothesis = find_hypothesis(
        data["hypotheses"],
        hypothesis_id or agenda.get("current_hypothesis_id"),
    )

    with st.container(border=True):
        if not hypothesis:
            st.info("请先输入一个学习困惑，系统会生成本轮学习实验。")
            return

        evidence = find_evidence_state(
            data["evidence_states"],
            hypothesis.get("hypothesis_id"),
        )
        counts = (
            evidence.get("condition_counts", {})
            if evidence
            else condition_counts_from_sessions(hypothesis, data["sessions"])
        )

        st.markdown(f"**Active Hypothesis：{hypothesis['hypothesis_id']}**")
        st.write(display_text(hypothesis["text"]))

        cols = st.columns(max(1, len(counts)))
        for index, (condition, count) in enumerate(counts.items()):
            cols[index].metric(display_text(condition), count)

        if not evidence:
            st.info("正在等待第一条学习记录。")
            return

        st.write(f"**Evidence Level：** {evidence.get('evidence_level', '未知')}")
        st.write("**Supporting Signals**")
        render_bullet_list(evidence.get("supporting_signals", []), "暂无稳定支持信号")
        st.write("**Weakening Factors**")
        render_bullet_list(evidence.get("weakening_factors", []), "暂无明显削弱因素")
        st.write(f"**Next Needed Data：** {display_text(evidence.get('next_needed_data', '继续补充记录'))}")


def render_agenda_reason_card(data: dict[str, Any]) -> None:
    st.subheader("为什么安排下一轮任务")
    agenda = data["agenda"]

    with st.container(border=True):
        current_id = agenda.get("current_hypothesis_id", "")
        next_condition = agenda.get("next_condition", "")
        task_suggestion = display_text(agenda.get("next_task_suggestion", "选择一个边界清楚的学习任务"))
        reason = display_text(agenda.get("reason", "需要继续收集可比较证据"))

        if not current_id or not next_condition:
            st.info("请先输入一个学习困惑，系统会生成本轮学习实验。")
            st.caption(f"next_task_suggestion：{task_suggestion}")
            st.caption(f"reason：{reason}")
            return

        st.write(
            f"系统下一轮安排 **{display_text(next_condition)}** 条件，是因为 {reason}。"
            "这表示调度来自当前假设的证据缺口，而不是随机选择。"
        )
        st.caption(f"current_hypothesis_id：{current_id}")
        st.caption(f"next_task_suggestion：{task_suggestion}")


def render_hypothesis_queue(data: dict[str, Any]) -> None:
    st.subheader("候选假设队列")
    hypotheses = sorted(data["hypotheses"], key=lambda item: item.get("priority", 999))
    if not hypotheses:
        if st.session_state.pending_candidate_experiments:
            st.info("候选实验已生成，等待你点击“采用这个实验”。")
            return
        st.info("请先输入一个学习困惑，系统会生成本轮学习实验。")
        return

    active_items = [item for item in hypotheses if item.get("status") == "active"]
    pending_items = [item for item in hypotheses if item.get("status") == "pending"]
    other_items = [item for item in hypotheses if item.get("status") not in {"active", "pending"}]

    def render_hypothesis_item(hypothesis: dict[str, Any], active: bool = False) -> None:
        with st.container(border=True):
            label = "ACTIVE" if active else hypothesis.get("status", "unknown").upper()
            if active:
                st.markdown(f"**当前验证：{hypothesis['hypothesis_id']}｜{label}**")
                st.success(display_text(hypothesis["text"]))
            else:
                st.markdown(f"**{hypothesis['hypothesis_id']}｜{label}**")
                st.write(display_text(hypothesis["text"]))
            st.caption("conditions： " + " / ".join(display_list(hypothesis.get("conditions", []))))
            st.caption("target_metrics： " + " / ".join(display_list(hypothesis.get("target_metrics", []))))
            st.caption(f"status：{hypothesis.get('status', 'unknown')}")
            if hypothesis.get("confounders_to_track"):
                st.caption("confounders_to_track： " + " / ".join(display_list(hypothesis.get("confounders_to_track", []))))
            if hypothesis.get("gate_reason"):
                st.caption("gate_reason：" + display_text(hypothesis.get("gate_reason", "")))

    st.markdown("**Active Hypothesis**")
    if active_items:
        for item in active_items:
            render_hypothesis_item(item, active=True)
    else:
        st.info("暂无 active hypothesis")

    if pending_items:
        with st.expander(f"Pending Hypotheses（{len(pending_items)}）", expanded=False):
            for item in pending_items:
                render_hypothesis_item(item)
    else:
        st.caption("暂无 pending hypothesis")

    if other_items:
        st.markdown("**Other Hypotheses**")
        for item in other_items:
            render_hypothesis_item(item)


def render_strategy_timeline(data: dict[str, Any]) -> None:
    st.subheader("Strategy Timeline")
    timeline = sorted(data["strategy_timeline"], key=version_sort_key)
    if not timeline:
        st.info("完成一次 session 后生成个人策略版本。")
        return

    for item in timeline:
        with st.container(border=True):
            st.markdown(f"**{item.get('version', 'v?')}**")
            st.write(display_text(item.get("strategy", "")))
            st.caption(f"based_on：{display_text(item.get('based_on', ''))}")
            st.caption(f"created_at：{item.get('created_at', '')}")


def render_recent_reflection(data: dict[str, Any]) -> None:
    st.subheader("证据复盘")
    latest_strategy = data.get("strategy_timeline", [])[-1] if data.get("strategy_timeline") else {}
    reflection_text = (
        st.session_state.get("last_reflection")
        or latest_strategy.get("reflection")
        or latest_strategy.get("strategy")
    )
    text_source = (
        st.session_state.get("last_text_source")
        or latest_strategy.get("reflection_source")
        or ("strategy_timeline" if latest_strategy else "")
    )
    if reflection_text:
        st.info(display_text(reflection_text))
    else:
        st.info("完成一次 session 后，这里会显示最近一次证据复盘。")
    if text_source:
        st.caption(f"最近文本复盘来源：{text_source}")
    if data["artifacts"]:
        latest_artifact = data["artifacts"][-1]
        st.caption(
            "最近图片分析来源："
            + latest_artifact.get("analysis_source", "mock_fallback")
        )
    for evidence in data["evidence_states"]:
        with st.container(border=True):
            st.markdown(f"**{evidence['hypothesis_id']}｜{evidence['evidence_level']}**")
            st.write("条件记录数：", evidence.get("condition_counts", {}))
            st.write("支持信号：", display_text("；".join(evidence.get("supporting_signals", []))))
            st.write("削弱因素：", display_text("；".join(evidence.get("weakening_factors", []))))
            st.caption("下一步：" + display_text(evidence.get("next_needed_data", "继续补充记录")))


def render_session_history(data: dict[str, Any], hypothesis_id: str | None = None) -> None:
    st.subheader("历史 session")
    sessions = [
        item
        for item in data["sessions"]
        if not hypothesis_id or item.get("hypothesis_id") == hypothesis_id
    ]
    if not sessions:
        st.info("暂无 session 记录。")
        return

    for item in reversed(sessions[-10:]):
        with st.container(border=True):
            st.markdown(
                f"**{item.get('session_id')}｜{item.get('hypothesis_id')}｜{display_text(item.get('condition', ''))}**"
            )
            st.write(
                f"自我评价 {item.get('completion_rate', 0)}%，"
                f"专注度 {item.get('focus_rating', 0)}/7，"
                f"成果数量 {item.get('outcome_metric_value', 0)}"
            )
            st.caption(
                f"{item.get('start_time', '')} - {item.get('end_time', '')}｜"
                f"任务：{display_text(item.get('task_type', ''))}"
            )
