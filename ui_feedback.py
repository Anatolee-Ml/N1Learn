from __future__ import annotations

from typing import Any

import streamlit as st

from storage import (
    ensure_user_data_files,
    load_json,
    load_user_json,
    next_id,
    now_text,
    sanitize_user_id,
    save_json,
    write_output_csv,
    write_output_json,
)


FEEDBACK_CSV_FIELDS = [
    "participant_id",
    "experiment_order",
    "mode",
    "questionnaire_type",
    "timestamp",
    "problem_understanding",
    "confounder_awareness",
    "plan_clarity",
    "evidence_feeling",
    "willingness_to_continue",
    "long_term_companionship",
    "resume_state_feeling",
    "personalization_feeling",
    "low_operation_burden",
    "low_thinking_burden",
    "action_clarity",
    "confounder_text",
    "next_plan_text",
    "open_feedback",
    "prefer_n1learn_continue",
    "prefer_n1learn_plan_clarity",
    "prefer_n1learn_follow_up",
    "preferred_system",
    "comparison_reason",
    "created_at",
]


def current_user_id() -> str:
    return sanitize_user_id(st.session_state.get("participant_id", ""))


def experiment_context() -> dict[str, str]:
    return {
        "participant_id": current_user_id(),
        "raw_participant_id": st.session_state.get("participant_id", "").strip(),
        "experiment_order": st.session_state.get("experiment_order", "Baseline first"),
    }


def normalize_mode(mode: str) -> str:
    normalized = mode.lower().strip()
    if normalized.startswith("baseline"):
        return "baseline"
    if normalized.startswith("comparison") or normalized.startswith("final"):
        return "final_comparison"
    return "n1learn"


def feedback_summary_rows(feedback_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for item in feedback_items:
        rows.append(
            {
                "participant_id": item.get("participant_id", ""),
                "experiment_order": item.get("experiment_order", ""),
                "mode": normalize_mode(str(item.get("mode", ""))),
                "questionnaire_type": item.get("questionnaire_type", "post_task"),
                "timestamp": item.get("timestamp", item.get("created_at", "")),
                "problem_understanding": item.get("problem_understanding", item.get("clarity", "")),
                "confounder_awareness": item.get("confounder_awareness", item.get("confounders", "")),
                "plan_clarity": item.get("plan_clarity", item.get("plan", "")),
                "evidence_feeling": item.get("evidence_feeling", item.get("evidence_feel", "")),
                "willingness_to_continue": item.get("willingness_to_continue", item.get("willingness", "")),
                "long_term_companionship": item.get("long_term_companionship", item.get("companionship", "")),
                "resume_state_feeling": item.get("resume_state_feeling", ""),
                "personalization_feeling": item.get("personalization_feeling", ""),
                "low_operation_burden": item.get("low_operation_burden", ""),
                "low_thinking_burden": item.get("low_thinking_burden", ""),
                "action_clarity": item.get("action_clarity", ""),
                "confounder_text": item.get("confounder_text", ""),
                "next_plan_text": item.get("next_plan_text", ""),
                "open_feedback": item.get("open_feedback", item.get("open_answer", "")),
                "prefer_n1learn_continue": item.get("prefer_n1learn_continue", ""),
                "prefer_n1learn_plan_clarity": item.get("prefer_n1learn_plan_clarity", ""),
                "prefer_n1learn_follow_up": item.get("prefer_n1learn_follow_up", ""),
                "preferred_system": item.get("preferred_system", ""),
                "comparison_reason": item.get("comparison_reason", ""),
                "created_at": item.get("created_at", ""),
            }
        )
    return rows


def feedback_match_key(item: dict[str, Any]) -> tuple[str, str, str, str]:
    return (
        str(item.get("participant_id", "")),
        str(item.get("experiment_order", "")),
        normalize_mode(str(item.get("mode", ""))),
        str(item.get("questionnaire_type", "post_task")),
    )


def upsert_feedback_item(item: dict[str, Any]) -> str:
    feedback_items = load_json("user_feedback.json", [])
    updated_item = dict(item)
    target_key = feedback_match_key(updated_item)
    for index, existing in enumerate(feedback_items):
        if feedback_match_key(existing) == target_key:
            updated_item["feedback_id"] = existing.get("feedback_id") or updated_item.get(
                "feedback_id"
            ) or next_id(feedback_items, "F", "feedback_id")
            feedback_items[index] = updated_item
            save_json("user_feedback.json", feedback_items)
            return "updated"

    updated_item["feedback_id"] = updated_item.get("feedback_id") or next_id(
        feedback_items,
        "F",
        "feedback_id",
    )
    feedback_items.append(updated_item)
    save_json("user_feedback.json", feedback_items)
    return "created"


def export_demo_data() -> tuple[Any, Any]:
    feedback_items = load_json("user_feedback.json", [])
    user_id = current_user_id()
    ensure_user_data_files(user_id)
    payload = {
        "current_user_id": user_id,
        "baseline_sessions": load_json("baseline_sessions.json", []),
        "user_profile": load_user_json(user_id, "user_profile.json", {}),
        "n1learn_sessions": load_user_json(user_id, "sessions.json", []),
        "hypothesis_queue": load_user_json(user_id, "hypothesis_queue.json", []),
        "evidence_states": load_user_json(user_id, "evidence_states.json", []),
        "strategy_timeline": load_user_json(user_id, "strategy_timeline.json", []),
        "artifacts": load_user_json(user_id, "artifacts.json", []),
        "agent_agenda": load_user_json(user_id, "agent_agenda.json", {}),
        "user_feedback": feedback_items,
    }
    json_path = write_output_json("demo_export.json", payload)
    csv_path = write_output_csv(
        "feedback_summary.csv",
        feedback_summary_rows(feedback_items),
        FEEDBACK_CSV_FIELDS,
    )
    return json_path, csv_path


def render_feedback_form(mode: str) -> None:
    st.subheader("体验后问卷")
    normalized_mode = normalize_mode(mode)
    render_post_task_questionnaire(mode, normalized_mode)
    render_final_comparison_questionnaire()


def render_post_task_questionnaire(mode: str, normalized_mode: str) -> None:
    st.caption("1 表示非常不同意，7 表示非常同意。")
    form_key = f"feedback_form_{mode.lower()}"
    with st.form(form_key, clear_on_submit=False):
        st.markdown("**核心体验指标**")
        problem_understanding = st.slider(
            "我能清楚理解自己学习效率低的原因",
            1,
            7,
            4,
            key=f"{mode}_problem_understanding",
        )
        confounder_awareness = st.slider(
            "系统让我意识到可能存在混杂变量",
            1,
            7,
            4,
            key=f"{mode}_confounder_awareness",
        )
        plan_clarity = st.slider(
            "系统给出的下一轮学习计划清晰",
            1,
            7,
            4,
            key=f"{mode}_plan_clarity",
        )
        evidence_feeling = st.slider(
            "系统反馈具有证据感",
            1,
            7,
            4,
            key=f"{mode}_evidence_feeling",
        )
        willingness_to_continue = st.slider(
            "我愿意继续使用这个系统",
            1,
            7,
            4,
            key=f"{mode}_willingness_to_continue",
        )
        long_term_companionship = st.slider(
            "我感觉系统具有长期陪伴感",
            1,
            7,
            4,
            key=f"{mode}_long_term_companionship",
        )
        resume_state_feeling = st.slider(
            "我感觉系统能接续上一次的学习状态",
            1,
            7,
            4,
            key=f"{mode}_resume_state_feeling",
        )
        personalization_feeling = st.slider(
            "我感觉系统给出的建议是个性化的",
            1,
            7,
            4,
            key=f"{mode}_personalization_feeling",
        )

        st.markdown("**认知负担指标**")
        low_operation_burden = st.slider(
            "使用这个系统让我感到操作负担较低",
            1,
            7,
            4,
            key=f"{mode}_low_operation_burden",
        )
        low_thinking_burden = st.slider(
            "使用这个系统让我感到思考负担较低",
            1,
            7,
            4,
            key=f"{mode}_low_thinking_burden",
        )
        action_clarity = st.slider(
            "我能快速理解系统让我做什么",
            1,
            7,
            4,
            key=f"{mode}_action_clarity",
        )

        st.markdown("**开放题**")
        confounder_text = st.text_area(
            "请写出你认为本次学习结果可能受到哪些因素影响",
            key=f"{mode}_confounder_text",
        )
        next_plan_text = st.text_area(
            "请写出你下一轮学习准备怎么做",
            key=f"{mode}_next_plan_text",
        )
        open_answer = st.text_area(
            "你觉得这个系统最有帮助/最困惑的地方是什么？",
            key=f"{mode}_open_answer",
        )
        submitted = st.form_submit_button("保存问卷")

    if submitted:
        context = experiment_context()
        if not context["raw_participant_id"]:
            st.warning("提交问卷前请先在 sidebar 填写 participant_id。普通 session 试用不受影响。")
            return

        timestamp = now_text()
        action = upsert_feedback_item(
            {
                "participant_id": context["participant_id"],
                "experiment_order": context["experiment_order"],
                "mode": normalized_mode,
                "questionnaire_type": "post_task",
                "timestamp": timestamp,
                "problem_understanding": problem_understanding,
                "confounder_awareness": confounder_awareness,
                "plan_clarity": plan_clarity,
                "evidence_feeling": evidence_feeling,
                "willingness_to_continue": willingness_to_continue,
                "long_term_companionship": long_term_companionship,
                "resume_state_feeling": resume_state_feeling,
                "personalization_feeling": personalization_feeling,
                "low_operation_burden": low_operation_burden,
                "low_thinking_burden": low_thinking_burden,
                "action_clarity": action_clarity,
                "confounder_text": confounder_text,
                "next_plan_text": next_plan_text,
                "open_feedback": open_answer,
                "created_at": timestamp,
            }
        )
        st.success("问卷已覆盖保存。" if action == "updated" else "问卷已保存。")


def render_final_comparison_questionnaire() -> None:
    context = experiment_context()
    feedback_items = load_json("user_feedback.json", [])
    participant_items = [
        item
        for item in feedback_items
        if item.get("participant_id") == context["participant_id"]
    ]
    completed_modes = {
        normalize_mode(str(item.get("mode", "")))
        for item in participant_items
        if item.get("questionnaire_type", "post_task") == "post_task"
    }
    has_both_systems = {"baseline", "n1learn"}.issubset(completed_modes)
    if not has_both_systems:
        st.caption("完成 Baseline 和 N1Learn 两个系统的体验后，会显示最终对比问卷。")
        return

    existing_comparison = any(
        item.get("questionnaire_type") == "final_comparison"
        for item in participant_items
    )
    if existing_comparison:
        st.caption("该 participant_id 已提交过最终对比问卷；再次保存会覆盖原记录。")

    st.divider()
    st.subheader("最终对比问卷")
    st.caption("请在两个系统都体验并填写过体验后问卷后作答。1 表示非常不同意，7 表示非常同意。")
    with st.form("final_comparison_form", clear_on_submit=False):
        prefer_n1learn_continue = st.slider(
            "相比另一个系统，我更愿意继续使用 N1Learn",
            1,
            7,
            4,
            key="comparison_prefer_n1learn_continue",
        )
        prefer_n1learn_plan_clarity = st.slider(
            "相比另一个系统，N1Learn 更能让我形成清晰的下一步计划",
            1,
            7,
            4,
            key="comparison_prefer_n1learn_plan_clarity",
        )
        prefer_n1learn_follow_up = st.slider(
            "相比另一个系统，N1Learn 更像是在持续跟进我的学习问题",
            1,
            7,
            4,
            key="comparison_prefer_n1learn_follow_up",
        )
        preferred_system = st.radio(
            "你更偏好哪个系统？",
            ["Baseline", "N1Learn", "差不多"],
            key="comparison_preferred_system",
        )
        comparison_reason = st.text_area(
            "请简要说明原因",
            key="comparison_reason",
        )
        submitted = st.form_submit_button("保存最终对比问卷")

    if submitted:
        if not context["raw_participant_id"]:
            st.warning("提交问卷前请先在 sidebar 填写 participant_id。")
            return
        timestamp = now_text()
        action = upsert_feedback_item(
            {
                "participant_id": context["participant_id"],
                "experiment_order": context["experiment_order"],
                "mode": "final_comparison",
                "questionnaire_type": "final_comparison",
                "timestamp": timestamp,
                "prefer_n1learn_continue": prefer_n1learn_continue,
                "prefer_n1learn_plan_clarity": prefer_n1learn_plan_clarity,
                "prefer_n1learn_follow_up": prefer_n1learn_follow_up,
                "preferred_system": preferred_system,
                "comparison_reason": comparison_reason,
                "created_at": timestamp,
            }
        )
        st.success("最终对比问卷已覆盖保存。" if action == "updated" else "最终对比问卷已保存。")
