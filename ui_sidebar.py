from __future__ import annotations

from typing import Any, Callable

import streamlit as st

from display_labels import display_text
from agent_state import current_phase, phase_label, set_phase
from scheduler import build_next_agenda
from storage import now_text, reset_user_demo_data, save_user_json
from ui_feedback import current_user_id, export_demo_data
from ui_loading import render_loading_overlay


def render_sidebar(
    data: dict[str, Any],
    reset_runtime_state: Callable[[str | None], None],
) -> str:
    with st.sidebar:
        st.subheader("实验信息")
        st.text_input(
            "participant_id",
            placeholder="P001",
            key="participant_id",
        )
        st.selectbox(
            "experiment_order",
            ["Baseline first", "N1Learn first"],
            index=0
            if st.session_state.get("experiment_order", "Baseline first") == "Baseline first"
            else 1,
            key="experiment_order",
        )
        st.caption(f"当前 user_id：{current_user_id()}")

        mode = st.radio(
            "模式切换",
            ["Baseline：普通 AI 学习建议助手", "N1Learn：长期学习实验 Agent"],
            index=1,
        )
        is_n1learn = mode.startswith("N1Learn")

        st.subheader("Agent 状态")
        phase_text = phase_label(current_phase(st.session_state.agent_state)) if is_n1learn else "Baseline Chatbot 模式"
        st.caption(f"当前 phase：{phase_text}")

        if st.button("重置当前用户 N1Learn 数据"):
            user_id = current_user_id()
            reset_user_demo_data(user_id)
            reset_runtime_state(f"已重置 user_id={user_id} 的 N1Learn 数据，其他用户和全局实验数据未受影响。")
            st.rerun()

        if st.button("导出实验数据"):
            loading = st.empty()
            with loading.container():
                render_loading_overlay("正在导出实验数据")
            json_path, csv_path = export_demo_data()
            loading.empty()
            st.success(f"JSON：{json_path.as_posix()}")
            st.success(f"CSV：{csv_path.as_posix()}")

        if not is_n1learn:
            st.caption("Baseline 模式只提供一次性 AI 学习建议、一次记录与问卷。")
            return "Baseline"

        render_experiment_selector(data)

        return "N1Learn"


def render_experiment_selector(data: dict[str, Any]) -> None:
    hypotheses = data.get("hypotheses", [])
    if not hypotheses:
        return

    st.subheader("实验选择")
    options = [item.get("hypothesis_id", "") for item in hypotheses if item.get("hypothesis_id")]
    labels = {item.get("hypothesis_id", ""): _experiment_label(item) for item in hypotheses}
    current_selected = st.session_state.get("selected_hypothesis_id", "")
    index = options.index(current_selected) if current_selected in options else 0
    selected_id = st.selectbox(
        "查看实验",
        options,
        index=index,
        format_func=lambda value: labels.get(value, value),
        key="selected_hypothesis_id",
    )
    selected = _find_hypothesis(hypotheses, selected_id)
    active = _active_hypothesis(hypotheses)
    if not selected:
        return

    status = selected.get("status", "pending")
    if status == "active":
        st.success("这是当前实验。")
        return
    if status in {"completed", "paused", "inconclusive"}:
        st.caption("该实验已结束或暂停，可查看历史和证据。")
        return
    if status != "pending":
        st.caption("当前状态暂不支持设为当前实验。")
        return

    if active and active.get("hypothesis_id") != selected_id:
        st.warning("当前已有正在验证的实验，不建议直接切换。")
        pause_current = st.checkbox("暂停当前实验并切换", value=False)
        if pause_current and st.button("设为当前实验"):
            _set_pending_active(data, selected_id, pause_current=True)
            st.rerun()
        return

    if st.button("设为当前实验"):
        _set_pending_active(data, selected_id, pause_current=False)
        st.rerun()


def _experiment_label(hypothesis: dict[str, Any]) -> str:
    text = hypothesis.get("text", "")
    display = display_text(text)
    short_text = display[:18] + "..." if len(display) > 18 else display
    return f"{hypothesis.get('hypothesis_id')}｜{hypothesis.get('status', 'pending')}｜{short_text}"


def _find_hypothesis(
    hypotheses: list[dict[str, Any]],
    hypothesis_id: str,
) -> dict[str, Any] | None:
    for item in hypotheses:
        if item.get("hypothesis_id") == hypothesis_id:
            return item
    return None


def _active_hypothesis(hypotheses: list[dict[str, Any]]) -> dict[str, Any] | None:
    active = [item for item in hypotheses if item.get("status") == "active"]
    return sorted(active, key=lambda item: item.get("priority", 999))[0] if active else None


def _set_pending_active(
    data: dict[str, Any],
    selected_id: str,
    pause_current: bool,
) -> None:
    active = _active_hypothesis(data["hypotheses"])
    if active and pause_current:
        active["status"] = "paused"
        active["evidence_state"] = "paused"
        active["paused_at"] = now_text()

    selected = _find_hypothesis(data["hypotheses"], selected_id)
    if not selected:
        return
    selected["status"] = "active"
    selected["evidence_state"] = "collecting"
    selected["activated_at"] = now_text()

    agenda = build_next_agenda(data["hypotheses"], data["sessions"])
    agenda["user_id"] = data["user_id"]
    save_user_json(data["user_id"], "hypothesis_queue.json", data["hypotheses"])
    save_user_json(data["user_id"], "agent_agenda.json", agenda)
    st.session_state.agent_state = set_phase(st.session_state.agent_state, "agenda_assignment")
    st.session_state.notice = f"{selected_id} 已设为当前实验。"
