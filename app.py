from __future__ import annotations

from typing import Any

import streamlit as st

from agent_state import (
    DEFAULT_STATE,
    can_confirm_artifact,
    current_phase,
    is_processing_phase,
    set_phase,
)
from storage import (
    ensure_data_files,
    ensure_user_data_files,
    load_json,
    load_user_json,
)
from ui_baseline import render_baseline_mode
from ui_feedback import current_user_id
from ui_n1learn import render_n1learn_mode
from ui_sidebar import render_sidebar


st.set_page_config(
    page_title="N1Learn",
    page_icon="N1",
    layout="wide",
    initial_sidebar_state="expanded",
)
ensure_data_files()


WELCOME_MESSAGE = (
    "你好，我是 N1Learn。我会帮你把学习困惑拆成可验证假设，"
    "并在每次 session 后更新证据和策略版本。"
)


def init_session_state() -> None:
    st.session_state.setdefault("agent_state", dict(DEFAULT_STATE))
    st.session_state.setdefault(
        "messages",
        [{"role": "assistant", "content": WELCOME_MESSAGE}],
    )
    st.session_state.setdefault("running_session", None)
    st.session_state.setdefault("pending_session_record", None)
    st.session_state.setdefault("pending_hypothesis_id", None)
    st.session_state.setdefault("last_reflection", "")
    st.session_state.setdefault("last_text_source", "")
    st.session_state.setdefault("last_problem_clarification", None)
    st.session_state.setdefault("last_created_hypotheses", [])
    st.session_state.setdefault("last_gate_candidates", [])
    st.session_state.setdefault("pending_candidate_experiments", [])
    st.session_state.setdefault("pending_candidate_gate_message", "")
    st.session_state.setdefault("notice", "")
    st.session_state.setdefault("baseline_running_session", None)
    st.session_state.setdefault("baseline_problem_text", "")
    st.session_state.setdefault("baseline_advice_result", None)
    st.session_state.setdefault("baseline_latest_summary", None)
    st.session_state.setdefault("participant_id", "")
    st.session_state.setdefault("experiment_order", "Baseline first")


def reset_runtime_state(message: str | None = None) -> None:
    st.session_state.agent_state = dict(DEFAULT_STATE)
    st.session_state.messages = [{"role": "assistant", "content": WELCOME_MESSAGE}]
    st.session_state.running_session = None
    st.session_state.pending_session_record = None
    st.session_state.pending_hypothesis_id = None
    st.session_state.last_reflection = ""
    st.session_state.last_text_source = ""
    st.session_state.last_problem_clarification = None
    st.session_state.last_created_hypotheses = []
    st.session_state.last_gate_candidates = []
    st.session_state.pending_candidate_experiments = []
    st.session_state.pending_candidate_gate_message = ""
    st.session_state.baseline_running_session = None
    st.session_state.baseline_problem_text = ""
    st.session_state.baseline_advice_result = None
    st.session_state.baseline_latest_summary = None
    st.session_state.notice = message or "当前运行状态已重置，uploads/ 图片未删除。"


def active_hypothesis(data: dict[str, Any]) -> dict[str, Any] | None:
    active_items = [
        item for item in data.get("hypotheses", []) if item.get("status") == "active"
    ]
    if not active_items:
        return None
    return sorted(active_items, key=lambda item: item.get("priority", 999))[0]


def has_resumeable_agenda(data: dict[str, Any]) -> bool:
    hypothesis = active_hypothesis(data)
    if not hypothesis:
        return False
    agenda = data.get("agenda") or {}
    agenda_hypothesis_id = agenda.get("current_hypothesis_id")
    if agenda_hypothesis_id and agenda_hypothesis_id != hypothesis.get("hypothesis_id"):
        return False
    return bool(agenda.get("next_condition"))


def reconcile_runtime_state(data: dict[str, Any]) -> None:
    phase = current_phase(st.session_state.agent_state)
    if st.session_state.running_session and phase != "session_running":
        st.session_state.agent_state = set_phase(st.session_state.agent_state, "session_running")
    elif st.session_state.pending_session_record and not (
        can_confirm_artifact(phase) or is_processing_phase(phase)
    ):
        st.session_state.agent_state = set_phase(st.session_state.agent_state, "session_finished")
    elif (
        not st.session_state.running_session
        and not st.session_state.pending_session_record
        and (phase == "session_running" or can_confirm_artifact(phase) or is_processing_phase(phase))
    ):
        st.session_state.agent_state = set_phase(st.session_state.agent_state, "agenda_assignment")
    elif (
        phase == "idle"
        and not st.session_state.running_session
        and not st.session_state.pending_session_record
        and not st.session_state.pending_candidate_experiments
        and has_resumeable_agenda(data)
    ):
        st.session_state.agent_state = set_phase(st.session_state.agent_state, "agenda_assignment")


def load_all() -> dict[str, Any]:
    user_id = current_user_id()
    ensure_user_data_files(user_id)
    return {
        "user_id": user_id,
        "user_profile": load_user_json(user_id, "user_profile.json", {}),
        "hypotheses": load_user_json(user_id, "hypothesis_queue.json", []),
        "agenda": load_user_json(user_id, "agent_agenda.json", {}),
        "sessions": load_user_json(user_id, "sessions.json", []),
        "artifacts": load_user_json(user_id, "artifacts.json", []),
        "evidence_states": load_user_json(user_id, "evidence_states.json", []),
        "strategy_timeline": load_user_json(user_id, "strategy_timeline.json", []),
        "baseline_sessions": load_json("baseline_sessions.json", []),
        "user_feedback": load_json("user_feedback.json", []),
    }


def render_sidebar_hint() -> None:
    if st.session_state.get("participant_id", "").strip():
        return
    st.info(
        "手机端测试提示：请先点击页面左上角的 » / 菜单按钮打开侧栏，"
        "填写 participant_id、experiment_order，并确认体验模式。"
    )


def main() -> None:
    init_session_state()
    data = load_all()
    reconcile_runtime_state(data)
    mode = render_sidebar(data, reset_runtime_state)
    render_sidebar_hint()

    if mode == "Baseline":
        render_baseline_mode(data)
        return

    render_n1learn_mode(data)


if __name__ == "__main__":
    main()
