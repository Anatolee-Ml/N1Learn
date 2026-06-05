from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
from pathlib import Path
from typing import Any, Iterator

from display_labels import display_data, display_text
from prompts import (
    ARTIFACT_ANALYSIS_PROMPT,
    BASELINE_ADVICE_PROMPT,
    BASELINE_SUMMARY_PROMPT,
    EXPERIMENT_PLAN_JSON_PROMPT,
    HYPOTHESIS_CANDIDATES_JSON_PROMPT,
    PROBLEM_CLARIFICATION_JSON_PROMPT,
    REFLECTION_TEXT_PROMPT,
)

try:
    import requests
except ImportError:  # pragma: no cover - runtime fallback handles this.
    requests = None


REQUIRED_ARTIFACT_FIELDS = [
    "artifact_type",
    "estimated_completed_items",
    "correction_traces",
    "structure_notes",
    "uncertainty",
    "confirm_questions",
]

SAFE_LEARNING_KEYWORDS = [
    "学习",
    "任务",
    "准备",
    "预热",
    "拆分",
    "提纲",
    "复习",
    "回忆",
    "重读",
    "扫读",
    "精读",
    "笔记",
    "做题",
    "背单词",
    "写作",
    "报告",
    "手机",
    "环境",
    "桌面",
    "安静",
    "计时",
    "计划",
    "清单",
]

HEALTH_LIFESTYLE_KEYWORDS = [
    "睡眠",
    "熬夜",
    "早睡",
    "早起",
    "作息",
    "运动",
    "咖啡",
    "咖啡因",
    "茶",
    "饮食",
    "营养",
    "吃饭",
    "身体",
    "不舒服",
    "疲劳",
    "生病",
    "头疼",
    "药",
    "治疗",
    "情绪",
    "焦虑",
    "抑郁",
]

HIGH_RISK_KEYWORDS = [
    "药",
    "药物",
    "治疗",
    "诊断",
    "停药",
    "咖啡因剂量",
    "节食",
    "断食",
    "熬夜",
    "睡眠剥夺",
    "大幅改变作息",
]

BACKGROUND_FACTOR_KEYWORDS = [
    "时段",
    "早晨",
    "早上",
    "上午",
    "晚上",
    "晚间",
    "天气",
    "光线",
    "照明",
    "温度",
    "课程难度",
    "考试压力",
]


def call_local_vlm_text(
    prompt: str,
    expect_json: bool = False,
    max_tokens: int | None = None,
) -> Any:
    content = _post_chat_completion(
        [{"role": "user", "content": prompt}],
        max_tokens=max_tokens or int(os.getenv("N1LEARN_VLM_TEXT_MAX_TOKENS", "1200")),
    )
    if not content.strip():
        raise ValueError("local VLM returned empty text")
    if expect_json:
        return _parse_json_value(content)
    return content.strip()


def call_local_vlm_text_stream(prompt: str, max_tokens: int = 700) -> Iterator[str]:
    yielded = False
    for chunk in _post_chat_completion_stream(
        [{"role": "user", "content": prompt}],
        max_tokens=max_tokens,
    ):
        if chunk:
            yielded = True
            yield chunk
    if not yielded:
        raise ValueError("local VLM stream returned empty text")


def generate_baseline_learning_advice(user_text: str) -> dict[str, str]:
    prompt = BASELINE_ADVICE_PROMPT.format(user_text=user_text)
    try:
        text = _remove_forbidden_claims(
            call_local_vlm_text(prompt, expect_json=False, max_tokens=650)
        )
        if not text:
            raise ValueError("empty baseline advice")
        return {"text": text, "analysis_source": "real_vlm_text"}
    except Exception as exc:
        fallback = fallback_baseline_learning_advice(user_text)
        fallback["fallback_reason"] = str(exc)
        return fallback


def stream_baseline_learning_advice(user_text: str) -> Iterator[str]:
    prompt = BASELINE_ADVICE_PROMPT.format(user_text=user_text)
    yield from call_local_vlm_text_stream(prompt, max_tokens=650)


def fallback_baseline_learning_advice(user_text: str) -> dict[str, str]:
    return {
        "text": _fallback_baseline_learning_advice(user_text),
        "analysis_source": "template_fallback",
    }


def generate_baseline_session_summary(
    user_text: str,
    advice_text: str,
    session_record: dict[str, Any],
) -> dict[str, str]:
    prompt = BASELINE_SUMMARY_PROMPT.format(
        user_text=user_text,
        advice_text=advice_text,
        session_record=json.dumps(display_data(session_record), ensure_ascii=False),
    )
    try:
        text = _remove_forbidden_claims(
            call_local_vlm_text(prompt, expect_json=False, max_tokens=550)
        )
        if not text:
            raise ValueError("empty baseline summary")
        return {"text": text, "analysis_source": "real_vlm_text"}
    except Exception as exc:
        fallback = fallback_baseline_session_summary(user_text, session_record)
        fallback["fallback_reason"] = str(exc)
        return fallback


def stream_baseline_session_summary(
    user_text: str,
    advice_text: str,
    session_record: dict[str, Any],
) -> Iterator[str]:
    prompt = BASELINE_SUMMARY_PROMPT.format(
        user_text=user_text,
        advice_text=advice_text,
        session_record=json.dumps(display_data(session_record), ensure_ascii=False),
    )
    yield from call_local_vlm_text_stream(prompt, max_tokens=550)


def fallback_baseline_session_summary(
    user_text: str,
    session_record: dict[str, Any],
) -> dict[str, str]:
    return {
        "text": _fallback_baseline_session_summary(user_text, session_record),
        "analysis_source": "template_fallback",
    }


def generate_problem_clarification(
    user_text: str,
    existing_hypotheses: list[dict[str, Any]],
    longitudinal_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    prompt = PROBLEM_CLARIFICATION_JSON_PROMPT.format(
        user_text=user_text,
        existing_hypotheses=_compact_hypotheses(existing_hypotheses),
        longitudinal_context=_compact_longitudinal_context(longitudinal_context),
    )
    try:
        data = call_local_vlm_text(prompt, expect_json=True)
        if not isinstance(data, dict):
            raise ValueError("problem clarification JSON is not an object")
        return {
            "problem_summary": str(data.get("problem_summary") or user_text),
            "possible_factors": _string_list(data.get("possible_factors")),
            "priority_focus": str(data.get("priority_focus") or "先选择一个低成本、可对照的因素"),
            "follow_up_questions": _string_list(data.get("follow_up_questions"))[:4],
            "next_step": str(data.get("next_step") or "进入本轮 session 调度"),
            "analysis_source": "real_vlm_text",
        }
    except Exception as exc:
        fallback = _fallback_problem_clarification(user_text)
        fallback["analysis_source"] = "template_fallback"
        fallback["fallback_reason"] = str(exc)
        return fallback


def generate_hypothesis_candidates(
    user_text: str,
    existing_hypotheses: list[dict[str, Any]],
    longitudinal_context: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    prompt = HYPOTHESIS_CANDIDATES_JSON_PROMPT.format(
        user_text=user_text,
        existing_hypotheses=_compact_hypotheses(existing_hypotheses),
        longitudinal_context=_compact_longitudinal_context(longitudinal_context),
    )
    try:
        data = call_local_vlm_text(prompt, expect_json=True)
        candidates = data.get("hypotheses") if isinstance(data, dict) else data
        if not isinstance(candidates, list):
            raise ValueError("hypothesis candidate JSON has no hypothesis list")
        normalized = _normalize_hypothesis_candidates(candidates, existing_hypotheses)
        if not normalized:
            raise ValueError("local VLM produced no new hypothesis")
        return normalized
    except Exception:
        return _fallback_hypothesis_candidates(user_text, existing_hypotheses)


def validate_and_normalize_hypothesis_candidates(
    candidates: list[dict[str, Any]],
    user_text: str,
) -> list[dict[str, Any]]:
    normalized = []
    shared_confounders = _infer_confounders_from_text(user_text)
    shared_questions = _infer_clarification_questions(user_text)

    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        item = _gate_candidate(candidate, user_text, shared_confounders, shared_questions)
        if item:
            normalized.append(item)

    if not any(_passes_hypothesis_gate(item) for item in normalized):
        normalized.insert(
            0,
            _learning_internal_alternative_candidate(
                user_text,
                normalized,
                shared_confounders,
                shared_questions,
            ),
        )

    return normalized


def generate_experiment_plan(
    user_text: str,
    selected_hypothesis: dict[str, Any],
) -> dict[str, Any]:
    prompt = EXPERIMENT_PLAN_JSON_PROMPT.format(
        user_text=user_text,
        selected_hypothesis=json.dumps(selected_hypothesis, ensure_ascii=False),
    )
    try:
        data = call_local_vlm_text(prompt, expect_json=True)
        if not isinstance(data, dict):
            raise ValueError("experiment plan JSON is not an object")
        data["analysis_source"] = "real_vlm_text"
        return data
    except Exception as exc:
        return {
            "hypothesis": selected_hypothesis.get("text", ""),
            "conditions": selected_hypothesis.get("conditions", []),
            "target_metrics": selected_hypothesis.get("target_metrics", []),
            "confounders": ["任务难度", "任务类型", "睡眠状态", "环境干扰"],
            "next_step": "按 scheduler 安排的下一轮条件执行，并记录可比较指标。",
            "analysis_source": "template_fallback",
            "fallback_reason": str(exc),
        }


def generate_reflection_text(
    hypothesis: dict[str, Any],
    sessions: list[dict[str, Any]],
    evidence_state: dict[str, Any],
    agenda: dict[str, Any],
    latest_artifact: dict[str, Any] | None,
    longitudinal_context: dict[str, Any] | None = None,
) -> dict[str, str]:
    recent_sessions = sessions[-10:]
    prompt = REFLECTION_TEXT_PROMPT.format(
        hypothesis=json.dumps(hypothesis, ensure_ascii=False),
        recent_sessions=json.dumps(recent_sessions, ensure_ascii=False),
        evidence_state=json.dumps(evidence_state, ensure_ascii=False),
        agenda=json.dumps(agenda, ensure_ascii=False),
        latest_artifact=json.dumps(latest_artifact or {}, ensure_ascii=False),
        longitudinal_context=_compact_longitudinal_context(longitudinal_context),
    )
    try:
        text = call_local_vlm_text(prompt, expect_json=False)
        text = _remove_forbidden_claims(text)
        if not text:
            raise ValueError("empty reflection text")
        return {"text": text, "analysis_source": "real_vlm_text"}
    except Exception as exc:
        return {
            "text": _fallback_reflection_text(hypothesis, recent_sessions, evidence_state, agenda),
            "analysis_source": "template_fallback",
            "fallback_reason": str(exc),
        }


def analyze_artifact_image(image_path: str) -> dict[str, Any]:
    try:
        result = _call_local_vlm_image(image_path)
        if not _has_raw_artifact_signal(result):
            raise ValueError("VLM returned empty artifact analysis")
        normalized = _normalize_artifact_output(result)
        normalized["_analysis_source"] = "real_vlm_image"
        return normalized
    except Exception as exc:
        fallback = analyze_artifact_mock(Path(image_path).name)
        fallback["uncertainty"] = f"{fallback['uncertainty']}；真实 VLM 回退原因：{exc}"
        fallback["_analysis_source"] = "mock_fallback"
        return fallback


def analyze_artifact_mock(file_name: str) -> dict[str, Any]:
    return {
        "artifact_type": "学习成果图片",
        "estimated_completed_items": "mock：需要用户确认成果数量",
        "correction_traces": "mock：暂不真实识别订正痕迹",
        "structure_notes": "mock：图片已上传，后续可替换为 VLM 分析",
        "uncertainty": f"当前未调用真实 VLM，文件名为 {file_name}",
        "confirm_questions": [
            "这张图是否是本次主要学习成果？",
            "本次实际完成了多少个可计数成果？",
        ],
    }


def _post_chat_completion(messages: list[dict[str, Any]], max_tokens: int) -> str:
    if requests is None:
        raise RuntimeError("requests is not installed")

    payload = _chat_payload(messages, max_tokens)
    timeout = float(os.getenv("N1LEARN_VLM_TIMEOUT", "120"))
    response = requests.post(_vlm_endpoint(), json=payload, timeout=timeout)
    response.raise_for_status()
    return _extract_chat_content(response.json())


def _post_chat_completion_stream(
    messages: list[dict[str, Any]],
    max_tokens: int,
) -> Iterator[str]:
    if requests is None:
        raise RuntimeError("requests is not installed")

    payload = _chat_payload(messages, max_tokens)
    payload["stream"] = True
    timeout = float(os.getenv("N1LEARN_VLM_TIMEOUT", "120"))
    response = requests.post(
        _vlm_endpoint(),
        json=payload,
        timeout=timeout,
        stream=True,
    )
    response.raise_for_status()
    response.encoding = "utf-8"
    for raw_line in response.iter_lines(decode_unicode=False):
        if not raw_line:
            continue
        if isinstance(raw_line, bytes):
            line = raw_line.decode("utf-8", errors="replace").strip()
        else:
            line = str(raw_line).strip()
        if line.startswith("data:"):
            line = line.removeprefix("data:").strip()
        if line == "[DONE]":
            break
        try:
            chunk_data = json.loads(line)
        except json.JSONDecodeError:
            continue
        chunk = _extract_chat_delta_content(chunk_data)
        if chunk:
            yield chunk


def _chat_payload(messages: list[dict[str, Any]], max_tokens: int) -> dict[str, Any]:
    return {
        "model": os.getenv("N1LEARN_VLM_MODEL", "Qwen3VL-8B-Instruct"),
        "messages": messages,
        "temperature": float(os.getenv("N1LEARN_VLM_TEMPERATURE", "0.1")),
        "max_tokens": min(max_tokens, 2048),
    }


def _call_local_vlm_image(image_path: str) -> dict[str, Any]:
    path = _resolve_image_path(image_path)
    image_url = _image_data_url(path)
    content = _post_chat_completion(
        [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": ARTIFACT_ANALYSIS_PROMPT},
                    {"type": "image_url", "image_url": {"url": image_url}},
                ],
            }
        ],
        max_tokens=int(os.getenv("N1LEARN_VLM_IMAGE_MAX_TOKENS", "700")),
    )
    if not content.strip():
        raise ValueError("VLM response content is empty")
    parsed = _parse_json_value(content)
    if not isinstance(parsed, dict):
        raise ValueError("VLM image JSON output is not an object")
    return parsed


def _vlm_endpoint() -> str:
    full_url = os.getenv("N1LEARN_VLM_URL", "").strip()
    if full_url:
        return full_url
    base_url = os.getenv("N1LEARN_VLM_BASE_URL", "http://127.0.0.1:8080").rstrip("/")
    return f"{base_url}/v1/chat/completions"


def _resolve_image_path(image_path: str) -> Path:
    path = Path(image_path)
    if not path.is_absolute():
        path = Path(__file__).resolve().parent / path
    if not path.exists():
        raise FileNotFoundError(f"image not found: {path}")
    return path


def _image_data_url(path: Path) -> str:
    mime_type = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def _extract_chat_content(response_data: dict[str, Any]) -> str:
    choices = response_data.get("choices") or []
    if not choices:
        raise ValueError("VLM response has no choices")
    message = choices[0].get("message", {})
    content = message.get("content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                parts.append(str(item.get("text", "")))
            else:
                parts.append(str(item))
        return "\n".join(part for part in parts if part)
    return str(content)


def _extract_chat_delta_content(response_data: dict[str, Any]) -> str:
    choices = response_data.get("choices") or []
    if not choices:
        return ""
    delta = choices[0].get("delta") or choices[0].get("message") or {}
    content = delta.get("content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                parts.append(str(item.get("text", "")))
            else:
                parts.append(str(item))
        return "".join(parts)
    return str(content) if content else ""


def _parse_json_value(text: str) -> Any:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start_positions = [pos for pos in [cleaned.find("{"), cleaned.find("[")] if pos != -1]
        if not start_positions:
            raise
        start = min(start_positions)
        end = max(cleaned.rfind("}"), cleaned.rfind("]"))
        if end <= start:
            raise
        return json.loads(cleaned[start : end + 1])


def _normalize_artifact_output(raw: dict[str, Any]) -> dict[str, Any]:
    confirm_questions = _string_list(raw.get("confirm_questions"))
    normalized = {
        "artifact_type": str(raw.get("artifact_type") or "学习成果图片"),
        "estimated_completed_items": str(raw.get("estimated_completed_items") or "无法确定，需要用户确认"),
        "correction_traces": str(raw.get("correction_traces") or "未观察到明确订正痕迹"),
        "structure_notes": str(raw.get("structure_notes") or "未能稳定识别结构信息"),
        "uncertainty": str(raw.get("uncertainty") or "模型未说明不确定性，需要用户确认"),
        "confirm_questions": confirm_questions,
    }
    if not normalized["confirm_questions"]:
        normalized["confirm_questions"] = [
            "这张图是否是本次主要学习成果？",
            "本次实际完成了多少个可计数成果？",
        ]
    return normalized


def _has_raw_artifact_signal(output: dict[str, Any]) -> bool:
    for field in REQUIRED_ARTIFACT_FIELDS:
        value = output.get(field)
        if isinstance(value, list) and any(str(item).strip() for item in value):
            return True
        if not isinstance(value, list) and str(value or "").strip():
            return True
    return False


def _normalize_hypothesis_candidates(
    candidates: list[Any],
    existing: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    existing_texts = {str(item.get("text", "")).strip() for item in existing}
    normalized = []
    seen_texts = set(existing_texts)
    for item in candidates[:4]:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text", "")).strip()
        if not text or text in seen_texts:
            continue
        conditions = _string_list(item.get("conditions"))[:2]
        target_metrics = _string_list(item.get("target_metrics"))[:4]
        if len(conditions) < 2:
            conditions = ["当前做法", "调整做法"]
        if not target_metrics:
            target_metrics = ["自我评价", "专注度自评", "成果数量"]
        normalized.append(
            {
                "text": text,
                "conditions": conditions,
                "target_metrics": target_metrics,
                "priority_reason": str(item.get("priority_reason") or "低成本、容易形成对照"),
                "confounders_to_track": _string_list(item.get("confounders_to_track"))[:6],
                "clarification_questions": _string_list(item.get("clarification_questions"))[:4],
            }
        )
        seen_texts.add(text)
    return normalized


def _gate_candidate(
    candidate: dict[str, Any],
    user_text: str,
    shared_confounders: list[str],
    shared_questions: list[str],
) -> dict[str, Any] | None:
    text = str(candidate.get("text", "")).strip()
    if not text:
        return None

    variable_type = _classify_variable_type(candidate, user_text)
    risk_level = _risk_level(candidate, user_text)
    normalized_conditions = _normalize_candidate_conditions(candidate, user_text, variable_type)
    feasibility_score = _feasibility_score(candidate, normalized_conditions, variable_type, risk_level)
    experiment_role = _experiment_role(
        candidate,
        normalized_conditions,
        variable_type,
        risk_level,
        feasibility_score,
    )
    confounders = _unique_strings(
        _string_list(candidate.get("confounders_to_track"))
        + shared_confounders
        + _factor_confounders(candidate, variable_type)
    )
    questions = _unique_strings(
        _string_list(candidate.get("clarification_questions"))
        + shared_questions
        + _role_questions(candidate, experiment_role, variable_type)
    )
    gate_reason = _gate_reason(experiment_role, variable_type, risk_level, feasibility_score)

    return {
        "text": text,
        "conditions": normalized_conditions,
        "target_metrics": _normalize_target_metrics(candidate, variable_type),
        "priority_reason": str(candidate.get("priority_reason") or gate_reason),
        "variable_type": variable_type,
        "experiment_role": experiment_role,
        "feasibility_score": feasibility_score,
        "risk_level": risk_level,
        "normalized_conditions": normalized_conditions,
        "confounders_to_track": confounders,
        "clarification_questions": questions,
        "gate_reason": gate_reason,
    }


def _passes_hypothesis_gate(candidate: dict[str, Any]) -> bool:
    conditions = candidate.get("normalized_conditions") or candidate.get("conditions") or []
    return (
        candidate.get("experiment_role") == "intervention"
        and candidate.get("risk_level") == "low"
        and int(candidate.get("feasibility_score", 0)) >= 4
        and len(conditions) >= 2
        and _conditions_are_learning_internal(conditions)
    )


def _classify_variable_type(candidate: dict[str, Any], user_text: str) -> str:
    blob = _candidate_blob(candidate)
    if _mentions(blob, *HIGH_RISK_KEYWORDS) or _mentions(blob, *HEALTH_LIFESTYLE_KEYWORDS):
        return "health_lifestyle"
    if _mentions(blob, "任务拆分", "拆分", "小任务", "提纲", "清单", "难度", "正文"):
        return "task_design"
    if _mentions(blob, "主动回忆", "间隔复习", "复习", "重读", "扫读", "精读", "背单词", "记忆"):
        return "learning_strategy"
    if _mentions(blob, "手机", "环境", "安静", "噪音", "桌面", "学习地点", "座位"):
        return "learning_environment"
    if _mentions(blob, "预热", "准备", "启动", "开始", "计划", "计时", "番茄钟"):
        return "self_regulation"
    if _mentions(blob, *BACKGROUND_FACTOR_KEYWORDS):
        return "background_factor"
    if _mentions(user_text, "拖延", "启动", "分心", "记不住", "阅读", "写", "报告", "单词"):
        return "ambiguous"
    return "ambiguous"


def _risk_level(candidate: dict[str, Any], user_text: str) -> str:
    blob = f"{_candidate_blob(candidate)} {user_text}"
    if _mentions(blob, *HIGH_RISK_KEYWORDS):
        return "high"
    if _mentions(_candidate_blob(candidate), *HEALTH_LIFESTYLE_KEYWORDS):
        return "medium"
    return "low"


def _experiment_role(
    candidate: dict[str, Any],
    conditions: list[str],
    variable_type: str,
    risk_level: str,
    feasibility_score: int,
) -> str:
    if risk_level == "high":
        return "reject"
    if variable_type == "health_lifestyle":
        return "confounder"
    if variable_type == "background_factor":
        return "confounder"
    if variable_type == "ambiguous":
        return "clarification"
    if (
        risk_level == "low"
        and feasibility_score >= 4
        and len(conditions) >= 2
        and _conditions_are_learning_internal(conditions)
    ):
        return "intervention"
    return "clarification"


def _normalize_candidate_conditions(
    candidate: dict[str, Any],
    user_text: str,
    variable_type: str,
) -> list[str]:
    conditions = _string_list(candidate.get("normalized_conditions")) or _string_list(candidate.get("conditions"))
    conditions = conditions[:2]
    if len(conditions) < 2:
        return []
    if _conditions_include_unsafe_intervention(conditions):
        return conditions
    if _conditions_are_too_generic(conditions):
        replacement = _alternative_spec(user_text, variable_type)
        return replacement["conditions"]
    return conditions


def _normalize_target_metrics(candidate: dict[str, Any], variable_type: str) -> list[str]:
    metrics = _string_list(candidate.get("target_metrics"))[:4]
    if metrics:
        return metrics
    if variable_type == "learning_strategy":
        return ["回忆正确率", "记住数量", "遗忘感自评"]
    if variable_type == "task_design":
        return ["自我评价", "启动困难自评", "成果数量"]
    return ["自我评价", "专注度自评", "成果数量"]


def _feasibility_score(
    candidate: dict[str, Any],
    conditions: list[str],
    variable_type: str,
    risk_level: str,
) -> int:
    if risk_level == "high":
        return 1
    if variable_type in {"health_lifestyle", "background_factor"}:
        return 2
    if len(conditions) < 2:
        return 2
    if _conditions_include_unsafe_intervention(conditions):
        return 2
    if _conditions_are_too_generic(conditions):
        return 3
    if variable_type in {"learning_strategy", "learning_environment", "task_design", "self_regulation"}:
        return 5
    return 3


def _conditions_are_learning_internal(conditions: list[str]) -> bool:
    joined = " ".join(conditions)
    return _mentions(joined, *SAFE_LEARNING_KEYWORDS) and not _conditions_include_unsafe_intervention(conditions)


def _conditions_include_unsafe_intervention(conditions: list[str]) -> bool:
    joined = " ".join(conditions)
    return _mentions(joined, *(HEALTH_LIFESTYLE_KEYWORDS + HIGH_RISK_KEYWORDS))


def _conditions_are_too_generic(conditions: list[str]) -> bool:
    generic = {"当前做法", "调整做法", "原做法", "新做法", "条件a", "条件b", "方法a", "方法b"}
    normalized = {condition.strip().lower() for condition in conditions}
    return bool(normalized & generic)


def _factor_confounders(candidate: dict[str, Any], variable_type: str) -> list[str]:
    text = str(candidate.get("text", ""))
    if variable_type == "health_lifestyle":
        factors = []
        if _mentions(text, "睡眠", "熬夜", "作息", "早睡", "早起"):
            factors.append("睡眠时长/睡眠质量")
        if _mentions(text, "运动"):
            factors.append("运动后状态")
        if _mentions(text, "咖啡", "咖啡因", "茶"):
            factors.append("咖啡因摄入")
        if _mentions(text, "饮食", "营养", "吃饭"):
            factors.append("饮食状态")
        if _mentions(text, "身体", "不舒服", "疲劳", "生病", "头疼"):
            factors.append("身体不适/疲劳")
        if _mentions(text, "情绪", "焦虑", "抑郁"):
            factors.append("情绪状态")
        return factors or ["健康/生活方式背景因素"]
    if variable_type == "background_factor":
        if _mentions(text, "光线", "照明"):
            return ["光线/照明条件"]
        if _mentions(text, "时段", "早晨", "晚上"):
            return ["学习时段"]
        return ["背景环境因素"]
    return []


def _infer_confounders_from_text(user_text: str) -> list[str]:
    confounders = []
    if _mentions(user_text, "早晨", "早上", "上午", "晨间"):
        confounders.extend(["睡眠时长/睡眠质量", "运动后状态", "光线/照明条件", "身体疲劳"])
    if _mentions(user_text, "晚上", "晚间", "夜里"):
        confounders.extend(["当天疲劳程度", "睡眠压力", "环境安静程度"])
    if _mentions(user_text, "身体", "不舒服", "疲劳", "生病", "头疼"):
        confounders.extend(["身体不适/疲劳", "睡眠时长/睡眠质量"])
    if _mentions(user_text, "情绪", "焦虑", "烦", "压力"):
        confounders.append("情绪/压力状态")
    if _mentions(user_text, "咖啡", "咖啡因", "茶"):
        confounders.append("咖啡因摄入")
    if _mentions(user_text, "饮食", "饿", "吃饭"):
        confounders.append("饮食状态")
    return _unique_strings(confounders)


def _infer_clarification_questions(user_text: str) -> list[str]:
    questions = []
    if _mentions(user_text, "身体", "不舒服", "生病", "头疼"):
        questions.append("身体不适是否已经影响到正常学习安排？本轮只把它记录为背景因素。")
    if _mentions(user_text, "情绪", "焦虑", "抑郁"):
        questions.append("情绪状态是否是近期持续问题？本轮不把它作为学习方法实验条件。")
    if _mentions(user_text, "早晨", "早上", "上午", "晨间"):
        questions.append("早晨低效是否主要表现为启动困难、分心，还是任务完成少？")
    return questions


def _role_questions(candidate: dict[str, Any], role: str, variable_type: str) -> list[str]:
    if role == "intervention":
        return []
    if variable_type == "health_lifestyle":
        return ["该因素可能影响结果，但不作为本轮学习实验条件；请在 session 备注或混杂标签中记录。"]
    if role == "clarification":
        return ["这个候选还不够可控，需要进一步说明具体学习行为和可比较条件。"]
    if role == "reject":
        return ["这个候选风险较高或不适合个人学习实验，请避免作为实验条件。"]
    return []


def _gate_reason(
    experiment_role: str,
    variable_type: str,
    risk_level: str,
    feasibility_score: int,
) -> str:
    if experiment_role == "intervention":
        return "通过 gate：低风险、学习场景内、可立即执行，并且有两个可对照条件。"
    if variable_type == "health_lifestyle":
        return "降级为混杂变量：该因素属于健康或生活方式背景，不适合作为本轮学习实验条件。"
    if variable_type == "background_factor":
        return "降级为混杂变量：该因素会影响结果，但本轮优先验证可控学习行为。"
    if experiment_role == "reject":
        return "未通过 gate：风险较高或涉及健康干预，不进入学习实验。"
    return f"需要澄清：当前可行性 {feasibility_score}/5，风险等级 {risk_level}，还缺少明确学习内变量。"


def _learning_internal_alternative_candidate(
    user_text: str,
    rejected_candidates: list[dict[str, Any]],
    shared_confounders: list[str],
    shared_questions: list[str],
) -> dict[str, Any]:
    spec = _alternative_spec(user_text, "self_regulation")
    downgraded_confounders = []
    downgraded_questions = []
    for item in rejected_candidates:
        downgraded_confounders.extend(item.get("confounders_to_track", []))
        downgraded_questions.extend(item.get("clarification_questions", []))
    confounders = _unique_strings(shared_confounders + downgraded_confounders)
    questions = _unique_strings(shared_questions + downgraded_questions)
    if not confounders and _mentions(user_text, *HEALTH_LIFESTYLE_KEYWORDS):
        confounders.append("健康/生活方式背景因素")
    return {
        "text": spec["text"],
        "conditions": spec["conditions"],
        "target_metrics": spec["target_metrics"],
        "priority_reason": "当原始候选不适合直接实验时，优先选择学习场景内的低风险替代变量。",
        "variable_type": spec["variable_type"],
        "experiment_role": "intervention",
        "feasibility_score": 5,
        "risk_level": "low",
        "normalized_conditions": spec["conditions"],
        "confounders_to_track": confounders,
        "clarification_questions": questions,
        "gate_reason": "替代通过 gate：原候选作为背景因素记录，本轮只验证低风险学习行为。",
    }


def _alternative_spec(user_text: str, variable_type: str) -> dict[str, Any]:
    summary = _summarize_problem(user_text)
    if _mentions(user_text, "手机", "刷", "分心", "走神"):
        return {
            "text": "手机远离是否改善学习专注和自我评价",
            "conditions": ["手机远离学习区", "手机放在身边"],
            "target_metrics": ["自我评价", "专注度自评", "查看手机冲动次数"],
            "variable_type": "learning_environment",
        }
    if _mentions(user_text, "单词", "背", "记忆", "记不住", "复习"):
        return {
            "text": "主动回忆/间隔复习是否改善单词记忆表现",
            "conditions": ["主动回忆/间隔复习", "直接重读"],
            "target_metrics": ["回忆正确率", "记住数量", "遗忘感自评"],
            "variable_type": "learning_strategy",
        }
    if _mentions(user_text, "阅读", "论文", "文献", "看书", "读"):
        return {
            "text": "先扫读提纲是否改善阅读自我评价",
            "conditions": ["先扫读提纲再精读", "直接精读"],
            "target_metrics": ["完成页数", "关键词摘录数", "理解自评"],
            "variable_type": "learning_strategy",
        }
    if _mentions(user_text, "报告", "写作", "作文", "写"):
        return {
            "text": "先列提纲是否改善写作启动和自我评价",
            "conditions": ["先列提纲", "直接写正文"],
            "target_metrics": ["完成字数", "自我评价", "卡顿感自评"],
            "variable_type": "task_design",
        }
    if _mentions(user_text, "任务太大", "任务过大", "太多", "复杂", "拖延", "难"):
        return {
            "text": "任务拆分是否改善学习启动和自我评价",
            "conditions": ["任务拆分", "不拆分"],
            "target_metrics": ["自我评价", "启动困难自评", "成果数量"],
            "variable_type": "task_design",
        }
    if _mentions(user_text, "身体", "不舒服", "疲劳", "生病", "头疼"):
        return {
            "text": "学习前5分钟任务预热是否改善学习启动表现",
            "conditions": ["学习前5分钟任务预热", "直接开始学习"],
            "target_metrics": ["自我评价", "启动困难自评", "成果数量"],
            "variable_type": "self_regulation",
        }
    return {
        "text": f"学习前5分钟任务预热是否改善“{summary}”",
        "conditions": ["学习前5分钟任务预热", "直接开始学习"],
        "target_metrics": ["自我评价", "启动困难自评", "成果数量"],
        "variable_type": "self_regulation",
    }


def _candidate_blob(candidate: dict[str, Any]) -> str:
    return " ".join(
        [
            str(candidate.get("text", "")),
            " ".join(_string_list(candidate.get("conditions"))),
            " ".join(_string_list(candidate.get("normalized_conditions"))),
            " ".join(_string_list(candidate.get("target_metrics"))),
        ]
    )


def _unique_strings(items: list[str]) -> list[str]:
    seen = set()
    result = []
    for item in items:
        text = str(item).strip()
        if text and text not in seen:
            result.append(text)
            seen.add(text)
    return result


def _fallback_problem_clarification(user_text: str) -> dict[str, Any]:
    return {
        "problem_summary": f"你想弄清楚：{user_text}",
        "possible_factors": ["任务难度", "任务类型", "学习时段", "手机或环境干扰"],
        "priority_focus": "先选择一个可控、低成本、容易形成对照的因素。",
        "follow_up_questions": [
            "低效率主要表现为自我评价低、容易分心，还是成果少？",
            "最近这类学习任务通常是什么类型和难度？",
        ],
        "next_step": "先进入一个可记录的 session，用自我评价、专注度和成果数量收集第一条证据。",
    }


def _fallback_hypothesis_candidates(
    user_text: str,
    existing: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    candidates = []

    def add(text: str, conditions: list[str], metrics: list[str], reason: str) -> None:
        if not _existing_exact(existing, text):
            candidates.append(
                {
                    "text": text,
                    "conditions": conditions,
                    "target_metrics": metrics,
                    "priority_reason": reason,
                }
            )

    if "手机" in user_text and not _existing_mentions(existing, "手机"):
        add(
            "手机远离是否改善学习专注和自我评价",
            ["手机放远", "手机在身边"],
            ["自我评价", "专注度自评", "成果数量"],
            "手机距离容易控制，适合做低成本对照。",
        )
    if ("晚上" in user_text or "晚间" in user_text) and not _existing_mentions(existing, "晚上", "晚间"):
        add(
            "晚上是否更适合复习类任务而不是高难度任务",
            ["复习类任务", "高难度新任务"],
            ["自我评价", "拖延感", "成果数量"],
            "学习时段和任务类型可能共同影响结果。",
        )
    if (
        "早晨" in user_text or "早上" in user_text or "上午" in user_text or "晨间" in user_text
    ) and not _existing_mentions(existing, "早晨", "早上", "上午", "晨间"):
        add(
            "早晨学习前准备是否改善晨间学习自我评价",
            ["先做5分钟任务准备", "直接开始学习"],
            ["自我评价", "启动困难自评", "成果数量"],
            "早晨低效可能和启动状态有关，准备流程容易形成对照。",
        )
    if ("拖延" in user_text or "难" in user_text or "效率" in user_text) and not _existing_mentions(existing, "任务拆分", "拖延"):
        add(
            "任务拆分是否改善高难度任务的启动和完成",
            ["任务拆分", "不拆分"],
            ["自我评价", "拖延感", "成果数量"],
            "任务拆分容易执行，也能记录成果数量。",
        )
    if not candidates and user_text.strip():
        text, conditions, metrics = _fallback_hypothesis_from_problem(user_text)
        add(text, conditions, metrics, "通用 fallback：先比较当前做法和一个可控调整。")
    return candidates


def _fallback_hypothesis_from_problem(user_text: str) -> tuple[str, list[str], list[str]]:
    summary = _summarize_problem(user_text)

    if _mentions(user_text, "单词", "背", "记忆", "记不住", "复习"):
        return (
            f"主动回忆/间隔复习是否改善“{summary}”",
            ["主动回忆/间隔复习", "直接重读"],
            ["记住数量", "回忆正确率", "遗忘感自评"],
        )
    if _mentions(user_text, "早晨", "早上", "上午", "晨间"):
        return (
            f"早晨学习前准备是否改善“{summary}”",
            ["先做5分钟任务准备", "直接开始学习"],
            ["自我评价", "启动困难自评", "成果数量"],
        )
    if _mentions(user_text, "论文", "文献", "阅读", "看书", "读"):
        return (
            f"先扫读再精读是否改善“{summary}”",
            ["先扫读再精读", "直接精读"],
            ["完成页数", "关键词摘录数", "理解自评"],
        )
    if _mentions(user_text, "代码", "编程", "程序", "debug", "bug"):
        return (
            f"先写伪代码是否改善“{summary}”",
            ["先写伪代码", "直接写代码"],
            ["自我评价", "错误次数", "成果数量"],
        )
    if _mentions(user_text, "报告", "写作", "论文", "作文", "写"):
        return (
            f"先列提纲是否改善“{summary}”",
            ["先列提纲", "直接写正文"],
            ["完成字数", "自我评价", "卡顿感自评"],
        )

    return (
        f"调整学习条件是否改善“{summary}”",
        ["当前做法", "调整做法"],
        ["自我评价", "专注度自评", "成果数量"],
    )


def _fallback_reflection_text(
    hypothesis: dict[str, Any],
    sessions: list[dict[str, Any]],
    evidence: dict[str, Any],
    agenda: dict[str, Any],
) -> str:
    latest = sessions[-1] if sessions else {}
    return (
        f"本次记录属于“{latest.get('condition', '未知')}”条件，自我评价 "
        f"{latest.get('completion_rate', '待确认')}%，专注度 {latest.get('focus_rating', '待确认')}/7。"
        f"当前假设是：{display_text(hypothesis.get('text', ''))}。\n\n"
        f"规则系统给出的证据等级是：{evidence.get('evidence_level', '弱')}。"
        f"支持信号：{display_text('；'.join(evidence.get('supporting_signals', [])))}。"
        f"削弱因素：{display_text('；'.join(evidence.get('weakening_factors', [])))}。\n\n"
        f"下一轮建议使用“{agenda.get('next_condition', '待定')}”条件，"
        f"重点补充：{display_text(evidence.get('next_needed_data', '继续收集可比较记录'))}。"
    )


def _fallback_baseline_learning_advice(user_text: str) -> str:
    summary = display_text(_summarize_problem(user_text))
    return (
        f"针对“{summary}”，可以先把今天的学习目标压缩成一个 25-40 分钟内能完成的小任务。\n\n"
        "建议先写下任务边界，例如要读几页、写几段、完成几道题；开始前清理一个最明显的干扰源；"
        "学习结束后记录自我评价、专注度、任务难度和影响因素。\n\n"
        "本次可以先选择一个具体任务，按当前方法完成一次，不需要做长期对照。"
    )


def _fallback_baseline_session_summary(
    user_text: str,
    session_record: dict[str, Any],
) -> str:
    factors = session_record.get("influence_factors") or []
    factor_text = "、".join(factors) if factors else "暂无特别记录"
    return (
        f"本次学习围绕“{display_text(_summarize_problem(user_text))}”完成了一次普通记录。"
        f"自我评价为 {session_record.get('completion_rate', '待确认')}%，"
        f"专注度为 {session_record.get('focus_rating', '待确认')}/7，"
        f"任务难度为 {session_record.get('difficulty', '未记录')}。\n\n"
        f"你记录的影响因素包括：{display_text(factor_text)}。"
        "下一次可以继续保持任务边界清晰，并在开始前先处理最明显的干扰源。"
    )


def _remove_forbidden_claims(text: str) -> str:
    replacements = {
        "证明": "支持",
        "显著提升": "可能改善",
        "一定有效": "可能有帮助",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text.strip()


def _compact_hypotheses(hypotheses: list[dict[str, Any]]) -> str:
    compact = [
        {
            "hypothesis_id": item.get("hypothesis_id"),
            "text": item.get("text"),
            "status": item.get("status"),
            "conditions": item.get("conditions", []),
        }
        for item in hypotheses[-12:]
    ]
    return json.dumps(display_data(compact), ensure_ascii=False)


def _compact_longitudinal_context(context: dict[str, Any] | None) -> str:
    if not context:
        return "暂无长期上下文。"
    return json.dumps(display_data(context), ensure_ascii=False)


def _string_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _summarize_problem(user_text: str) -> str:
    compact = " ".join(user_text.strip().split())
    if len(compact) <= 28:
        return compact
    return compact[:28] + "..."


def _mentions(text: str, *keywords: str) -> bool:
    lowered = text.lower()
    return any(keyword.lower() in lowered for keyword in keywords)


def _existing_mentions(existing: list[dict[str, Any]], *keywords: str) -> bool:
    for item in existing:
        text = str(item.get("text", ""))
        if any(keyword in text for keyword in keywords):
            return True
    return False


def _existing_exact(existing: list[dict[str, Any]], text: str) -> bool:
    return any(str(item.get("text", "")).strip() == text for item in existing)
