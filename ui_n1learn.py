from __future__ import annotations

from datetime import datetime
from typing import Any

import streamlit as st

from agent_state import (
    RunningSession,
    can_input_problem,
    current_phase,
    phase_label,
    set_phase,
)
from display_labels import display_list, display_text
from evidence_rules import evaluate_evidence, upsert_evidence_state
from longitudinal_context import (
    build_longitudinal_context_for_problem,
    build_longitudinal_context_for_reflection,
    build_user_profile_from_history,
)
from model_client import (
    analyze_artifact_image,
    generate_hypothesis_candidates,
    generate_problem_clarification,
    generate_reflection_text,
    validate_and_normalize_hypothesis_candidates,
)
from scheduler import build_next_agenda, next_strategy_item
from storage import (
    append_user_json_item,
    next_id,
    now_text,
    save_uploaded_file,
    save_user_json,
)
from ui_analytics import render_longitudinal_evidence_panel
from ui_cards import (
    find_active_hypothesis_without_mutation,
    find_evidence_state,
    render_agenda_reason_card,
    render_bullet_list,
    render_evidence_card,
    render_hypothesis_queue,
    render_longitudinal_memory_card,
    render_progress_steps,
    render_recent_reflection,
    render_session_card,
    render_session_history,
    render_strategy_timeline,
)
from ui_feedback import current_user_id, experiment_context, render_feedback_form
from ui_loading import render_loading_overlay


def set_app_phase(phase: str) -> None:
    st.session_state.agent_state = set_phase(st.session_state.agent_state, phase)


def get_phase() -> str:
    return current_phase(st.session_state.agent_state)


def parse_tags(raw: str) -> list[str]:
    return [part.strip() for part in raw.replace("，", ",").split(",") if part.strip()]


def merge_tags(selected: list[str], raw: str) -> list[str]:
    seen = set()
    tags = []
    for tag in selected + parse_tags(raw):
        if tag and tag not in seen:
            tags.append(tag)
            seen.add(tag)
    return tags


def attach_agenda_user(agenda: dict[str, Any], user_id: str) -> dict[str, Any]:
    updated = dict(agenda)
    updated["user_id"] = user_id
    return updated


def empty_agenda(user_id: str, reason: str) -> dict[str, Any]:
    return {
        "user_id": user_id,
        "current_hypothesis_id": "",
        "next_condition": "",
        "next_task_suggestion": "请在左侧选择一个 pending 实验设为当前实验。",
        "reason": reason,
        "due": "after_experiment_selection",
        "updated_at": now_text(),
    }


def selected_hypothesis_id(data: dict[str, Any]) -> str | None:
    selected = st.session_state.get("selected_hypothesis_id", "")
    if selected and any(item.get("hypothesis_id") == selected for item in data["hypotheses"]):
        return selected
    active = find_active_hypothesis_without_mutation(data["hypotheses"])
    return active.get("hypothesis_id") if active else None


def evidence_for_hypothesis(data: dict[str, Any], hypothesis_id: str | None) -> dict[str, Any] | None:
    return find_evidence_state(data["evidence_states"], hypothesis_id)


def get_experiment_progress(
    hypothesis: dict[str, Any],
    sessions: list[dict[str, Any]],
    evidence_state: dict[str, Any] | None,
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
    total_sessions = len(related_sessions)
    counts = list(condition_counts.values())
    min_sessions_met = bool(counts) and all(count >= 2 for count in counts)
    balance_met = bool(counts) and max(counts) - min(counts) <= 1
    evidence_level = (evidence_state or {}).get("evidence_level", "弱")
    level_order = ["弱", "中等偏弱", "中等", "中等偏强"]
    level_index = level_order.index(evidence_level) if evidence_level in level_order else 0

    if total_sessions >= 6 and evidence_level in {"弱", "中等偏弱"}:
        suggested_action = "mark_inconclusive"
        reason = (
            f"当前 {hypothesis_id} 已记录 {total_sessions} 次，"
            f"但证据等级仍为 {evidence_level}，可以标记为证据不足并暂停。"
        )
    elif counts and not balance_met:
        missing_condition = min(condition_counts.items(), key=lambda item: item[1])[0]
        needed = max(condition_counts.values()) - condition_counts[missing_condition]
        suggested_action = "continue_collecting"
        reason = (
            f"当前 {hypothesis_id} 已记录 {total_sessions} 次：{_condition_count_text(condition_counts)}。"
            f"下一步建议：补充 {max(1, needed)} 次“{missing_condition}”条件，使对照更平衡。"
        )
    elif min_sessions_met and level_index >= 1:
        suggested_action = "complete_experiment"
        reason = (
            f"当前 {hypothesis_id} 已记录 {total_sessions} 次：{_condition_count_text(condition_counts)}。"
            "每个条件已有至少 2 条记录，可以完成本实验并保留当前策略版本。"
        )
    else:
        suggested_action = "continue_collecting"
        if counts:
            missing_condition = min(condition_counts.items(), key=lambda item: item[1])[0]
            reason = (
                f"当前 {hypothesis_id} 已记录 {total_sessions} 次：{_condition_count_text(condition_counts)}。"
                f"下一步建议：继续补充“{missing_condition}”条件。"
            )
        else:
            reason = f"当前 {hypothesis_id} 还没有 session 记录，先完成第一条学习记录。"

    return {
        "total_sessions": total_sessions,
        "condition_counts": condition_counts,
        "min_sessions_met": min_sessions_met,
        "balance_met": balance_met,
        "suggested_action": suggested_action,
        "reason": reason,
    }


def _condition_count_text(condition_counts: dict[str, int]) -> str:
    return "，".join(f"{condition} {count} 次" for condition, count in condition_counts.items())


def build_candidate_reply(
    clarification: dict[str, Any],
    candidates: list[dict[str, Any]],
    all_downgraded: bool,
    longitudinal_context: dict[str, Any] | None = None,
) -> str:
    factors = "、".join(clarification.get("possible_factors", [])) or "暂未稳定识别"
    memory_note = ""
    active_summary = (longitudinal_context or {}).get("active_experiment", {})
    active_hypothesis = active_summary.get("active_hypothesis", {})
    if active_hypothesis:
        memory_note = (
            f"\n\n长期记忆：你之前已经在验证/记录过 "
            f"{active_hypothesis.get('hypothesis_id')}｜{display_text(active_hypothesis.get('text'))}，"
            f"目前有 {active_summary.get('total_sessions', 0)} 条相关 session。"
            "本轮候选会尽量避开重复方向。"
        )
    message = (
        f"文本分析来源：{clarification.get('analysis_source', 'template_fallback')}\n\n"
        f"困惑摘要：{display_text(clarification.get('problem_summary', ''))}\n\n"
        f"可能因素：{display_text(factors)}\n\n"
        f"已生成 {len(candidates)} 个候选实验卡。请先在下方确认采用哪一个实验，"
        "确认后我再把它写入假设队列并安排本轮 session。"
        f"{memory_note}"
    )
    if all_downgraded:
        message += "\n\n这些因素更适合作为混杂变量记录，系统已生成一个低风险学习内替代实验。"
    return message


def next_hypothesis_id(hypotheses: list[dict[str, Any]]) -> str:
    max_number = 0
    for hypothesis in hypotheses:
        raw_id = str(hypothesis.get("hypothesis_id", ""))
        if raw_id.startswith("H") and raw_id[1:].isdigit():
            max_number = max(max_number, int(raw_id[1:]))
    return f"H{max_number + 1}"


def has_sessions_for_hypothesis(
    hypothesis: dict[str, Any] | None,
    sessions: list[dict[str, Any]],
) -> bool:
    if not hypothesis:
        return False
    hypothesis_id = hypothesis.get("hypothesis_id")
    return any(session.get("hypothesis_id") == hypothesis_id for session in sessions)


def passes_hypothesis_gate(candidate: dict[str, Any]) -> bool:
    conditions = candidate.get("normalized_conditions") or candidate.get("conditions") or []
    return (
        candidate.get("experiment_role") == "intervention"
        and candidate.get("risk_level") == "low"
        and int(candidate.get("feasibility_score", 0)) >= 4
        and len(conditions) >= 2
    )


def assign_hypothesis_ids(
    raw_candidates: list[dict[str, Any]],
    hypotheses: list[dict[str, Any]],
    sessions: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], str]:
    created = []
    existing_texts = {str(item.get("text", "")).strip() for item in hypotheses}
    next_priority = max([item.get("priority", 0) for item in hypotheses] or [0]) + 1
    for raw in raw_candidates:
        text = str(raw.get("text", "")).strip()
        if not text or text in existing_texts:
            continue
        item = {
            "hypothesis_id": next_hypothesis_id(hypotheses),
            "text": text,
            "status": "pending",
            "priority": next_priority,
            "conditions": raw.get("normalized_conditions") or raw.get("conditions") or ["当前做法", "调整做法"],
            "target_metrics": raw.get("target_metrics") or ["自我评价", "专注度自评", "成果数量"],
            "priority_reason": raw.get("priority_reason", "由文本 agent 生成"),
            "confounders_to_track": raw.get("confounders_to_track", []),
            "clarification_questions": raw.get("clarification_questions", []),
            "gate_reason": raw.get("gate_reason", ""),
            "variable_type": raw.get("variable_type", ""),
            "experiment_role": raw.get("experiment_role", ""),
            "feasibility_score": raw.get("feasibility_score", ""),
            "risk_level": raw.get("risk_level", ""),
            "evidence_state": "not_started",
            "created_at": now_text(),
        }
        hypotheses.append(item)
        created.append(item)
        existing_texts.add(text)
        next_priority += 1

    if not created:
        return created, "没有生成新的非重复假设，继续沿用当前假设队列。"

    active = find_active_hypothesis_without_mutation(hypotheses)
    active_has_sessions = has_sessions_for_hypothesis(active, sessions)

    if active and active_has_sessions:
        return created, "当前已有正在验证的假设，新假设已加入队列。"

    if active and not active_has_sessions:
        active["status"] = "pending"
        active["evidence_state"] = "not_started"

    created[0]["status"] = "active"
    created[0]["evidence_state"] = "collecting"
    if active:
        return created, "当前 active hypothesis 还没有 session，新输入已替换为本轮 active hypothesis。"
    return created, "第一个新假设已设为 active，系统将据此安排本轮 session。"


def render_chat(data: dict[str, Any]) -> None:
    st.subheader("对话 Agent")
    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            content = message["content"]
            st.write(display_text(content) if message["role"] == "assistant" else content)
    if st.session_state.last_text_source:
        st.caption(f"最近文本 agent 来源：{st.session_state.last_text_source}")

    phase = get_phase()
    if not can_input_problem(phase):
        st.info(f"当前阶段：{phase_label(phase)}。请先完成右侧当前步骤。")
        return

    user_text = st.chat_input("输入你的学习困惑")
    if not user_text:
        return

    st.session_state.messages.append({"role": "user", "content": user_text})
    render_loading_overlay("正在生成候选实验")
    hypotheses = data["hypotheses"]
    longitudinal_context = build_longitudinal_context_for_problem(data["user_id"], user_text)
    clarification = generate_problem_clarification(
        user_text,
        hypotheses,
        longitudinal_context=longitudinal_context,
    )
    raw_candidates = generate_hypothesis_candidates(
        user_text,
        hypotheses,
        longitudinal_context=longitudinal_context,
    )
    gated_candidates = validate_and_normalize_hypothesis_candidates(raw_candidates, user_text)
    accepted_candidates = [item for item in gated_candidates if passes_hypothesis_gate(item)]
    all_downgraded = bool(
        accepted_candidates
        and accepted_candidates[0].get("gate_reason", "").startswith("替代通过 gate")
    )
    reply = build_candidate_reply(
        clarification,
        accepted_candidates,
        all_downgraded,
        longitudinal_context,
    )

    set_app_phase("hypothesis_generation")
    st.session_state.agent_state["last_user_problem"] = user_text
    st.session_state.last_problem_clarification = clarification
    st.session_state.last_created_hypotheses = []
    st.session_state.last_gate_candidates = gated_candidates
    st.session_state.pending_candidate_experiments = accepted_candidates
    st.session_state.pending_candidate_gate_message = (
        "这些因素更适合作为混杂变量记录，系统已生成一个低风险学习内替代实验。"
        if all_downgraded
        else ""
    )
    st.session_state.last_text_source = clarification.get("analysis_source", "template_fallback")
    st.session_state.messages.append({"role": "assistant", "content": reply})
    st.rerun()


def render_clarification_panel() -> None:
    st.subheader("VLM 澄清分析")
    clarification = st.session_state.last_problem_clarification
    with st.container(border=True):
        if not clarification:
            st.info("输入学习困惑后，这里会显示文本 agent 的澄清分析。")
            return

        st.caption(f"来源：{clarification.get('analysis_source', 'template_fallback')}")
        st.write(f"**困惑摘要：** {display_text(clarification.get('problem_summary', '暂无'))}")
        st.write(f"**优先验证方向：** {display_text(clarification.get('priority_focus', '暂无'))}")
        st.write("**可能因素**")
        render_bullet_list(clarification.get("possible_factors", []), "暂无稳定识别的因素")
        st.write("**需要确认的问题**")
        render_bullet_list(clarification.get("follow_up_questions", []), "暂无必须追问的问题")

        created = st.session_state.last_created_hypotheses
        if created:
            st.write("**本轮新增候选**")
            for item in created:
                st.caption(f"{item.get('hypothesis_id')}｜{item.get('status', 'pending')}")
                st.write(display_text(item.get("text", "")))
                if item.get("gate_reason"):
                    st.caption("gate_reason：" + display_text(item.get("gate_reason", "")))

        gate_candidates = st.session_state.last_gate_candidates
        downgraded = [item for item in gate_candidates if not passes_hypothesis_gate(item)]
        downgraded_confounders = sorted(
            {
                confounder
                for item in downgraded
                for confounder in item.get("confounders_to_track", [])
            }
        )
        if downgraded_confounders:
            st.warning("这些因素可能影响结果，但本轮仅作为混杂变量记录。")
            render_bullet_list(downgraded_confounders, "暂无降级混杂变量")

        if downgraded:
            with st.expander("未进入 active experiment 的候选", expanded=False):
                for item in downgraded:
                    st.markdown(f"**{item.get('experiment_role', 'unknown')}｜{item.get('variable_type', 'ambiguous')}**")
                    st.write(display_text(item.get("text", "")))
                    st.caption(f"risk={item.get('risk_level')}，feasibility={item.get('feasibility_score')}/5")
                    st.caption("gate_reason：" + display_text(item.get("gate_reason", "")))


def adopt_candidate_experiment(candidate: dict[str, Any], data: dict[str, Any]) -> None:
    hypotheses = data["hypotheses"]
    sessions = data["sessions"]
    created, queue_note = assign_hypothesis_ids([candidate], hypotheses, sessions)
    if not created:
        st.session_state.notice = "这个实验已经在假设队列中，未重复添加。"
        st.session_state.pending_candidate_experiments = []
        st.session_state.pending_candidate_gate_message = ""
        st.rerun()
        return

    user_id = data["user_id"]
    agenda = attach_agenda_user(build_next_agenda(hypotheses, sessions), user_id)
    save_user_json(user_id, "hypothesis_queue.json", hypotheses)
    save_user_json(user_id, "agent_agenda.json", agenda)

    adopted = created[0]
    st.session_state.last_created_hypotheses = created
    st.session_state.pending_candidate_experiments = []
    st.session_state.pending_candidate_gate_message = ""
    set_app_phase("agenda_assignment")

    if adopted.get("status") == "active":
        st.session_state.notice = (
            f"已采用 {adopted['hypothesis_id']} 作为本轮 active experiment，agenda 已更新。"
        )
    else:
        st.session_state.notice = (
            f"已将 {adopted['hypothesis_id']} 加入 pending 队列。{queue_note}"
        )
    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": f"已采用候选实验：{adopted['hypothesis_id']}｜{display_text(adopted['text'])}\n\n{display_text(queue_note)}",
        }
    )
    st.rerun()


def render_candidate_experiment_cards(data: dict[str, Any]) -> None:
    candidates = st.session_state.pending_candidate_experiments
    if not candidates:
        return

    st.subheader("候选实验卡")
    if st.session_state.pending_candidate_gate_message:
        st.warning(st.session_state.pending_candidate_gate_message)

    for index, candidate in enumerate(candidates):
        with st.container(border=True):
            if index == 0:
                st.success("推荐本轮实验")
            st.markdown(f"**{display_text(candidate.get('text', ''))}**")
            conditions = candidate.get("normalized_conditions") or candidate.get("conditions", [])
            if conditions:
                st.caption("conditions： " + " / ".join(display_list(conditions)))
            with st.expander("查看实验卡详情", expanded=False):
                st.write("**target_metrics**")
                render_bullet_list(candidate.get("target_metrics", []), "暂无指标")
                st.write("**confounders_to_track**")
                render_bullet_list(candidate.get("confounders_to_track", []), "暂无需要额外记录的混杂变量")
                st.write("**clarification_questions**")
                render_bullet_list(candidate.get("clarification_questions", []), "暂无必须追问的问题")
                st.caption("priority_reason：" + display_text(candidate.get("priority_reason", "")))
                st.caption("gate_reason：" + display_text(candidate.get("gate_reason", "")))
            if st.button("采用这个实验", key=f"adopt_candidate_{index}", type="primary" if index == 0 else "secondary"):
                adopt_candidate_experiment(candidate, data)


def render_demo_explainer() -> None:
    with st.container(border=True):
        st.subheader("Demo 说明")
        st.write(
            "用户先用自然语言提出学习困惑，N1Learn 会把困惑拆成可验证的学习假设。"
            "Agent 根据当前假设和已有证据安排下一次实验条件。"
            "用户完成真实学习后记录 session，并可上传成果图片生成可确认结果。"
            "系统随后用规则更新证据等级、指出不确定因素，并追加 Strategy Timeline。"
            "下一轮任务会基于证据缺口继续调度，而不是随机安排。"
        )


def render_start_session_form(
    hypothesis: dict[str, Any],
    agenda: dict[str, Any],
    sessions: list[dict[str, Any]],
) -> None:
    condition_options = hypothesis.get("conditions", [agenda.get("next_condition", "待定")])
    condition = agenda.get("next_condition") or condition_options[0]
    st.write(f"**本次实验条件：** {display_text(condition)}")
    if condition not in condition_options:
        st.warning("当前 agenda 条件不在假设条件列表中，请先重置 demo 数据或检查 agenda。")
    task_type = st.text_input("任务类型", value="做题")
    goal = st.text_input("本次目标", value="完成一个中等难度学习任务")

    if st.button("开始学习", type="primary"):
        session_id = next_id(sessions, "S", "session_id")
        hypothesis_id = agenda.get("current_hypothesis_id") or hypothesis["hypothesis_id"]
        running_session = RunningSession(
            session_id=session_id,
            hypothesis_id=hypothesis_id,
            condition=condition,
            task_type=task_type,
            goal=goal,
            start_time=now_text(),
        ).__dict__
        running_session["user_id"] = current_user_id()
        st.session_state.running_session = running_session
        st.session_state.agent_state["active_session_id"] = session_id
        set_app_phase("session_running")
        st.rerun()


def render_end_session_form() -> None:
    running = st.session_state.running_session
    if not running:
        st.warning("没有正在进行的 session。")
        return

        st.success(f"学习进行中：{running['session_id']}，开始于 {running['start_time']}")
    with st.form("end_session_form", clear_on_submit=False):
        st.markdown("**结束学习并记录结果**")
        completion_rate = st.slider("自我评价（%）", min_value=0, max_value=100, value=80, step=5)
        focus_rating = st.slider("专注度自评", min_value=1, max_value=7, value=5)
        interruption_count = st.number_input("中断次数（可选）", min_value=0, value=0, step=1)
        selected_distractions = st.multiselect(
            "分心来源（可选）",
            ["手机", "环境噪音", "疲劳", "任务太难", "聊天消息", "想做别的事"],
        )
        distraction_text = st.text_input("其他分心来源（逗号分隔，可选）", value="")
        difficulty = st.selectbox("任务难度", ["低", "中", "高"], index=1)
        outcome_metric_type = st.text_input("成果指标类型", value="完成题数")
        outcome_metric_value = st.number_input("成果数量", min_value=0, value=0, step=1)
        submitted = st.form_submit_button("结束学习，进入成果确认")

    if not submitted:
        return

    end_time = now_text()
    start_time = datetime.strptime(running["start_time"], "%Y-%m-%d %H:%M:%S")
    duration = max(1, round((datetime.now() - start_time).total_seconds() / 60))
    context = experiment_context()
    st.session_state.pending_session_record = {
        "session_id": running["session_id"],
        "participant_id": context["participant_id"],
        "experiment_order": context["experiment_order"],
        "mode": "n1learn",
        "hypothesis_id": running["hypothesis_id"],
        "task_type": running["task_type"],
        "condition": running["condition"],
        "goal": running["goal"],
        "start_time": running["start_time"],
        "end_time": end_time,
        "duration": duration,
        "completion_rate": completion_rate,
        "focus_rating": focus_rating,
        "interruption_count": int(interruption_count),
        "distraction_tags": merge_tags(selected_distractions, distraction_text),
        "difficulty": difficulty,
        "outcome_metric_type": outcome_metric_type,
        "outcome_metric_value": int(outcome_metric_value),
        "confounder_tags": merge_tags(
            selected_distractions,
            f"{distraction_text}",
        ),
        "artifact_id": None,
    }
    st.session_state.pending_hypothesis_id = running["hypothesis_id"]
    st.session_state.running_session = None
    set_app_phase("session_finished")
    st.rerun()


def render_artifact_confirmation_form(data: dict[str, Any], hypothesis: dict[str, Any]) -> None:
    pending = st.session_state.pending_session_record
    if not pending:
        st.warning("没有待确认的 session 记录。")
        return

    set_app_phase("artifact_analysis")
    st.write(
        f"Session 已结束：{pending['session_id']}，"
        f"自我评价 {pending['completion_rate']}%，成果数量 {pending['outcome_metric_value']}。"
    )

    with st.form("artifact_confirmation_form", clear_on_submit=False):
        uploaded_file = st.file_uploader(
            "上传学习成果图片（可跳过）",
            type=["png", "jpg", "jpeg", "webp"],
        )
        completed_items = st.number_input(
            "确认实际完成的可计数成果",
            min_value=0,
            value=int(pending.get("outcome_metric_value") or 0),
            step=1,
        )
        is_main_artifact = st.checkbox("这张图是本次主要成果图片（仅辅助分析）", value=True)
        submitted = st.form_submit_button("确认成果并生成复盘")

    if not submitted:
        return

    render_loading_overlay("正在分析成果并更新证据")
    session_record = dict(pending)
    context = experiment_context()
    session_record["participant_id"] = context["participant_id"]
    session_record["experiment_order"] = context["experiment_order"]
    session_record["mode"] = "n1learn"
    artifact_id = None
    if uploaded_file is not None:
        artifact_id = next_id(data["artifacts"], "A", "artifact_id")
        user_id = data["user_id"]
        image_path = save_uploaded_file(uploaded_file, artifact_id, user_id)
        vlm_output = analyze_artifact_image(image_path)
        analysis_source = vlm_output.pop("_analysis_source", "mock_fallback")
        artifact = {
            "artifact_id": artifact_id,
            "session_id": session_record["session_id"],
            "image_path": image_path,
            "vlm_output": vlm_output,
            "analysis_source": analysis_source,
            "user_confirmed_metrics": {
                "completed_items": int(completed_items),
                "is_main_artifact": is_main_artifact,
            },
            "created_at": now_text(),
        }
        data["artifacts"] = append_user_json_item(user_id, "artifacts.json", artifact)
        session_record["artifact_id"] = artifact_id

    data["sessions"] = append_user_json_item(data["user_id"], "sessions.json", session_record)
    process_evidence_reflection_and_agenda(data, hypothesis, session_record)
    st.session_state.pending_session_record = None
    st.session_state.pending_hypothesis_id = None
    st.session_state.agent_state["active_session_id"] = None
    st.rerun()


def process_evidence_reflection_and_agenda(
    data: dict[str, Any],
    hypothesis: dict[str, Any],
    session_record: dict[str, Any],
) -> None:
    set_app_phase("evidence_update")
    evidence = evaluate_evidence(
        hypothesis,
        data["sessions"],
        data["artifacts"],
        current_session_id=session_record["session_id"],
    )
    evidence_states = upsert_evidence_state(data["evidence_states"], evidence)
    user_id = data["user_id"]
    data["evidence_states"] = evidence_states
    save_user_json(user_id, "evidence_states.json", evidence_states)

    set_app_phase("reflection_generation")
    agenda = attach_agenda_user(build_next_agenda(data["hypotheses"], data["sessions"]), user_id)
    data["agenda"] = agenda
    profile = build_user_profile_from_history(user_id, data.get("user_profile", {}))
    data["user_profile"] = profile
    save_user_json(user_id, "user_profile.json", profile)
    latest_artifact = next(
        (
            item
            for item in reversed(data["artifacts"])
            if item.get("artifact_id") == session_record.get("artifact_id")
        ),
        None,
    )
    reflection_result = generate_reflection_text(
        hypothesis,
        data["sessions"],
        evidence,
        agenda,
        latest_artifact,
        longitudinal_context=build_longitudinal_context_for_reflection(
            user_id,
            hypothesis.get("hypothesis_id", ""),
        ),
    )
    reflection = reflection_result["text"]

    set_app_phase("strategy_update")
    strategy_item = next_strategy_item(data["strategy_timeline"], hypothesis, evidence)
    strategy_item["reflection"] = reflection
    strategy_item["reflection_source"] = reflection_result.get("analysis_source", "template_fallback")
    data["strategy_timeline"].append(strategy_item)
    save_user_json(user_id, "strategy_timeline.json", data["strategy_timeline"])

    set_app_phase("next_agenda_assignment")
    save_user_json(user_id, "agent_agenda.json", agenda)

    st.session_state.last_reflection = reflection
    st.session_state.last_text_source = reflection_result.get("analysis_source", "template_fallback")
    st.session_state.messages.append({"role": "assistant", "content": reflection})
    st.session_state.notice = "Session 已写入 JSON，证据状态、复盘和 Strategy Timeline 已更新。"
    set_app_phase("agenda_assignment")


def complete_current_experiment(data: dict[str, Any], hypothesis: dict[str, Any]) -> None:
    evidence = evidence_for_hypothesis(data, hypothesis.get("hypothesis_id"))
    if evidence is None:
        evidence = evaluate_evidence(hypothesis, data["sessions"], data["artifacts"])
        data["evidence_states"] = upsert_evidence_state(data["evidence_states"], evidence)
        save_user_json(data["user_id"], "evidence_states.json", data["evidence_states"])

    for item in data["hypotheses"]:
        if item.get("hypothesis_id") == hypothesis.get("hypothesis_id"):
            item["status"] = "completed"
            item["evidence_state"] = "completed"
            item["completed_at"] = now_text()
            break

    strategy_item = next_strategy_item(data["strategy_timeline"], hypothesis, evidence)
    data["strategy_timeline"].append(strategy_item)
    save_user_json(data["user_id"], "hypothesis_queue.json", data["hypotheses"])
    save_user_json(data["user_id"], "strategy_timeline.json", data["strategy_timeline"])
    save_user_json(
        data["user_id"],
        "agent_agenda.json",
        empty_agenda(data["user_id"], "当前实验已完成，等待选择下一个 pending 实验。"),
    )
    set_app_phase("agenda_assignment")
    st.session_state.notice = "当前实验已标记为 completed，并追加了一条 Strategy Timeline。"
    if any(item.get("status") == "pending" for item in data["hypotheses"]):
        st.session_state.notice += " 左侧可以选择下一个 pending 实验设为当前实验。"
    st.rerun()


def mark_current_experiment_inconclusive(data: dict[str, Any], hypothesis: dict[str, Any]) -> None:
    for item in data["hypotheses"]:
        if item.get("hypothesis_id") == hypothesis.get("hypothesis_id"):
            item["status"] = "inconclusive"
            item["evidence_state"] = "inconclusive"
            item["paused_at"] = now_text()
            break

    save_user_json(data["user_id"], "hypothesis_queue.json", data["hypotheses"])
    save_user_json(
        data["user_id"],
        "agent_agenda.json",
        empty_agenda(data["user_id"], "当前实验已标记为证据不足，等待选择下一个 pending 实验。"),
    )
    set_app_phase("agenda_assignment")
    st.session_state.notice = "当前实验已标记为 inconclusive。"
    if any(item.get("status") == "pending" for item in data["hypotheses"]):
        st.session_state.notice += " 左侧可以选择下一个 pending 实验设为当前实验。"
    st.rerun()


def render_lifecycle_controls(data: dict[str, Any]):
    def _render(hypothesis: dict[str, Any], progress: dict[str, Any]) -> None:
        if progress.get("total_sessions", 0) < 1:
            return

        suggested_action = progress.get("suggested_action")
        cols = st.columns(2)
        complete_disabled = suggested_action != "complete_experiment"
        inconclusive_disabled = suggested_action not in {"mark_inconclusive", "continue_collecting"}
        hypothesis_id = hypothesis.get("hypothesis_id", "unknown")
        confirm_complete = cols[0].checkbox(
            "确认完成",
            value=False,
            disabled=complete_disabled,
            key=f"confirm_complete_{hypothesis_id}",
        )
        confirm_inconclusive = cols[1].checkbox(
            "确认暂停",
            value=False,
            disabled=inconclusive_disabled,
            key=f"confirm_inconclusive_{hypothesis_id}",
        )
        if cols[0].button(
            "完成当前实验",
            disabled=complete_disabled or not confirm_complete,
            key=f"complete_experiment_{hypothesis_id}",
        ):
            complete_current_experiment(data, hypothesis)
        if cols[1].button(
            "标记为证据不足并暂停",
            disabled=inconclusive_disabled or not confirm_inconclusive,
            key=f"mark_inconclusive_{hypothesis_id}",
        ):
            mark_current_experiment_inconclusive(data, hypothesis)

    return _render


def render_n1learn_mode(data: dict[str, Any]) -> None:
    st.title("N1Learn")
    st.caption("对话驱动的长期学习实验 agent｜Streamlit MVP")
    if st.session_state.notice:
        st.success(st.session_state.notice)
        st.session_state.notice = ""

    active_hypothesis = find_active_hypothesis_without_mutation(data["hypotheses"])
    selected_id = selected_hypothesis_id(data)
    selected_evidence = evidence_for_hypothesis(data, selected_id)
    active_progress = (
        get_experiment_progress(active_hypothesis, data["sessions"], evidence_for_hypothesis(data, active_hypothesis.get("hypothesis_id")))
        if active_hypothesis
        else None
    )

    render_progress_steps(data)
    render_session_card(
        data,
        render_start_session_form,
        render_end_session_form,
        render_artifact_confirmation_form,
        active_progress,
        render_lifecycle_controls(data),
    )
    render_longitudinal_evidence_panel(
        active_hypothesis,
        data["sessions"],
        evidence_for_hypothesis(
            data,
            active_hypothesis.get("hypothesis_id") if active_hypothesis else None,
        ),
    )

    with st.expander("证据复盘", expanded=True):
        render_recent_reflection(data)

    if not active_hypothesis or st.session_state.pending_candidate_experiments:
        render_chat(data)
        render_candidate_experiment_cards(data)
    else:
        with st.expander("对话 Agent / 输入新的学习困惑", expanded=False):
            render_chat(data)

    with st.expander("VLM 澄清分析", expanded=False):
        render_clarification_panel()

    with st.expander("Hypothesis Queue 详情", expanded=False):
        render_hypothesis_queue(data)

    with st.expander("Evidence State 详情", expanded=False):
        if selected_id:
            st.caption(f"当前查看：{selected_id}")
        render_evidence_card(data, selected_id)
        if selected_id:
            selected_hypothesis = next(
                (item for item in data["hypotheses"] if item.get("hypothesis_id") == selected_id),
                None,
            )
            if selected_hypothesis:
                progress = get_experiment_progress(selected_hypothesis, data["sessions"], selected_evidence)
                st.write("**实验进度**")
                st.info(progress["reason"])

    with st.expander("为什么安排下一轮任务", expanded=False):
        render_agenda_reason_card(data)

    with st.expander("长期记忆摘要", expanded=False):
        render_longitudinal_memory_card(data["user_id"])

    with st.expander("Strategy Timeline", expanded=False):
        render_strategy_timeline(data)

    with st.expander("历史 session", expanded=False):
        render_session_history(data, selected_id)

    with st.expander("Demo 说明", expanded=False):
        render_demo_explainer()

    with st.expander("导出和调试信息", expanded=False):
        st.caption(f"user_id：{data['user_id']}")
        st.caption(f"selected_hypothesis_id：{selected_id or '未选择'}")
        st.caption(f"active_hypothesis_id：{active_hypothesis.get('hypothesis_id') if active_hypothesis else '无'}")
        st.caption("导出按钮位于 sidebar；导出文件会写入 outputs/。")

    with st.expander("体验后问卷", expanded=False):
        render_feedback_form("N1Learn")
