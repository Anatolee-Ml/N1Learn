from __future__ import annotations

from typing import Any

import streamlit as st

from display_labels import display_text
from model_client import (
    fallback_baseline_learning_advice,
    fallback_baseline_session_summary,
    stream_baseline_learning_advice,
    stream_baseline_session_summary,
)
from storage import append_json_item, next_id, now_text
from ui_feedback import experiment_context, render_feedback_form


def render_baseline_mode(data: dict[str, Any]) -> None:
    _ensure_baseline_state()
    st.title("Baseline Chatbot")
    st.caption(
        "普通 AI 学习建议助手：基于当前困惑给出一次性建议和一次性总结，"
        "不维护 hypothesis、agenda、evidence 或 strategy timeline。"
    )

    render_baseline_advice_panel()
    render_baseline_record_form(data)
    render_baseline_history(data["baseline_sessions"], experiment_context()["participant_id"])
    render_feedback_form("Baseline")


def _ensure_baseline_state() -> None:
    st.session_state.setdefault("baseline_problem_text", "")
    st.session_state.setdefault("baseline_advice_result", None)
    st.session_state.setdefault("baseline_latest_summary", None)


def render_streaming_baseline_text(
    status_label: str,
    stream_factory: Any,
    fallback_result: dict[str, str],
    real_source: str,
) -> dict[str, str]:
    output_box = st.empty()
    chunks: list[str] = []
    try:
        with st.status(status_label, expanded=False):
            def generator():
                for chunk in stream_factory():
                    chunks.append(chunk)
                    yield chunk

            with output_box.container():
                rendered = st.write_stream(generator)
        text = "".join(chunks).strip() or str(rendered or "").strip()
        if not text:
            raise ValueError("empty streamed response")
        if looks_like_mojibake(text):
            raise ValueError("streamed response looks like mojibake")
        st.caption(f"来源：{real_source}")
        return {"text": text, "analysis_source": real_source}
    except Exception as exc:
        result = dict(fallback_result)
        result["fallback_reason"] = str(exc)
        output_box.info(display_text(result.get("text", "")))
        st.caption(f"来源：{result.get('analysis_source', 'template_fallback')}")
        return result


def render_baseline_advice_panel() -> None:
    with st.container(border=True):
        st.subheader("一次性 AI 学习建议")
        rendered_inline = False
        with st.form("baseline_advice_form", clear_on_submit=False):
            user_text = st.text_area(
                "学习困惑",
                value=st.session_state.baseline_problem_text,
                placeholder="例如：我写报告总是拖延，不知道怎么开始。",
                height=110,
            )
            submitted = st.form_submit_button("生成一次性建议", type="primary")

        if submitted:
            cleaned = user_text.strip()
            if not cleaned:
                st.warning("请先输入一个学习困惑。")
            else:
                st.session_state.baseline_problem_text = cleaned
                st.session_state.baseline_advice_result = render_streaming_baseline_text(
                    "正在生成一次性学习建议",
                    lambda: stream_baseline_learning_advice(cleaned),
                    fallback_baseline_learning_advice(cleaned),
                    "real_vlm_text_stream",
                )
                st.session_state.baseline_latest_summary = None
                rendered_inline = True

        advice = st.session_state.get("baseline_advice_result")
        if advice and not rendered_inline:
            st.info(display_text(advice.get("text", "")))
            st.caption(f"建议来源：{advice.get('analysis_source', 'template_fallback')}")
        elif not advice:
            st.info("输入学习困惑后，Baseline Chatbot 会给出一次性学习建议。")


def render_baseline_record_form(data: dict[str, Any]) -> None:
    advice = st.session_state.get("baseline_advice_result")
    if not advice:
        return

    summary_rendered_inline = False
    with st.container(border=True):
        st.subheader("本次学习记录")
        with st.form("baseline_record_form", clear_on_submit=False):
            task = st.text_input("本次学习任务", value="")
            task_type = st.text_input("任务类型", value="写作")
            duration = st.number_input("学习时长（分钟，可选）", min_value=0, value=30, step=5)
            completion_rate = st.slider("自我评价 / 完成情况（0-100）", 0, 100, 80, step=5)
            focus_rating = st.slider("专注度自评", 1, 7, 5)
            difficulty = st.selectbox("任务难度", ["低", "中", "高"], index=1)
            outcome_metric_value = st.number_input("成果数量", min_value=0, value=0, step=1)
            influence_text = st.text_input(
                "影响因素（逗号分隔，可选）",
                value="",
                placeholder="例如：手机、环境噪音、疲劳、任务太难",
            )
            note = st.text_area("备注", placeholder="记录这次学习中最明显的困难或观察。")
            submitted = st.form_submit_button("保存记录并生成一次性总结", type="primary")

        if submitted:
            context = experiment_context()
            user_problem = st.session_state.get("baseline_problem_text", "")
            advice_text = advice.get("text", "")
            record = {
                "session_id": next_id(data["baseline_sessions"], "B", "session_id"),
                "participant_id": context["participant_id"],
                "experiment_order": context["experiment_order"],
                "mode": "baseline",
                "baseline_problem": user_problem,
                "ai_advice": advice_text,
                "advice_source": advice.get("analysis_source", "template_fallback"),
                "task": task.strip() or task_type.strip() or "未命名学习任务",
                "task_type": task_type.strip() or "未记录",
                "duration": int(duration),
                "completion_rate": int(completion_rate),
                "focus_rating": int(focus_rating),
                "difficulty": difficulty,
                "outcome_metric_value": int(outcome_metric_value),
                "influence_factors": parse_baseline_factors(influence_text),
                "note": note,
                "created_at": now_text(),
            }

            summary = render_streaming_baseline_text(
                "正在生成一次性总结",
                lambda: stream_baseline_session_summary(user_problem, advice_text, record),
                fallback_baseline_session_summary(user_problem, record),
                "real_vlm_text_stream",
            )
            record["one_shot_summary"] = summary.get("text", "")
            record["summary_source"] = summary.get("analysis_source", "template_fallback")
            record["end_time"] = now_text()
            data["baseline_sessions"] = append_json_item("baseline_sessions.json", record)
            st.session_state.baseline_latest_summary = summary
            summary_rendered_inline = True
            st.success("Baseline Chatbot 记录已保存。")

    latest_summary = st.session_state.get("baseline_latest_summary")
    if latest_summary and not summary_rendered_inline:
        st.info(display_text(latest_summary.get("text", "")))
        st.caption(f"总结来源：{latest_summary.get('analysis_source', 'template_fallback')}")


def parse_baseline_factors(raw: str) -> list[str]:
    return [part.strip() for part in raw.replace("，", ",").split(",") if part.strip()]


def looks_like_mojibake(text: str) -> bool:
    markers = ("Ã", "Â", "æ", "ç", "å", "è", "é", "ä", "�")
    marker_count = sum(text.count(marker) for marker in markers)
    return marker_count >= 8


def render_baseline_history(sessions: list[dict[str, Any]], participant_id: str) -> None:
    st.subheader("Baseline 历史记录")
    current_sessions = [
        item for item in sessions if item.get("participant_id") == participant_id
    ]
    if not current_sessions:
        st.info("暂无当前 participant_id 的 Baseline 记录。")
        return

    st.caption(f"仅显示当前 participant_id={participant_id} 的 Baseline 记录。")
    for item in reversed(current_sessions[-8:]):
        with st.container(border=True):
            st.markdown(f"**{item.get('session_id')} | {display_text(item.get('task', ''))}**")
            st.write(
                f"任务类型 {display_text(item.get('task_type', '未记录'))}，"
                f"难度 {display_text(item.get('difficulty', '未记录'))}，"
                f"自我评价 {item.get('completion_rate', 0)}%，"
                f"专注度 {item.get('focus_rating', 0)}/7，"
                f"成果数量 {item.get('outcome_metric_value', 0)}"
            )
            factors = item.get("influence_factors") or []
            if factors:
                st.caption("影响因素：" + "、".join(display_text(value) for value in factors))
            if item.get("one_shot_summary"):
                st.info(display_text(item["one_shot_summary"]))
                st.caption(f"总结来源：{item.get('summary_source', 'template_fallback')}")
            elif item.get("note"):
                st.caption(display_text(item["note"]))
            st.caption(item.get("end_time") or item.get("created_at", ""))
