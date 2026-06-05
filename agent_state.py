from __future__ import annotations

from dataclasses import dataclass


FLOW = [
    "idle",
    "problem_clarification",
    "hypothesis_generation",
    "experiment_planning",
    "agenda_assignment",
    "session_running",
    "session_finished",
    "artifact_analysis",
    "evidence_update",
    "reflection_generation",
    "strategy_update",
    "next_agenda_assignment",
]


DEFAULT_STATE = {
    "phase": "idle",
    "last_user_problem": "",
    "active_session_id": None,
}


ARTIFACT_PHASES = {"session_finished", "artifact_analysis"}
PROCESSING_PHASES = {
    "evidence_update",
    "reflection_generation",
    "strategy_update",
    "next_agenda_assignment",
}


@dataclass
class RunningSession:
    session_id: str
    hypothesis_id: str
    condition: str
    task_type: str
    goal: str
    start_time: str


def next_phase_after_user_message(text: str) -> str:
    if not text.strip():
        return "idle"
    return "problem_clarification"


def set_phase(state: dict, phase: str) -> dict:
    if phase not in FLOW:
        raise ValueError(f"Unknown phase: {phase}")
    updated = dict(state)
    updated["phase"] = phase
    return updated


def current_phase(state: dict) -> str:
    return state.get("phase", "idle")


def can_input_problem(phase: str) -> bool:
    return phase in {"idle", "agenda_assignment"}


def can_start_session(phase: str) -> bool:
    return phase == "agenda_assignment"


def can_end_session(phase: str) -> bool:
    return phase == "session_running"


def can_confirm_artifact(phase: str) -> bool:
    return phase in ARTIFACT_PHASES


def is_processing_phase(phase: str) -> bool:
    return phase in PROCESSING_PHASES


def phase_label(phase: str) -> str:
    labels = {
        "idle": "等待学习困惑",
        "problem_clarification": "澄清问题",
        "hypothesis_generation": "生成假设",
        "experiment_planning": "设计实验",
        "agenda_assignment": "安排今日条件",
        "session_running": "学习进行中",
        "session_finished": "Session 已结束",
        "artifact_analysis": "成果图片分析",
        "evidence_update": "证据更新",
        "reflection_generation": "生成复盘",
        "strategy_update": "更新策略版本",
        "next_agenda_assignment": "安排下一轮",
    }
    return labels.get(phase, phase)
