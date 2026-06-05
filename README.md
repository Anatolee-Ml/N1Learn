<div align="center">

# N1Learn

### Local-VLM-Powered Longitudinal N-of-1 Learning Experiment Agent

中文 | [English](#english)

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.36%2B-FF4B4B?style=flat-square&logo=streamlit&logoColor=white)
![Local VLM](https://img.shields.io/badge/Local%20VLM-llama.cpp-5C6BC0?style=flat-square)
![Storage](https://img.shields.io/badge/Storage-JSON-4B5563?style=flat-square)
![Study](https://img.shields.io/badge/Study-HCI%20N--of--1-06B6D4?style=flat-square)

</div>

---

## 中文

### 项目概览

N1Learn 是一个基于 Streamlit 的**对话驱动长期学习实验 Agent**原型。它把学习改进问题建模为一个长期的、个体内的 N-of-1 实验过程：用户不是被动接收泛化建议，而是在系统陪伴下提出困惑、形成假设、执行对照 session、积累个人证据，并逐步更新自己的学习策略。

项目面向 HCI 课堂演示与小规模被试实验，支持 **Baseline 普通 AI 学习建议助手** 与 **N1Learn 长期学习实验 Agent** 的对照体验。系统使用 Python + Streamlit + JSON 文件存储，不引入数据库、登录系统、LangChain 或复杂多 Agent 框架，强调“足够透明、足够可运行、足够能被研究”。

N1Learn 支持通过 llama.cpp 的 OpenAI-compatible chat API 接入**真实本地 VLM/LLM**。当前文本分析、候选假设生成、自然语言复盘和图片辅助分析都可以使用同一个本地 VLM endpoint。fallback 仅作为可用性保护，用于本地模型不可用、超时或返回格式异常时保证演示流程不中断。

<p align="center">
  <img src="assets/readme/overview_companion.png" alt="N1Learn 从一次性 AI 辅导走向 N-of-1 长期学习陪伴" width="92%">
</p>

### 背景与动机

很多学习工具记录的是“今天有没有学”“学了多久”“完成了多少”，但很少帮助用户回答更关键的问题：

- 为什么我在某些条件下效率更低？
- 影响结果的是学习方法本身，还是任务难度、环境、分心、疲劳等背景因素？
- 下一轮我应该补充哪种记录，才能更清楚地判断策略是否适合我？
- 系统能否接续上一次状态，而不是每次都像第一次见到我？

N1Learn 的设计灵感来自 N-of-1 trials、single-case experimental design、personal informatics 和 learning analytics。它关注的是**个体内比较**，而不是把群体平均结论直接套到单个学习者身上。对于学习这种高度个体化、受情境影响很强的行为，N1Learn 更关心“这个人在这些条件下，随着时间积累出了什么证据”。

因此，N1Learn 不是简单聊天机器人，也不是传统打卡表。它尝试把 AI 的自然语言能力和规则化证据系统结合起来：

- VLM/LLM 负责澄清问题、生成候选解释、把证据转化为用户能理解的复盘。
- 规则系统负责证据等级、条件平衡、样本数量和实验生命周期。
- 用户保留最终控制权：候选实验必须由用户确认，实验完成或暂停也需要显式操作。

### 设计原则

- **N-of-1 first**：默认围绕单个用户的长期记录和个体内对照，而不是泛化建议。
- **Evidence before advice**：先收集可比较记录，再生成克制策略，不把一次体验包装成结论。
- **Human-in-the-loop**：AI 可以生成候选，但不能替用户决定要验证什么。
- **Local-first VLM**：优先使用本地模型，适合课堂演示、原型研究和隐私敏感场景。
- **Transparent enough to inspect**：所有长期记忆都是 JSON，研究者可以直接查看每一步状态。
- **No overclaiming**：系统避免“证明”“显著提升”“一定有效”等过度结论。

### 核心能力

- Baseline 与 N1Learn 双模式对照。
- 基于 `participant_id` 的 N1Learn 用户级长期记忆隔离。
- 本地 VLM 文本分析与图片分析。
- VLM 失败时自动 fallback，不阻断流程。
- Hypothesis Gate：过滤高风险、不适合作为学习实验条件的候选因素。
- 候选实验卡确认制，用户确认后才进入 active experiment。
- 轻量 session 生命周期控制。
- 规则系统独立计算 evidence state，VLM 不决定证据等级。
- 长期记忆摘要与最近趋势可视化。
- Post-task questionnaire 与 final comparison questionnaire。
- 导出 JSON 与 CSV，便于 HCI 课程分析。

### 系统闭环

<p align="center">
  <img src="assets/readme/loop.png" alt="基于 N-of-1 的个体内学习策略验证闭环" width="92%">
</p>

### N1Learn 工作流

1. 用户输入学习困惑。
2. 本地 VLM 生成问题澄清与候选学习实验。
3. Hypothesis Gate 过滤候选，只保留低风险、学习场景内、可对照、可记录的变量。
4. 用户点击“采用这个实验”。
5. Scheduler 根据当前 hypothesis 和历史 session 安排下一轮 condition。
6. 用户完成学习 session，并记录自我评价、专注度、中断次数、分心来源、任务难度、成果数量等。
7. 用户可选上传学习成果图片；图片仅作为辅助观察，不影响 evidence_level。
8. 规则系统更新 evidence_state。
9. 本地 VLM 基于 evidence_state 生成克制的自然语言复盘。
10. Strategy Timeline 追加新版本，系统进入下一轮 agenda。

### Baseline Chatbot 流程

Baseline 现在是普通 AI 学习建议助手，用于和 N1Learn 进行更公平的对照。它也调用本地文本模型，但只围绕当前这一次交互工作：

1. 用户输入学习困惑。
2. 模型生成一次性学习建议。
3. 用户填写一次学习记录：任务类型、自我评价、专注度、难度、成果数量和影响因素。
4. 模型只基于当前这一次记录生成总结。
5. 系统保存 Baseline session 和问卷数据。

Baseline 不维护 hypothesis_queue、agent_agenda、evidence_states 或 strategy_timeline，也不会根据历史记录安排下一轮条件。

### 项目结构

```text
app.py                         # Streamlit 入口
agent_state.py                 # 轻量流程 phase 与按钮权限
storage.py                     # JSON 存储、多用户隔离、上传与导出
model_client.py                # 本地 VLM 调用、fallback、Hypothesis Gate
prompts.py                     # 文本/图片/复盘 prompt
evidence_rules.py              # 规则证据等级与 evidence_state 更新
scheduler.py                   # 下一轮 condition / agenda 调度
longitudinal_context.py        # 长期记忆摘要
display_labels.py              # 展示文案映射

ui_sidebar.py                  # 侧边栏、实验信息、导出、实验选择
ui_baseline.py                 # Baseline Chatbot 页面
ui_n1learn.py                  # N1Learn 主流程
ui_cards.py                    # 当前行动卡、证据卡、队列、策略时间线
ui_analytics.py                # 长期证据摘要与最近趋势图
ui_feedback.py                 # 问卷与 CSV 导出
ui_loading.py                  # 大号等待遮罩，减少重复提交

data/
  baseline_sessions.json       # 全局 Baseline 记录
  user_feedback.json           # 全局问卷记录
  users/<user_id>/             # 用户级 N1Learn 长期记忆

uploads/<user_id>/             # 用户级上传图片
outputs/                       # 导出数据与测试报告
scripts/                       # smoke test 与长期接续测试
requirements.txt
README.md
```

### 数据存储与隔离

N1Learn 用户级数据存储在：

```text
data/users/<user_id>/user_profile.json
data/users/<user_id>/hypothesis_queue.json
data/users/<user_id>/agent_agenda.json
data/users/<user_id>/sessions.json
data/users/<user_id>/artifacts.json
data/users/<user_id>/evidence_states.json
data/users/<user_id>/strategy_timeline.json
uploads/<user_id>/<artifact_id>.<ext>
```

全局实验数据：

```text
data/baseline_sessions.json
data/user_feedback.json
outputs/demo_export.json
outputs/feedback_summary.csv
```

`participant_id` 会作为当前 N1Learn 用户 ID。为空时默认使用 `demo`。系统会清洗 ID，只保留字母、数字、下划线和短横线。

### 安装与运行

推荐 Python 3.10+。

```bash
conda activate ML
pip install -r requirements.txt
streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

本地访问：

```text
http://localhost:8501
```

### 本地 VLM 配置

默认 endpoint：

```text
http://127.0.0.1:8080/v1/chat/completions
```

示例 llama.cpp 启动命令：

```powershell
.\llama-server.exe `
  -m "path\to\Qwen3VL-8B-Instruct-Q4_K_M.gguf" `
  --mmproj "path\to\mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf" `
  -ngl 99 `
  -c 4096 `
  --host 127.0.0.1 `
  --port 8080
```

可选环境变量：

```powershell
$env:N1LEARN_VLM_BASE_URL = "http://127.0.0.1:8080"
$env:N1LEARN_VLM_URL = "http://127.0.0.1:8080/v1/chat/completions"
$env:N1LEARN_VLM_MODEL = "Qwen3VL-8B-Instruct"
$env:N1LEARN_VLM_TIMEOUT = "120"
$env:N1LEARN_VLM_TEXT_MAX_TOKENS = "1200"
$env:N1LEARN_VLM_IMAGE_MAX_TOKENS = "700"
```

页面会显示当前分析来源：

- `real_vlm_text`
- `template_fallback`
- `real_vlm_image`
- `mock_fallback`

### 证据规则

`evidence_rules.py` 负责计算 evidence_level。VLM 只负责解释和复盘，不决定证据等级。

<p align="center">
  <img src="assets/readme/evidence_engine.png" alt="学习策略证据强度的规则化评估机制" width="92%">
</p>

规则主要参考：

- 每个 condition 的 session 数量。
- A/B 条件是否平衡。
- 自我评价：JSON 字段为 `completion_rate`，界面展示为“自我评价”。
- 专注度自评 `focus_rating`。
- 中断次数 `interruption_count`。
- 分心来源 `distraction_tags`。
- 背景因素 / 控制项 `confounder_tags`。
- 任务类型与任务难度是否可比。

图片分析只作为辅助观察。未上传图片、图片不清晰或图片未确认，不会单独降低 evidence_level，也不会阻止实验完成。

### 数据导出

侧边栏点击“导出实验数据”后生成：

```text
outputs/demo_export.json
outputs/feedback_summary.csv
```

`demo_export.json` 包含当前用户的 N1Learn 数据，以及全局 Baseline 和问卷数据。`feedback_summary.csv` 每行对应一条问卷记录，包含 participant/order/mode、Likert 题、开放题和最终比较题字段。

### 自动化测试

```bash
python -m py_compile app.py ui_n1learn.py model_client.py storage.py scheduler.py evidence_rules.py
python scripts/codex_full_chain_test.py
python scripts/codex_longitudinal_resume_test.py
```

测试报告会写入：

```text
outputs/codex_full_chain_report.md
outputs/codex_longitudinal_resume_report.md
```

这些脚本只用于系统链路验证，不代表真人实验结果。

### 当前范围

已实现：

- 本地 VLM 文本与图片调用。
- fallback 容错。
- 规则证据更新。
- 用户级长期 JSON 记忆。
- Baseline vs N1Learn 数据收集。
- 问卷与导出。

暂未实现：

- 登录、注册和权限控制。
- 数据库。
- 服务端并发写锁。
- 多人协同会话。
- 统计显著性检验。
- 自动专注检测。
- 根据图片判断真实理解程度。
- 复杂 Agent 框架。

### GitHub 使用提醒

- 本项目是研究原型，不是生产级学习分析系统。
- 所有数据默认保存在本地 JSON 文件中。
- 本地 VLM server 是 N1Learn 预期体验的重要组成部分。
- 请不要把真实被试数据、上传图片或导出文件提交到公开仓库。

---

## English

### Project Overview

N1Learn is a Streamlit-based prototype of a **conversation-driven long-term learning experiment agent**. It models learning improvement as a longitudinal, within-person N-of-1 experimentation process: instead of passively receiving generic advice, a learner articulates a problem, forms hypotheses, runs comparable sessions, accumulates personal evidence, and gradually updates a strategy over time.

The project is designed for HCI classroom demos and small-scale user studies comparing a **Baseline AI learning advice assistant** with the **N1Learn longitudinal learning experiment agent**. It uses Python, Streamlit, and local JSON storage. It does not use a database, login system, LangChain, or a complex multi-agent framework. The goal is to keep the system transparent, inspectable, and runnable as a research prototype.

N1Learn supports a **real local VLM/LLM endpoint** through llama.cpp's OpenAI-compatible chat API. The same local endpoint can be used for text clarification, hypothesis generation, natural-language reflection, and auxiliary artifact image analysis. Fallback behavior is included only as a resilience mechanism when the local model is unavailable, times out, or returns invalid output.

<p align="center">
  <img src="assets/readme/overview_companion.png" alt="N1Learn overview: from one-shot AI tutoring to longitudinal N-of-1 learning companion" width="92%">
</p>

### Background and Motivation

Many learning tools answer relatively shallow questions: Did I study today? How long did I study? How much did I finish? N1Learn targets a harder set of questions:

- Why do I perform worse under certain conditions?
- Is the outcome related to the learning strategy itself, or to task difficulty, environment, distraction, fatigue, or other contextual factors?
- What should I record next to make the comparison more informative?
- Can the system resume from my previous learning state instead of treating every interaction as a fresh start?

N1Learn is inspired by N-of-1 trials, single-case experimental design, personal informatics, and learning analytics. The central idea is **within-person comparison**: rather than applying population-level advice to an individual learner, the system asks what evidence this specific learner is accumulating under specific learning conditions over time.

This makes N1Learn different from both a generic chatbot and a conventional check-in form. It combines language-model interaction with explicit evidence rules:

- The VLM/LLM clarifies problems, proposes candidate explanations, and turns evidence into readable reflection.
- The rule system owns evidence level, condition balance, sample sufficiency, and experiment lifecycle.
- The user remains in control: candidate experiments require explicit confirmation, and completion or pausing is a deliberate action.

### Design Principles

- **N-of-1 first**: focus on longitudinal within-person evidence instead of generic advice.
- **Evidence before advice**: collect comparable records before producing strategy updates.
- **Human-in-the-loop**: the model can propose experiments but cannot silently activate them.
- **Local-first VLM**: use a local model endpoint for classroom demos and privacy-sensitive prototyping.
- **Transparent enough to inspect**: long-term memory is stored as JSON and can be audited directly.
- **No overclaiming**: the system avoids strong causal claims such as "proved", "significantly improved", or "always effective".

### Key Features

- Baseline and N1Learn comparison modes.
- User-level N1Learn memory isolation by `participant_id`.
- Local VLM text and image analysis.
- Automatic fallback when the local VLM endpoint fails.
- Hypothesis Gate for safe and controllable learning experiment candidates.
- Human-in-the-loop experiment confirmation.
- Lightweight session lifecycle control.
- Rule-based evidence updates independent from VLM judgement.
- Longitudinal memory summary and recent trend visualization.
- Post-task questionnaire and final comparison questionnaire.
- Exportable JSON and CSV files for HCI analysis.

### System Loop

<p align="center">
  <img src="assets/readme/nof1_loop.png" alt="N-of-1 within-person learning strategy validation loop" width="92%">
</p>

### N1Learn Workflow

1. The user describes a learning difficulty.
2. The local VLM generates clarification and candidate learning experiments.
3. The Hypothesis Gate filters candidates and keeps only low-risk, controllable learning variables.
4. The user explicitly adopts one candidate experiment.
5. The scheduler assigns the next experimental condition.
6. The user completes a learning session and records self-evaluation, focus rating, interruptions, distractions, task difficulty, and outcome count.
7. The user may upload an artifact image; image analysis is auxiliary and does not affect `evidence_level`.
8. Rule-based evidence logic updates `evidence_state`.
9. The local VLM generates a cautious reflection from the evidence state.
10. The Strategy Timeline records a new version and the system moves to the next agenda.

### Baseline Chatbot Workflow

Baseline is now a conventional AI learning advice assistant for a fairer comparison with N1Learn. It also calls the local text model, but only for the current interaction:

1. The user enters a learning difficulty.
2. The model generates one-shot learning advice.
3. The user fills in one learning record: task type, self-evaluation, focus rating, difficulty, outcome count, and influencing factors.
4. The model generates a one-shot summary based only on the current record.
5. The system saves the Baseline session and questionnaire data.

Baseline does not maintain `hypothesis_queue`, `agent_agenda`, `evidence_states`, or `strategy_timeline`, and it does not schedule future conditions from history.

### Project Structure

```text
app.py                         # Streamlit entry point
agent_state.py                 # Lightweight phase/state helpers
storage.py                     # JSON storage, user isolation, uploads, exports
model_client.py                # Local VLM calls, fallback, Hypothesis Gate
prompts.py                     # Text/image/reflection prompts
evidence_rules.py              # Rule-based evidence state updates
scheduler.py                   # Next condition / agenda scheduling
longitudinal_context.py        # Compressed long-term memory summaries
display_labels.py              # Display label mapping

ui_sidebar.py                  # Sidebar, experiment info, export, experiment selection
ui_baseline.py                 # Baseline Chatbot page
ui_n1learn.py                  # Main N1Learn workflow
ui_cards.py                    # Action card, evidence card, queue, strategy timeline
ui_analytics.py                # Longitudinal evidence summary and recent trend chart
ui_feedback.py                 # Questionnaires and CSV export
ui_loading.py                  # Large loading overlay to reduce duplicate submission

data/
  baseline_sessions.json       # Global Baseline records
  user_feedback.json           # Global questionnaire records
  users/<user_id>/             # User-level N1Learn memory

uploads/<user_id>/             # User-level uploaded artifact images
outputs/                       # Exported data and test reports
scripts/                       # Smoke tests and longitudinal resume tests
requirements.txt
README.md
```

### Data Storage and Isolation

N1Learn user-level data:

```text
data/users/<user_id>/user_profile.json
data/users/<user_id>/hypothesis_queue.json
data/users/<user_id>/agent_agenda.json
data/users/<user_id>/sessions.json
data/users/<user_id>/artifacts.json
data/users/<user_id>/evidence_states.json
data/users/<user_id>/strategy_timeline.json
uploads/<user_id>/<artifact_id>.<ext>
```

Global experiment files:

```text
data/baseline_sessions.json
data/user_feedback.json
outputs/demo_export.json
outputs/feedback_summary.csv
```

`participant_id` is used as the current N1Learn user ID. Empty IDs default to `demo`. The ID is sanitized to keep only letters, digits, underscores, and hyphens.

### Installation and Run

Python 3.10+ is recommended.

```bash
conda activate ML
pip install -r requirements.txt
streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

Open:

```text
http://localhost:8501
```

### Local VLM Setup

Default endpoint:

```text
http://127.0.0.1:8080/v1/chat/completions
```

Example llama.cpp command:

```powershell
.\llama-server.exe `
  -m "path\to\Qwen3VL-8B-Instruct-Q4_K_M.gguf" `
  --mmproj "path\to\mmproj-Qwen3VL-8B-Instruct-Q8_0.gguf" `
  -ngl 99 `
  -c 4096 `
  --host 127.0.0.1 `
  --port 8080
```

Optional environment variables:

```powershell
$env:N1LEARN_VLM_BASE_URL = "http://127.0.0.1:8080"
$env:N1LEARN_VLM_URL = "http://127.0.0.1:8080/v1/chat/completions"
$env:N1LEARN_VLM_MODEL = "Qwen3VL-8B-Instruct"
$env:N1LEARN_VLM_TIMEOUT = "120"
$env:N1LEARN_VLM_TEXT_MAX_TOKENS = "1200"
$env:N1LEARN_VLM_IMAGE_MAX_TOKENS = "700"
```

The UI reports the analysis source:

- `real_vlm_text`
- `template_fallback`
- `real_vlm_image`
- `mock_fallback`

### Evidence Logic

`evidence_rules.py` owns the evidence level. The VLM explains evidence but does not decide it.

<p align="center">
  <img src="assets/readme/evidence_engine.png" alt="Rule-based evidence evaluation mechanism for learning strategy evidence strength" width="92%">
</p>

The rule system considers:

- number of sessions per condition,
- A/B condition balance,
- self-evaluation (`completion_rate` in JSON, displayed as "自我评价"),
- focus rating,
- interruption count,
- distraction tags,
- background/control tags,
- task type and task difficulty comparability.

Artifact image analysis is auxiliary. Missing, unclear, or unconfirmed images do not lower `evidence_level` and do not block experiment completion.

### Export

Click `导出实验数据` in the sidebar to generate:

```text
outputs/demo_export.json
outputs/feedback_summary.csv
```

`demo_export.json` includes the current user's N1Learn data plus global Baseline and questionnaire data. `feedback_summary.csv` contains one row per questionnaire record.

### Automated Tests

```bash
python -m py_compile app.py ui_n1learn.py model_client.py storage.py scheduler.py evidence_rules.py
python scripts/codex_full_chain_test.py
python scripts/codex_longitudinal_resume_test.py
```

Reports:

```text
outputs/codex_full_chain_report.md
outputs/codex_longitudinal_resume_report.md
```

These scripts validate system behavior only and are not human-subject experiment results.

### Scope

Implemented:

- local VLM text and image calls,
- fallback behavior,
- rule-based evidence updates,
- user-level JSON memory,
- Baseline vs N1Learn study data collection,
- questionnaire and export utilities.

Not implemented:

- login or account management,
- database storage,
- server-side concurrent write locking,
- multi-user collaboration,
- statistical significance testing,
- automatic focus detection,
- judging true understanding from images,
- complex agent frameworks.

### Notes for GitHub Users

- This is a research prototype, not a production learning analytics system.
- All data is stored locally as JSON files.
- A local VLM server is an important part of the intended N1Learn experience.
- Do not commit real participant data, uploaded images, or exported experiment files to a public repository.
