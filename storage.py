from __future__ import annotations

import csv
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parent
DATA_DIR = ROOT_DIR / "data"
UPLOADS_DIR = ROOT_DIR / "uploads"
OUTPUTS_DIR = ROOT_DIR / "outputs"


DEFAULT_DATA: dict[str, Any] = {
    "user_profile.json": {
        "user_id": "u001",
        "frequent_tasks": [],
        "common_low_efficiency_context": [],
        "common_high_efficiency_context": [],
        "frequent_confounders": [],
        "frequent_distraction_tags": [],
        "common_low_focus_context": [],
        "common_high_focus_context": [],
        "recent_average_focus": None,
        "last_active_hypothesis_id": "",
        "total_sessions": 0,
        "preferred_session_length": "",
        "updated_at": "",
    },
    "hypothesis_queue.json": [
    ],
    "agent_agenda.json": {
        "user_id": "",
        "current_hypothesis_id": "",
        "next_condition": "",
        "next_task_suggestion": "请先输入一个学习困惑，系统会生成本轮实验任务。",
        "reason": "当前还没有 active hypothesis。",
        "due": "after_problem_input",
        "updated_at": "",
    },
    "sessions.json": [],
    "artifacts.json": [],
    "evidence_states.json": [],
    "baseline_sessions.json": [],
    "user_feedback.json": [],
    "strategy_timeline.json": [],
}

GLOBAL_DEFAULT_DATA = {
    "baseline_sessions.json": DEFAULT_DATA["baseline_sessions.json"],
    "user_feedback.json": DEFAULT_DATA["user_feedback.json"],
}

USER_DEFAULT_DATA = {
    "user_profile.json": DEFAULT_DATA["user_profile.json"],
    "hypothesis_queue.json": DEFAULT_DATA["hypothesis_queue.json"],
    "agent_agenda.json": DEFAULT_DATA["agent_agenda.json"],
    "sessions.json": DEFAULT_DATA["sessions.json"],
    "artifacts.json": DEFAULT_DATA["artifacts.json"],
    "evidence_states.json": DEFAULT_DATA["evidence_states.json"],
    "strategy_timeline.json": DEFAULT_DATA["strategy_timeline.json"],
}


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def ensure_data_files() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    UPLOADS_DIR.mkdir(exist_ok=True)
    OUTPUTS_DIR.mkdir(exist_ok=True)

    for filename, default_value in GLOBAL_DEFAULT_DATA.items():
        path = DATA_DIR / filename
        if path.exists():
            continue
        data = _stamp_defaults(default_value)
        save_json(filename, data)


def reset_demo_data() -> None:
    DATA_DIR.mkdir(exist_ok=True)
    for filename, default_value in DEFAULT_DATA.items():
        save_json(filename, _stamp_defaults(default_value))


def sanitize_user_id(user_id: str | None) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "", (user_id or "").strip())
    return cleaned or "demo"


def get_user_dir(user_id: str) -> Path:
    return DATA_DIR / "users" / sanitize_user_id(user_id)


def ensure_user_data_files(user_id: str) -> None:
    safe_user_id = sanitize_user_id(user_id)
    user_dir = get_user_dir(safe_user_id)
    user_dir.mkdir(parents=True, exist_ok=True)

    for filename, default_value in USER_DEFAULT_DATA.items():
        path = user_dir / filename
        if path.exists():
            continue
        save_user_json(safe_user_id, filename, _user_default_value(filename, safe_user_id))


def _user_default_value(filename: str, user_id: str) -> Any:
    data = _stamp_defaults(USER_DEFAULT_DATA[filename])
    if isinstance(data, dict) and "user_id" in data:
        data["user_id"] = user_id
    return data


def _stamp_defaults(value: Any) -> Any:
    if isinstance(value, list):
        return [_stamp_defaults(item) for item in value]
    if isinstance(value, dict):
        stamped = {key: _stamp_defaults(val) for key, val in value.items()}
        if "created_at" in stamped and not stamped["created_at"]:
            stamped["created_at"] = now_text()
        if "updated_at" in stamped and not stamped["updated_at"]:
            stamped["updated_at"] = now_text()
        return stamped
    return value


def data_path(filename: str) -> Path:
    return DATA_DIR / filename


def user_data_path(user_id: str, filename: str) -> Path:
    return get_user_dir(user_id) / filename


def load_json(filename: str, default: Any | None = None) -> Any:
    path = data_path(filename)
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_json(filename: str, data: Any) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    with data_path(filename).open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def append_json_item(filename: str, item: dict[str, Any]) -> list[dict[str, Any]]:
    items = load_json(filename, default=[])
    items.append(item)
    save_json(filename, items)
    return items


def load_user_json(user_id: str, filename: str, default: Any | None = None) -> Any:
    ensure_user_data_files(user_id)
    path = user_data_path(user_id, filename)
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def save_user_json(user_id: str, filename: str, data: Any) -> None:
    user_dir = get_user_dir(user_id)
    user_dir.mkdir(parents=True, exist_ok=True)
    with user_data_path(user_id, filename).open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def append_user_json_item(
    user_id: str,
    filename: str,
    item: dict[str, Any],
) -> list[dict[str, Any]]:
    items = load_user_json(user_id, filename, default=[])
    items.append(item)
    save_user_json(user_id, filename, items)
    return items


def reset_user_demo_data(user_id: str) -> None:
    safe_user_id = sanitize_user_id(user_id)
    user_dir = get_user_dir(safe_user_id)
    user_dir.mkdir(parents=True, exist_ok=True)
    for filename in USER_DEFAULT_DATA:
        save_user_json(safe_user_id, filename, _user_default_value(filename, safe_user_id))


def next_id(items: list[dict[str, Any]], prefix: str, key: str) -> str:
    max_number = 0
    for item in items:
        raw_id = str(item.get(key, ""))
        if not raw_id.startswith(prefix):
            continue
        number_part = raw_id.removeprefix(prefix)
        if number_part.isdigit():
            max_number = max(max_number, int(number_part))
    return f"{prefix}{max_number + 1:03d}"


def save_uploaded_file(uploaded_file: Any, artifact_id: str, user_id: str) -> str:
    upload_dir = UPLOADS_DIR / sanitize_user_id(user_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(uploaded_file.name).suffix.lower() or ".jpg"
    path = upload_dir / f"{artifact_id}{suffix}"
    with path.open("wb") as file:
        file.write(uploaded_file.getbuffer())
    return path.relative_to(ROOT_DIR).as_posix()


def write_output_json(filename: str, data: Any) -> Path:
    OUTPUTS_DIR.mkdir(exist_ok=True)
    path = OUTPUTS_DIR / filename
    with path.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    return path


def write_output_csv(
    filename: str,
    rows: list[dict[str, Any]],
    fieldnames: list[str],
) -> Path:
    OUTPUTS_DIR.mkdir(exist_ok=True)
    path = OUTPUTS_DIR / filename
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})
    return path
