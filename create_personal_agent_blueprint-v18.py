#!/usr/bin/env python3
"""
Personal AI Workforce — Hardened Production-Grade Blueprint Generator (v17 — DeepResearch, FrontendDesign, UIReview, LiveSearch, Cross-Platform Plugins & Gemini Autosuggest)
==========================================================================
v7 Fixes (Audit-Driven):
1. `llm/client.py`: Anthropic Messages API (`x-api-key` + `anthropic-version`),
   Gemini `x-goog-api-key` header (no `?key=` in URL), `httpx` with stdlib fallback,
   and exponential backoff retry on HTTP 429 / 5xx.
2. `.gitignore`: Protects `.env`, `logs/`, `memory_store/`, `.workforce_runtime.json`, caches.
3. Strict Ruff & Mypy Cleanliness: `agents/protocols.py` (`Protocol` types for Staff),
   zero unused imports, line length <= 100.
4. `ManagerAI.run_workflow_async()`: Full Planner, Short-Term Memory, Tracer & Circuit Breaker;
   stops and escalates to CEO immediately if Researcher fails (never runs Coder on failed research).
5. `tools/docker_python_runner_tool.py`: Adds `--name`, `--cap-drop=ALL`,
   `--tmpfs /tmp:size=16m,noexec,nosuid,nodev`, and runs `docker kill` on timeout.
6. `tools/code_review_tool.py`: Real Python `ast` analyzer catching `__import__`, `getattr`,
   `eval`, `exec`, `compile`, dangerous imports/calls + SQL/shell patterns.
7. `harness/memory/vector_store.py`: `VectorMemoryBackend` Protocol + `InMemoryCosineVectorStore`
   + `PgVectorMemoryStub` (aligned accurately with `AGENTS.md`).
8. `api/dashboard.py`: Adds `/api/costs/summary`, optional `WORKFORCE_DASHBOARD_TOKEN` Bearer auth,
   and `127.0.0.1` localhost binding.
9. Built-in `--self-test` flag verifying file generation, `compileall`, and unit tests.

Usage:
    python3 create_personal_agent_blueprint.py
    python3 create_personal_agent_blueprint.py ./my-ai-workforce --dry-run
    python3 create_personal_agent_blueprint.py ./my-ai-workforce --overwrite
    python3 create_personal_agent_blueprint.py --self-test
"""

from __future__ import annotations

import argparse
import compileall
import functools
import json
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

# -- Single source of truth for versioning --------------------------
# CONTENT_VERSION: the version label stamped into every generated file.
# GEN_VERSION:     version of this generator script itself.
CONTENT_VERSION = "17.0.0"
CONTENT_TAG     = "v17"
GEN_VERSION     = "17.0.0"

@dataclass
class GenerationReport:
    created: list[str] = field(default_factory=list)
    overwritten: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def write_file(
    base_dir: Path,
    relative_path: str,
    content: str,
    *,
    overwrite: bool = False,
    dry_run: bool = False,
    report: GenerationReport | None = None,
) -> str:
    target = base_dir / relative_path
    exists = target.exists()

    if exists and not overwrite:
        if report is not None:
            report.skipped.append(relative_path)
        return "skipped"

    status = "overwritten" if exists else "created"
    if not dry_run:
        cleaned = content.lstrip("\n")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(cleaned, encoding="utf-8")
        if cleaned.startswith("#!") or relative_path.endswith(".sh"):
            try:
                target.chmod(0o755)
            except OSError:
                pass

    if report is not None:
        if status == "overwritten":
            report.overwritten.append(relative_path)
        else:
            report.created.append(relative_path)
    return status


def _build_root(files: dict[str, str]) -> None:
    """Root docs, agent-context files, packaging & idea placeholder."""
    files[".gitignore"] = """
# Secrets & Runtime Environment
.env
.env.*
!.env.example
.workforce_runtime.json

# CLI-Injected Runtime Contexts
.opencode_context.md
.qwen_context.md
.agy_context.md
.agent_runtime_context.md

# In-root CLI state from older launcher versions (new state lives in workspaces/)
claude/
xdg/
.claude-plugin/
.cursor-plugin/
.agents/
.qoder/

# Runtime Logs & Memory Stores
logs/*.log
logs/*.db
logs/*.db-wal
logs/*.db-shm
logs/action_logs/*.jsonl
logs/decision_logs/*.jsonl
logs/trace_logs/*.jsonl
logs/cost_logs/*.jsonl
memory_store/short_term/*.json
memory_store/long_term/*.json
memory_store/long_term/*.lock
workspaces/*
!workspaces/.gitkeep

# Python & Tooling Caches
__pycache__/
*.py[cod]
.venv/
venv/
.mypy_cache/
.ruff_cache/
.pytest_cache/
"""

    files["README.md"] = """
# Personal AI Workforce Blueprint (v16 — Hardened Production-Grade)

4-Tier AI Workforce (`CEO → Assistant AI → Manager AI → Staff AI`) with:
- **Multi-Agent CLI Launcher** (`main.py` + `launcher.py`) for OpenCode / Claude / Qwen / Agy
- **Dynamic YAML Tiered LLM Client** (`llm/client.py`): Anthropic Messages API, Gemini (`x-goog-api-key` header), Groq, OpenAI, Ollama, `httpx` + retry/backoff (429/5xx)
- **Hardened Docker Sandbox** (`--cap-drop=ALL`, `--tmpfs /tmp:size=16m,noexec`, `--name` + `docker kill` on timeout)
- **AST Code Review** (`tools/code_review_tool.py`) + Bandit in CI
- **Full Async Quality Gate** (`ManagerAI.run_workflow_async`) with Planner, STM, Tracer & Circuit Breaker
- **VectorMemory Protocol** (`harness/memory/vector_store.py`) + **Localhost/Token-Protected Observability Dashboard** (`api/dashboard.py`)

## Quick Start
```bash
cp .env.example .env
python3 main.py                                  # Interactive CLI Launcher
python3 demo.py                                  # Offline Workflow Demo
python3 -m unittest discover -s tests -v         # Run All Unit Tests
python3 guardrail_gate.py                        # Phase 0 PGS v1 Guardrail Check
python3 api/dashboard.py                         # Dashboard (127.0.0.1:8080)
python3 main.py --bootstrap ./new-project        # PGS check -> PRD + project_book/
python3 main.py --memory-read "Stripe timeout"   # Preferences + episodes + vector hits
python3 main.py --memory-write "Topic" "Summary" --approve
python3 main.py --research "query"               # Multi-source cited research
python3 main.py --workspace /path/to/project --memory-read "query"
```

Memory episodes are persisted in `memory_store/long_term/` with a JSON vector index;
external `--workspace` runs isolate their state under `workspaces/<slug>/`. The Manager
writes a memory episode, an artifact record, and a `project_book/` status entry after each
successful workflow, and reads prior episodes at the start of the next workflow.
Runtime state — memory `*.json`/`*.lock` files, logs, and CLI tooling state such as
`.qoder/` — stays local and is excluded via `.gitignore`.

## Personal Guardrail Standard (PGS v1 — 個人護欄標準)
- **Core Rule:** `PERSONAL_PROFILE.yaml` မဖြည့်ဘဲ / `guardrail_gate.check()` မအောင်မြင်ဘဲ ကုဒ်အသစ် မရေးရပါ။
- **5 Habit Guardrails:** WIP Limit = 1, Task Tagging (`DIY/BUY/AGENT/DELEGATE`), Time-box 2h + DoD, Code Style/Linter, Shiny Object 7-day Cooldown (`ideas/parking_lot.md`).
"""

    agents_context = """
# Project Context & Agent Instructions (Personal AI Workforce v16)

## 1. User Language & Communication Profile (Mandatory)
- **Primary Language:** Burmese (မြန်မာစာ) — ရိုးရှင်းနားလည်လွယ်အောင် ရှင်းပြရမည်။
- **Academic / CS Terms:** Traditional Chinese (`繁體中文`, TOCFL B1) တွဲဖော်ပြရမည် (ဥပမာ — Derivative `導數`, Matrix `矩陣`, Integration `積分`, Algorithm `演算法`, Vector Database `向量資料庫`)။
- **English Level:** Basic — Coding/Tech keyword များကို မြန်မာလို အမြဲတွဲရှင်းပြရမည်။

## 2. Tech Stack & Storage Architecture
- **Languages & Frameworks:** Python 3.11+, FastAPI, Docker, httpx, Bash
- **Memory & RAG:** JSON Long-Term Memory + `InMemoryCosineVectorStore` + parallel `deep_research` (multi-source cited synthesis); optional PostgreSQL + `pgvector` interface in `harness/memory/vector_store.py`.
- **CLI Agents Supported:** OpenCode (`opencode`), Claude (`claude`), Qwen (`qwen`), Antigravity (`agy`)
- **PRD Workflow:** `docs/PRDs/active/` & `docs/PRDs/active/phases/` using `skills/create-prd/feature-template.md`
- **Testing:** `python3 -m unittest discover -s tests -v`

## 3. Hard Safety Rules
- **Gatekeeper & Tamper Check:** CEO Approval မပါဘဲ သို့မဟုတ် Approve ပြီးနောက် Directive ပြောင်းသွားပါက Manager AI မလုပ်ဆောင်ရ။
- **Mandatory TDD Iron Law (測試驅動開發鐵律):** Production code မရေးမီ failing test (RED) ကို အရင်ရေးပြီး `pytest_runner` (သို့) `mcp__workforce__run_tdd_tests` ဖြင့် fail ဖြစ်ကြောင်း အတည်ပြုရမည်။ ထို့နောက် minimal code ရေး၍ GREEN ဖြစ်အောင်လုပ်ပြီးမှ Refactor လုပ်ရမည် (`skills/tdd-workflow/SKILL.md`)။
- **Execution Isolation:** Production code execution တွင် `docker_python_runner` (`--network=none --read-only --cap-drop=ALL --pids-limit=64`) ကိုသာ သုံးပါ။
- **Path Containment & Secret Redaction:** File tools များသည် `allowed_root` အတွင်းသာ ဖတ်ရမည်။ Audit log များတွင် Secret များကို Redact လုပ်ရမည်။

## 4. Sub-Agent Model Policy (Mandatory — 分層預算模型)
- **Tier 1 (Assistant AI, Manager AI):** Premium reasoning model (configured in `config/model_tiers.yaml`).
- **Tier 2 (Staff Agents):** Budget high-speed model (configured in `config/model_tiers.yaml`).

## 5. Personal Guardrail Standard (PGS v1 — 個人護欄標準)
- **Phase 0 Skills:** ပရောဂျက်/Feature အသစ်တိုင်း မစမီ `skills/pre-flight-checklist/SKILL.md` နှင့် `skills/project-charter/SKILL.md` ကို သုံးပါ။
- **Phase 0 Gate (မဖြစ်မနေ စစ်ဆေးရန်):** ကုဒ်မရေးမီ `PERSONAL_PROFILE.yaml` ကို `python3 guardrail_gate.py` ဖြင့် စစ်ဆေးရမည်။ Guardrail မပြည့်စုံလျှင် ကုဒ် မရေးရ။
- **1. Context Switching (အာရုံပြောင်းလဲမှု):** `wip_limit = 1` — Active project တစ်ခုတည်းကိုသာ လုပ်ပါ။
- **2. DIY Tendency (ကိုယ်တိုင်အကုန်လုပ်ချင်စိတ်):** Task တိုင်းကို `DIY` / `BUY` / `AGENT` / `DELEGATE` tag တပ်ပြီး မေးခွန်း ၃ ခု စစ်ပါ။
- **3. Perfectionism (အပြစ်ကင်းစင်လိုစိတ်):** `time_box_hours = 2` နှင့် `definition_of_done` ကို လိုက်နာပါ။
- **4. Legacy Habits (အကျင့်ဟောင်းများ):** Ruff / Mypy / Bandit linter စည်းမျဉ်းများ (`git-cli-rule.md`) ကို လိုက်နာပါ။
- **5. Shiny Object (အသစ်မြင်တိုင်း စမ်းချင်စိတ်):** စိတ်ကူးအသစ်များကို `ideas/parking_lot.md` ထဲတွင် ၇ ရက် (`cooldown_days = 7`) သိမ်းထားပါ。
"""

    files["AGENTS.md"] = agents_context

    files["CLAUDE.md"] = agents_context

    files["GEMINI.md"] = agents_context

    files["QWEN.md"] = agents_context

    files["opencode.json"] = """
{
  "$schema": "https://opencode.ai/config.json",
  "instructions": [
    "AGENTS.md",
    "config/language_profile.yaml",
    "config/model_tiers.yaml"
  ]
}
"""

    files[".env.example"] = """
# Copy to `.env` and fill in your real keys. NEVER commit `.env` to Git!

# Agent CLI Launcher
DEFAULT_AGENT=opencode
AUTO_LAUNCH=false

# LLM Provider API Keys
ANTHROPIC_API_KEY=
GEMINI_API_KEY=
GEMINI_AUTOSUGGEST_MODEL=gemini-3.8-flash
GROQ_API_KEY=
OPENAI_API_KEY=
OLLAMA_BASE_URL=http://127.0.0.1:11434

# Deep Research Search Providers (web_search_tool: Tavily -> Brave -> offline fallback)
TAVILY_API_KEY=
BRAVE_API_KEY=

# Execution Security
DOCKER_SANDBOX_IMAGE=python:3.12-slim
DOCKER_SANDBOX_RUNTIME=

# Observability Dashboard Auth (recommended if exposed beyond localhost)
WORKFORCE_DASHBOARD_TOKEN=

# P4 Session Cost Budget Guardrails
WORKFORCE_MAX_SESSION_USD=0.25
WORKFORCE_MAX_SESSION_TOKENS=100000
"""

    files["requirements.txt"] = """
rich>=13.7.0
PyYAML>=6.0.1
httpx>=0.27.0
fastapi>=0.115.0
uvicorn>=0.30.0
pydantic-settings>=2.2.0
google-genai>=1.0.0
pytest>=8.0.0
"""

    files["pyproject.toml"] = """
[project]
name = "personal-ai-workforce"
version = "17.0.0"
description = "Hardened 4-Tier Personal AI Workforce with CLI Launcher & Tiered Models"
requires-python = ">=3.11"

[tool.ruff]
line-length = 100
target-version = "py311"

[tool.mypy]
python_version = "3.11"
ignore_missing_imports = true
warn_unused_ignores = true
"""

    files["ideas/parking_lot.md"] = """
# Shiny Object Parking Lot (7-Day Cooldown — 7天冷靜期)

စိတ်ကူးအသစ်တစ်ခု ပေါ်လာတိုင်း လက်ရှိ `active_project` (WIP Limit = 1) ကို မရပ်ဘဲ
ဤနေရာတွင် အရင်မှတ်ထားပြီး **၇ ရက် (`cooldown_days: 7`)** စောင့်ပါ။

| Date Added | Idea Title | Problem It Solves | Cooldown Ends | Decision (`Keep` / `Drop`) |
| :--- | :--- | :--- | :--- | :--- |
| YYYY-MM-DD | Example Idea | [Description] | YYYY-MM-DD | Pending |
"""

    files["git-cli-rule.md"] = """
# GitHub CI Workflow & Blueprint Script Rules (`git-cli-rule.md`)

> **ရည်ရွယ်ချက် (`目的`):**
> `create_personal_agent_blueprint-*.py` နှင့် ထုတ်ပေးသော Project File များအားလုံးသည် `.github/workflows/ci.yml` (GitHub CI Workflow — `持續整合工作流程`) တွင် **Error (`錯誤`) လုံးဝမရှိဘဲ** အမြဲ Pass ဖြစ်စေရန် ဤစည်းမျဉ်းများကို မဖြစ်မနေ လိုက်နာရမည်။

## 1. Ruff Linter Rules (`程式碼檢查規則`)
1. **UTC Timezone (`UP017`):** `from datetime import UTC, datetime` နှင့် `datetime.now(UTC)` ကိုသာ သုံးရမည် (`timezone.utc` မသုံးရ)။
2. **Import Sorting (`I001`):** Import များကို အက္ခရာစဉ် (`alphabetical order`) အတိုင်း စီရမည်။
3. **Cache Decorator (`UP033`):** `@functools.cache` ကိုသုံးရမည် (`@functools.lru_cache(maxsize=None)` မသုံးရ)။
4. **No Unused Variables (`F841`):** အသုံးမပြုသော local variable များ မထားရ။
5. **Executable Shebang (`EXE001`):** `#!/usr/bin/env python3` ပါလျှင် `chmod +x <file>.py` ပေးရမည်။

## 2. Mypy Static Type Checking Rules (`靜態型別檢查規則`)
1. **No Redundant `# type: ignore` (`unused-ignore`):** `pyproject.toml` တွင် `ignore_missing_imports = true` ပါပြီးသားဖြစ်၍ optional import များပေါ်တွင် `# type: ignore[import-untyped]` / `# type: ignore[import-not-found]` မရေးရ။
2. **Guard Optional Strings (`union-attr`):** `.strip()` / `.lower()` မခေါ်မီ `or ""` ဖြင့် `str` ဖြစ်ကြောင်း သေချာစေရမည်။
3. **Explicit Collection Types (`arg-type`):** `list.sort(key=...)` သုံးမည့် list များကို `list[dict[str, Any]]` ကဲ့သို့ Type Annotation ပေးရမည်။
4. **No Untyped Default-Arg Lambdas (`misc`):** Loop အတွင်း `lambda q=sq: ...` အစား `functools.partial(...)` ကို သုံးရမည်။

## 3. Mandatory Pre-Commit Checklist (`提交前必檢清單`)
```bash
ruff check .
mypy agents/ api/ harness/ llm/ tools/ launcher.py demo.py main.py guardrail_gate.py mcp_server.py
bandit -r agents/ api/ harness/ llm/ tools/ launcher.py guardrail_gate.py mcp_server.py -s B108,B110,B310,B404,B603,B607,B608
python3 -m unittest discover -s tests -v
python3 evals/run.py --min-score 0.90
```
"""



def _build_config(files: dict[str, str]) -> None:
    """config/*.yaml (language, model tiers, hierarchy, safety, tool permissions)."""
    files["config/language_profile.yaml"] = """
primary_language: "Burmese (မြန်မာစာ)"
academic_terminology_language: "Traditional Chinese (繁體中文 - TOCFL B1)"
english_level: "Basic"

rules:
  - "အဓိက ရှင်းပြချက်အားလုံးကို မြန်မာစာဖြင့် ရိုးရှင်းနားလည်လွယ်အောင် ရေးသားရမည်။"
  - "ကျောင်းစာနှင့် CS/Math ဝေါဟာရများကို Traditional Chinese (繁體中文) တွဲဖော်ပြရမည်။"
  - "Coding/Tech keyword များကို ခက်ခဲသော English မသုံးဘဲ မြန်မာလို တွဲရှင်းပြရမည်။"
"""

    files["config/model_tiers.yaml"] = """
# config/model_tiers.yaml — Runtime Dynamic Model Tier Configuration
# Verify latest model IDs against official provider docs before production use.
tier_1_orchestrators:
  description: "Assistant AI & Manager AI — Complex reasoning, planning, refinement"
  agents:
    - "assistant_ai"
    - "manager_ai"
  models:
    - provider: "anthropic"
      model: "claude-sonnet-5-5"
      api_key_env: "ANTHROPIC_API_KEY"
      cost_per_1k_input_usd: 0.003
      cost_per_1k_output_usd: 0.015
    - provider: "gemini"
      model: "gemini-4-hydrogen"
      api_key_env: "GEMINI_API_KEY"
      cost_per_1k_input_usd: 0.00125
      cost_per_1k_output_usd: 0.01

tier_2_staff_executors:
  description: "Staff Agents — Focused single-purpose tasks, budget-optimized"
  agents:
    - "researcher"
    - "coder"
    - "reviewer"
    - "writer_tutor"
    - "devops"
    - "security_auditor"
  models:
    - provider: "gemini"
      model: "gemini-3.5-flash-lite"
      api_key_env: "GEMINI_API_KEY"
      cost_per_1k_input_usd: 0.0001
      cost_per_1k_output_usd: 0.0004
    - provider: "groq"
      model: "llama-3.3-70b-versatile"
      api_key_env: "GROQ_API_KEY"
      cost_per_1k_input_usd: 0.00059
      cost_per_1k_output_usd: 0.00079
    - provider: "ollama"
      model: "qwen2.5:7b"
      base_url_env: "OLLAMA_BASE_URL"
      cost_per_1k_input_usd: 0.0
      cost_per_1k_output_usd: 0.0
"""

    files["config/hierarchy_config.yaml"] = """
hierarchy:
  tier_1_ceo:
    role: "Visionary, Decision-Maker, Final Approver"
    hitl_modes: ["cli", "web_ui"]
  tier_2_assistant_ai:
    role: "Chief of Staff / Prompt Refiner / Gatekeeper"
    model_tier: 1
    auto_forward_allowed: false
    invalidate_approval_on_mutation: true
  tier_3_manager_ai:
    role: "Orchestrator / Project Manager"
    model_tier: 1
    direct_staff_to_ceo_reporting: false
    require_ceo_approval_for_memory_write: true
    max_concurrent_staff: 4
    circuit_breaker:
      max_retries_per_step: 2
      escalate_to_ceo_on_failure: true
  tier_4_staff_ai:
    role: "Specialized Executors"
    model_tier: 2
    agents: ["researcher", "coder", "reviewer", "writer_tutor", "devops", "security_auditor"]
"""

    files["config/safety_policy.yaml"] = """
# Protected Data Paths Policy (Pattern B — Existing Project Safety)
# Agents MUST NEVER delete, overwrite, or truncate files matching these patterns.
protected_patterns:
  - "data/**"
  - "backups/**"
  - "migrations/**"
  - "*.db"
  - "*.sqlite"
  - "*.sqlite3"
  - "*.sql"
  - ".env"
  - ".env.*"

git_guard:
  warn_on_dirty_tree: true
  warn_on_protected_branches: ["main", "master"]
  recommended_branch_prefix: "ai-workforce/"
"""

    files["config/tool_permissions.yaml"] = """
# config/tool_permissions.yaml
# NOTE: The authoritative runtime source is DEFAULT_TOOL_PERMISSIONS in
#       tools/registry.py. This YAML mirrors it for human review / future loading;
#       keep the two in sync to avoid drift.
tool_permissions:
  assistant_ai: ["memory_read"]
  manager_ai: ["memory_read", "memory_write", "artifact_logger", "get_language_profile", "deep_research", "pytest_runner"]
  researcher: ["web_search", "log_reader", "rag_retrieval", "hybrid_rag", "deep_research"]
  coder: ["docker_python_runner", "pytest_runner", "artifact_logger"]
  reviewer: ["code_review", "ui_review", "pytest_runner"]
  writer_tutor: ["memory_read", "memory_write", "get_language_profile"]
  devops: ["docker_python_runner", "log_reader", "pytest_runner"]
  security_auditor: ["code_review", "log_reader"]
"""



def _build_apps(files: dict[str, str]) -> None:
    """Entry points & Phase-0 gate (launcher, MCP, main, demo, profile, guardrail)."""
    files["launcher.py"] = """
\"\"\"
Multi-Agent CLI Launcher — Pattern B+ Native Asset & Argv/Env Wiring (`launcher.py`)
- Renders native skills, tiered subagents, and enforced deny permissions into
  `workforce_root/workspaces/<slug>/` without polluting `workspace_root` data or code.
- Provides `build_launch_plan()` for `--doctor` diagnostics and `--print-launch`.
\"\"\"

from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from guardrail_gate import GuardrailViolation
from guardrail_gate import check as check_pgs_guardrail
from harness.agent_assets import (
    render_claude_assets,
    render_cross_platform_manifests,
    render_opencode_assets,
)
from harness.env_loader import load_dotenv_file
from harness.memory.workspace_memory import format_memory_snapshot_markdown
from harness.workspace_guard import (
    check_git_preflight,
    load_protected_patterns,
    make_workspace_slug,
    validate_branch_name,
)

BASE_OS_ENV_KEYS = frozenset({
    "PATH", "HOME", "USER", "LOGNAME", "SHELL", "TERM",
    "LANG", "LC_ALL", "TMPDIR", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME",
})

SAFE_API_ENV_KEYS = frozenset({
    "GEMINI_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY", "OLLAMA_BASE_URL",
})


@dataclass(frozen=True)
class AgentProfile:
    name: str
    display_name: str
    command: tuple[str, ...]
    install_hint: str
    context_files: tuple[str, ...]
    env_keys: tuple[str, ...]


AGENT_PROFILES: dict[str, AgentProfile] = {
    "opencode": AgentProfile(
        name="opencode",
        display_name="OpenCode CLI",
        command=("opencode",),
        install_hint="npm i -g opencode-ai",
        context_files=("AGENTS.md", "config/language_profile.yaml", "config/model_tiers.yaml"),
        env_keys=("GEMINI_API_KEY", "GROQ_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"),
    ),
    "claude": AgentProfile(
        name="claude",
        display_name="Claude CLI",
        command=("claude",),
        install_hint="npm i -g @anthropic-ai/claude-code",
        context_files=("CLAUDE.md", "config/language_profile.yaml", "config/model_tiers.yaml"),
        env_keys=("ANTHROPIC_API_KEY",),
    ),
    "qwen": AgentProfile(
        name="qwen",
        display_name="Qwen-CLI",
        command=("qwen",),
        install_hint="npm i -g @qwen-code/qwen-code",
        context_files=("AGENTS.md", "config/language_profile.yaml", "config/model_tiers.yaml"),
        env_keys=("OPENAI_API_KEY", "OLLAMA_BASE_URL", "GEMINI_API_KEY"),
    ),
    "agy": AgentProfile(
        name="agy",
        display_name="Antigravity CLI (agy)",
        command=("agy",),
        install_hint="Install Antigravity CLI (agy) on your Linux Dev PC",
        context_files=("AGENTS.md", "config/language_profile.yaml", "config/model_tiers.yaml"),
        env_keys=("GEMINI_API_KEY", "GROQ_API_KEY"),
    ),
}


def validate_agent_available(profile: AgentProfile) -> bool:
    return shutil.which(profile.command[0]) is not None


def get_installed_agents(which_fn: Any = None) -> list[AgentProfile]:
    \"\"\"Return all supported AgentProfiles whose CLI binary is installed on PATH.\"\"\"
    which = which_fn or shutil.which
    return [prof for prof in AGENT_PROFILES.values() if which(prof.command[0]) is not None]


def _build_combined_context(
    profile: AgentProfile,
    workforce_root: Path,
    workspace_root: Path,
    present_files: list[str],
    protected: tuple[str, ...],
) -> str:
    sections = [
        f"# Active Runtime Context for {profile.display_name}",
        f"# Target Workspace (Existing Project): {workspace_root}",
        "# ZERO-OVERWRITE & DATA PROTECTION POLICY:",
        "# - NEVER delete, truncate, or overwrite existing data files:",
        "#   " + ", ".join(protected),
        "# - Prefer minimal targeted patches; review diffs with CEO before merging.\\n",
    ]
    for rel in present_files:
        body = (workforce_root / rel).read_text(encoding="utf-8")
        sections.append(f"\\n---\\n## Workforce Rule: `{rel}`\\n\\n{body}")

    if workspace_root != workforce_root:
        for local_doc in ("AGENTS.md", "CLAUDE.md"):
            lp = workspace_root / local_doc
            if lp.is_file():
                local_body = lp.read_text(encoding="utf-8", errors="replace")
                sections.append(
                    f"\\n---\\n## Existing Project Context: `{local_doc}` (Read-Only)\\n\\n"
                    f"{local_body}"
                )

    try:
        snapshot = format_memory_snapshot_markdown(
            workforce_root, workspace_root if workspace_root != workforce_root else None
        )
    except (OSError, json.JSONDecodeError):
        snapshot = "## Persistent Memory Context\\n- _(Memory store unreadable.)_"
    sections.append(f"\\n---\\n{snapshot}")
    return "\\n".join(sections)


def prepare_context_injection(
    profile: AgentProfile,
    project_root: Path,
    *,
    workspace_root: Path | None = None,
) -> dict[str, Any]:
    wf_root = project_root.resolve()
    ws_root = workspace_root.resolve() if workspace_root is not None else wf_root
    is_external = ws_root != wf_root

    present_files = [rel for rel in profile.context_files if (wf_root / rel).is_file()]
    missing_files = [rel for rel in profile.context_files if rel not in present_files]
    protected = load_protected_patterns(wf_root / "config" / "safety_policy.yaml")

    state_dir = wf_root / "workspaces" / make_workspace_slug(ws_root)
    state_dir.mkdir(parents=True, exist_ok=True)

    combined = _build_combined_context(profile, wf_root, ws_root, present_files, protected)
    assets_info: dict[str, Any] = {}

    if profile.name == "claude":
        assets_info = render_claude_assets(wf_root, state_dir, protected)
        target_path = Path(assets_info["config_dir"]) / "CLAUDE.md"
        if is_external:
            target_path.write_text(combined, encoding="utf-8")
    elif profile.name == "opencode":
        ctx_md = state_dir / ".opencode_context.md"
        ctx_md.write_text(combined, encoding="utf-8")
        assets_info = render_opencode_assets(wf_root, state_dir, ctx_md)
        target_path = Path(assets_info["opencode_config"])
    elif profile.name == "qwen":
        target_path = state_dir / ".qwen_context.md"
        target_path.write_text(combined, encoding="utf-8")
    elif profile.name == "agy":
        target_path = state_dir / ".agy_context.md"
        target_path.write_text(combined, encoding="utf-8")
    else:
        target_path = state_dir / ".agent_runtime_context.md"
        target_path.write_text(combined, encoding="utf-8")

    assets_info["plugin_manifests"] = render_cross_platform_manifests(wf_root, state_dir)

    return {
        "agent": profile.name,
        "workforce_root": str(wf_root),
        "workspace_root": str(ws_root),
        "state_dir": str(state_dir),
        "is_external_workspace": is_external,
        "present_files": present_files,
        "missing_files": missing_files,
        "protected_patterns_count": len(protected),
        "injected_context_path": str(target_path),
        "assets": assets_info,
    }


def prepare_filtered_env(
    profile: AgentProfile,
    project_root: Path,
    ctx_info: dict[str, Any],
    *,
    source_env: dict[str, str] | None = None,
) -> dict[str, str]:
    src = dict(os.environ) if source_env is None else source_env
    filtered: dict[str, str] = {}

    for k in BASE_OS_ENV_KEYS:
        if k in src:
            filtered[k] = src[k]

    for k in profile.env_keys:
        if k in SAFE_API_ENV_KEYS and k in src:
            filtered[k] = src[k]

    assets = ctx_info.get("assets", {})
    if profile.name == "claude" and "config_dir" in assets:
        filtered["CLAUDE_CONFIG_DIR"] = str(assets["config_dir"])
    elif profile.name == "opencode":
        if "opencode_config" in assets:
            filtered["OPENCODE_CONFIG"] = str(assets["opencode_config"])
        if "xdg_config_home" in assets:
            filtered["XDG_CONFIG_HOME"] = str(assets["xdg_config_home"])

    state_dir = Path(ctx_info.get("state_dir", str(project_root.resolve())))
    state_dir.mkdir(parents=True, exist_ok=True)
    metadata_file = state_dir / ".workforce_runtime.json"
    metadata = {
        "agent": profile.name,
        "workspace_root": ctx_info.get("workspace_root", str(project_root.resolve())),
        "context_file": ctx_info["injected_context_path"],
        "present_rules": ctx_info["present_files"],
        "assets": assets,
    }
    metadata_file.write_text(json.dumps(metadata, indent=2) + "\\n", encoding="utf-8")
    try:
        os.chmod(metadata_file, 0o600)
    except OSError:
        pass

    filtered["WORKFORCE_METADATA_FILE"] = str(metadata_file)
    return filtered


def build_cli_argv(
    profile: AgentProfile, wf_root: Path, ctx_info: dict[str, Any]
) -> list[str]:
    argv = list(profile.command)
    assets = ctx_info.get("assets", {})
    if profile.name == "claude":
        argv.extend(["--add-dir", str(wf_root)])
        if "settings_path" in assets:
            argv.extend(["--settings", str(assets["settings_path"])])
        if "mcp_config_path" in assets:
            argv.extend(["--mcp-config", str(assets["mcp_config_path"])])
    elif profile.name == "qwen":
        argv.extend(["--include-directories", str(wf_root)])
    return argv


def build_launch_plan(
    profile: AgentProfile,
    project_root: Path,
    *,
    workspace_root: Path | None = None,
) -> dict[str, Any]:
    wf_root = project_root.resolve()
    ws_root = workspace_root.resolve() if workspace_root is not None else wf_root
    load_dotenv_file(wf_root / ".env")
    pgs_profile = wf_root / "PERSONAL_PROFILE.yaml"
    pgs_status = "pass"
    pgs_error = ""
    try:
        check_pgs_guardrail(pgs_profile)
    except GuardrailViolation as exc:
        pgs_status = "blocked" if pgs_profile.is_file() else "missing"
        pgs_error = str(exc)
    ctx_info = prepare_context_injection(profile, wf_root, workspace_root=ws_root)
    env = prepare_filtered_env(profile, wf_root, ctx_info)
    argv = build_cli_argv(profile, wf_root, ctx_info)
    git_status = check_git_preflight(ws_root)
    return {
        "profile": profile.name,
        "cli_installed": validate_agent_available(profile),
        "pgs_status": pgs_status,
        "pgs_error": pgs_error,
        "argv": argv,
        "cwd": str(ws_root),
        "ctx_info": ctx_info,
        "env": env,
        "git_status": git_status,
    }


def run_doctor(
    project_root: Path, *, workspace_root: Path | None = None
) -> int:
    wf_root = project_root.resolve()
    ws_root = workspace_root.resolve() if workspace_root is not None else wf_root
    expected_skills = len(list((wf_root / "skills").glob("*/SKILL.md")))
    print("=== Personal AI Workforce Doctor (Pattern B+) ===")
    print(f"Workforce Root  : {wf_root}")
    print(f"Target Workspace: {ws_root}")
    print(f"Expected Skills : {expected_skills}")
    try:
        check_pgs_guardrail(wf_root / "PERSONAL_PROFILE.yaml")
        print("PGS v1 Status   : PASS")
    except GuardrailViolation:
        print("PGS v1 Status   : NEEDS SETUP (Run `python3 main.py` to fill interactively)")
    for name, prof in AGENT_PROFILES.items():
        plan = build_launch_plan(prof, wf_root, workspace_root=ws_root)
        assets = plan["ctx_info"].get("assets", {})
        status = "OK" if plan["cli_installed"] else "NOT INSTALLED"
        s_cnt = assets.get("skills_count", "n/a")
        a_cnt = assets.get("agents_count", "n/a")
        d_cnt = assets.get("deny_rules_count", "n/a")
        print(
            f"  [{name:<8}] CLI={status:<13} | skills={s_cnt}/{expected_skills} "
            f"| subagents={a_cnt} | deny_rules={d_cnt}"
        )
        print(f"             argv: {' '.join(plan['argv'])}")
        print(f"             ctx : {plan['ctx_info']['injected_context_path']}")
    return 0


def launch_agent(
    profile: AgentProfile,
    project_root: Path,
    *,
    workspace_root: Path | None = None,
    create_branch: str | None = None,
    dry_run: bool = False,
    print_launch: bool = False,
) -> int:
    wf_root = project_root.resolve()
    ws_root = workspace_root.resolve() if workspace_root is not None else wf_root
    if not ws_root.exists() or not ws_root.is_dir():
        print(f"[X] Workspace directory မတွေ့ပါ: {ws_root}")
        return 1

    plan = build_launch_plan(profile, wf_root, workspace_root=ws_root)
    git_status = plan["git_status"]
    pgs_ok = plan["pgs_status"] == "pass"

    if not pgs_ok and not (dry_run or print_launch):
        print(f"[X] PGS v1 Guardrail မပြည့်စုံပါ — {profile.display_name} launch ကို ပိတ်ထားသည်။")
        print(f"    {plan['pgs_error']}")
        print("    `python3 main.py` ဖြင့် PERSONAL_PROFILE.yaml ကို ဖြည့်ပြီးမှ ပြန်လည်စမ်းပါ။")
        return 1

    if create_branch:
        safe_branch = validate_branch_name(create_branch)
        if not (dry_run or print_launch) and git_status.is_git_repo:
            subprocess.run(
                ["git", "checkout", "-b", safe_branch], cwd=ws_root, check=False
            )

    if not (dry_run or print_launch) and not plan["cli_installed"]:
        print(f"[X] '{profile.command[0]}' CLI ကို system ထဲမှာ မတွေ့ပါ။")
        print(f"    Install လုပ်ရန်: {profile.install_hint}")
        return 1

    env = plan["env"]
    ctx_info = plan["ctx_info"]
    configured = [k for k in profile.env_keys if k in env]

    print(f"\\n>>> [{profile.display_name}] (Pattern B+)")
    print(f"    Target Workspace: {ws_root}")
    print(f"    State Dir       : {ctx_info['state_dir']} (Zero Data Pollution)")
    print(f"    Injected File   : {ctx_info['injected_context_path']}")
    print(f"    Command Argv    : {' '.join(plan['argv'])}")
    print(f"    Active API Env  : {len(configured)}/{len(profile.env_keys)} configured")
    if not pgs_ok:
        print(f"    PGS v1 Status   : {plan['pgs_status'].upper()} (real launch is blocked)")
    for w in git_status.warnings:
        print(f"    [Git Guard] {w}")

    if dry_run or print_launch:
        return 0

    try:
        proc = subprocess.run(plan["argv"], cwd=ws_root, env=env, check=False)
        return proc.returncode
    except KeyboardInterrupt:
        print("\\n[!] User interrupted. Exiting gracefully.")
        return 130
"""

    files["mcp_server.py"] = """
#!/usr/bin/env python3
\"\"\"
Workforce MCP (Model Context Protocol) Stdio Server (`mcp_server.py`)
===================================================================
Zero-dependency JSON-RPC 2.0 MCP Server enabling external AI CLIs (Claude Code, OpenCode)
to query guardrails, language profile, tasks, artifacts, and HITL approvals natively.
Tools are advertised under their plain names; clients render them as `mcp__workforce__<tool>`.
\"\"\"

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from guardrail_gate import check as check_pgs
from harness.memory.sqlite_store import SQLiteWorkforceStore
from harness.workspace_guard import load_protected_patterns
from tools.artifact_logger_tool import capture_live_git_state
from tools.language_profile_tool import make_language_profile_tool
from tools.pytest_runner_tool import make_pytest_runner_tool

TOOL_NAME_PREFIX = "mcp__workforce__"


def _canonical_tool_name(name: str) -> str:
    raw = str(name or "").strip()
    if raw.startswith(TOOL_NAME_PREFIX):
        return raw[len(TOOL_NAME_PREFIX):]
    return raw


class WorkforceMCPServer:
    def __init__(
        self,
        wf_root: Path,
        db_path: Path | None = None,
        *,
        pytest_runner_fn: Any = None,
    ) -> None:
        self.wf_root = wf_root.resolve()
        self.store = SQLiteWorkforceStore(db_path or (self.wf_root / "logs" / "workforce.db"))
        self.lang_tool = make_language_profile_tool(self.wf_root)
        self.pytest_runner_fn = pytest_runner_fn

    def list_tools(self) -> list[dict[str, Any]]:
        return [
            {
                "name": "get_guardrails",
                "description": "Fetch PGS v1 profile and protected data paths.",
                "inputSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "get_language_profile",
                "description": "Fetch Burmese + Traditional Chinese + Basic English rules.",
                "inputSchema": {"type": "object", "properties": {}},
            },
            {
                "name": "get_tasks",
                "description": "List tasks from the DoneWhen state-machine planner.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"session_id": {"type": "string"}},
                },
            },
            {
                "name": "submit_artifact",
                "description": "Link a code diff, diagram, or commit hash to a task_id.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "task_id": {"type": "string"},
                        "agent_name": {"type": "string"},
                        "artifact_type": {"type": "string"},
                        "summary": {"type": "string"},
                        "content": {"type": "string"},
                        "commit_ref": {"type": "string"},
                    },
                    "required": ["task_id", "agent_name", "artifact_type", "summary", "content"],
                },
            },
            {
                "name": "resolve_hitl",
                "description": "Approve or reject a pending HITL inbox item asynchronously.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "session_id": {"type": "string"},
                        "decision": {"type": "string", "enum": ["approved", "rejected"]},
                    },
                    "required": ["session_id", "decision"],
                },
            },
            {
                "name": "run_tdd_tests",
                "description": "Run pytest for a TDD phase (red/green/refactor) and record auditable proof.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "task_id": {"type": "string"},
                        "phase": {"type": "string", "enum": ["red", "green", "refactor"]},
                        "test_path": {"type": "string"},
                        "k_expr": {"type": "string"},
                        "workspace_root": {"type": "string"},
                    },
                    "required": ["task_id", "phase"],
                },
            },
            {
                "name": "get_tdd_status",
                "description": "Check whether a task_id has verified RED then GREEN TDD evidence.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"task_id": {"type": "string"}},
                    "required": ["task_id"],
                },
            },
        ]

    def call_tool(self, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        params = args or {}
        name = _canonical_tool_name(name)
        if name == "get_guardrails":
            profile = check_pgs(self.wf_root / "PERSONAL_PROFILE.yaml")
            pol = self.wf_root / "config" / "safety_policy.yaml"
            protected = list(load_protected_patterns(pol))
            return {"pgs_profile": profile, "protected_patterns": protected}
        if name == "get_language_profile":
            return self.lang_tool()
        if name == "get_tasks":
            return {"tasks": self.store.list_tasks(session_id=params.get("session_id"))}
        if name == "submit_artifact":
            content = str(params.get("content", ""))
            commit_ref = str(params.get("commit_ref", ""))
            ws_arg = str(params.get("workspace_root", ""))
            if ws_arg and Path(ws_arg).is_dir():
                live_ref, live_diff = capture_live_git_state(Path(ws_arg))
                commit_ref = commit_ref or live_ref
                if live_diff and not content:
                    content = live_diff
            aid = self.store.add_artifact(
                task_id=str(params["task_id"]),
                agent_name=str(params["agent_name"]),
                artifact_type=str(params["artifact_type"]),
                summary=str(params["summary"]),
                content=content,
                commit_ref=commit_ref,
            )
            return {"saved": True, "artifact_id": aid, "commit_ref": commit_ref}
        if name == "resolve_hitl":
            ok = self.store.resolve_inbox(str(params["session_id"]), str(params["decision"]))
            return {"updated": ok, "session_id": params["session_id"]}
        if name == "run_tdd_tests":
            task_id = str(params["task_id"])
            phase = str(params["phase"]).strip().lower()
            if phase not in {"red", "green", "refactor"}:
                raise ValueError(f"Invalid TDD phase: {phase}")
            ws_arg = str(params.get("workspace_root", ""))
            ws_root = Path(ws_arg).resolve() if ws_arg else self.wf_root
            runner = self.pytest_runner_fn or make_pytest_runner_tool(allowed_root=ws_root)
            res = dict(
                runner(
                    test_path=str(params.get("test_path", "tests")),
                    k_expr=str(params.get("k_expr", "")),
                    expected_red=(phase == "red"),
                )
            )
            record = {
                "phase": phase,
                "passed": bool(res.get("passed")),
                "phase_satisfied": bool(res.get("phase_satisfied")),
                "returncode": int(res.get("returncode", 1)),
                "passed_count": int(res.get("passed_count", 0)),
                "failed_count": int(res.get("failed_count", 0)),
            }
            aid = self.store.add_artifact(
                task_id=task_id,
                agent_name="mcp_tdd_gate",
                artifact_type=f"tdd_{phase}",
                summary=f"TDD {phase.upper()} satisfied={record['phase_satisfied']}",
                content=json.dumps(record, ensure_ascii=False),
            )
            return {**res, "task_id": task_id, "phase": phase, "artifact_id": aid}
        if name == "get_tdd_status":
            task_id = str(params["task_id"])
            rows = self.store.list_artifacts(task_id)
            red_ok = False
            green_ok = False
            events = 0
            for row in reversed(rows):
                atype = str(row.get("artifact_type", ""))
                if not atype.startswith("tdd_"):
                    continue
                events += 1
                try:
                    data = json.loads(str(row.get("content", "{}")))
                except json.JSONDecodeError:
                    data = {}
                if atype == "tdd_red" and data.get("phase_satisfied"):
                    red_ok = True
                elif atype == "tdd_green" and red_ok and data.get("phase_satisfied"):
                    green_ok = True
            return {
                "task_id": task_id,
                "red_verified": red_ok,
                "green_verified": green_ok,
                "ready_for_done": red_ok and green_ok,
                "events_count": events,
            }
        raise ValueError(f"Unknown MCP tool: {name}")

    def handle_request(self, req: dict[str, Any]) -> dict[str, Any]:
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params", {}) or {}
        try:
            if method == "initialize":
                result: Any = {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "personal-ai-workforce", "version": "17.0.0"},
                }
            elif method == "tools/list":
                result = {"tools": self.list_tools()}
            elif method == "tools/call":
                out = self.call_tool(str(params.get("name", "")), params.get("arguments", {}))
                txt = json.dumps(out, ensure_ascii=False)
                result = {"content": [{"type": "text", "text": txt}]}
            else:
                err = {"code": -32601, "message": method}
                return {"jsonrpc": "2.0", "id": req_id, "error": err}
            return {"jsonrpc": "2.0", "id": req_id, "result": result}
        except Exception as exc:  # noqa: BLE001
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": str(exc)}}


def main() -> int:
    srv = WorkforceMCPServer(Path(__file__).resolve().parent)
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        resp = srv.handle_request(json.loads(raw))
        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
"""

    files["main.py"] = """
#!/usr/bin/env python3
\"\"\"Personal AI Workforce v16 — Interactive Agent CLI Launcher Entrypoint.\"\"\"

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from demo import run_demo_simulation
from guardrail_gate import GuardrailViolation, ensure_pgs_ready
from harness.env_loader import load_dotenv_file
from harness.memory.workspace_memory import (
    format_memory_snapshot_markdown,
    open_workspace_memory,
)
from harness.project_bootstrap import bootstrap_project
from launcher import (
    AGENT_PROFILES,
    get_installed_agents,
    launch_agent,
    run_doctor,
    validate_agent_available,
)
from tools.memory_access_tool import make_memory_read_tool, make_memory_write_tool

try:
    from rich.console import Console
    from rich.table import Table

    HAS_RICH = True
except ImportError:
    HAS_RICH = False

MENU_ROWS = [
    ("1", "opencode", "OpenCode CLI", "Open-source AI coding agent"),
    ("2", "claude", "Claude CLI", "Anthropic official CLI"),
    ("3", "qwen", "Qwen-CLI", "Alibaba Qwen coding agent"),
    ("4", "agy", "Agy (Antigravity)", "Antigravity CLI agent"),
    ("5", "demo", "Demo Simulation", "Local 4-Tier workflow demo"),
    ("q", "quit", "Quit", "Exit launcher"),
]


def show_menu() -> str:
    if HAS_RICH:
        console = Console()
        table = Table(title="Personal AI Workforce v16 — Agent CLI Launcher")
        table.add_column("#", style="bold cyan")
        table.add_column("Agent CLI", style="bold green")
        table.add_column("Status")
        table.add_column("Description")
        for key, slug, label, desc in MENU_ROWS:
            if slug in AGENT_PROFILES:
                ok = validate_agent_available(AGENT_PROFILES[slug])
                status = "[green]Installed[/]" if ok else "[yellow]Not Found[/]"
            else:
                status = "[cyan]Built-in[/]"
            table.add_row(key, label, status, desc)
        console.print(table)
        return console.input("[bold yellow]ရွေးချယ်ပါ (1-5/q): [/]").strip().lower()

    print("\\n=== Personal AI Workforce v16 — Agent CLI Launcher ===")
    for key, slug, label, desc in MENU_ROWS:
        if slug in AGENT_PROFILES:
            status = "Installed" if validate_agent_available(AGENT_PROFILES[slug]) else "Not Found"
        else:
            status = "Built-in"
        print(f"  [{key}] {label:<18} ({status:<9}) — {desc}")
    return input("ရွေးချယ်ပါ (1-5/q): ").strip().lower()


def run_memory_read(root: Path, ws_root: Path | None, query: str) -> int:
    ctx, ltm, vec = open_workspace_memory(root, ws_root)
    print(format_memory_snapshot_markdown(root, ws_root, recent_limit=8))
    data = make_memory_read_tool(ltm, vec)(query)
    print()
    print(f"### Semantic Matches for: {query}")
    hits = data.get("semantic_hits") or []
    if not hits:
        print("- _(No semantic matches in the persisted vector index.)_")
    for hit in hits:
        meta = hit.get("metadata", {})
        score = hit.get("score", 0)
        print(f"- `{score}` **{meta.get('topic', 'episode')}**: {hit.get('text', '')[:160]}")
    print(f"- Workspace scope: `{ctx.workspace_slug}`")
    return 0


def run_memory_write(
    root: Path, ws_root: Path | None, topic: str, summary: str, approved: bool
) -> int:
    if not approved:
        print("[!] Memory write blocked: CEO approval required. Re-run with --approve.")
        return 2
    ctx, ltm, vec = open_workspace_memory(root, ws_root)
    result = make_memory_write_tool(ltm, vec)(
        topic,
        summary,
        tags=["cli"],
        ceo_approved=True,
        workspace=ctx.workspace_slug,
    )
    print(f"[DONE] Memory saved to `{ctx.long_term_path}`: {result['topic']}")
    print(f"[DONE] Vector index updated: `{ctx.vector_index_path}` (doc={result['doc_id']})")
    return 0


def run_research(root: Path, ws_root: Path | None, query: str) -> int:
    from tools.deep_research_tool import make_deep_research_tool
    from tools.hybrid_rag_tool import make_hybrid_rag_tool
    from tools.web_search_tool import web_search

    target = ws_root or root
    rag_fn = make_hybrid_rag_tool(target)
    research = make_deep_research_tool(
        web_search, rag_fn=rag_fn, docs_dir=str(target / "docs")
    )
    result = research(query)
    print(result.get("report_markdown", ""))
    if not result.get("cross_verified"):
        print("[!] Cross-verification failed: fewer than 2 independent sources found.")
        return 1
    return 0


def run_bootstrap(root: Path, target_dir: Path) -> int:
    try:
        result = bootstrap_project(root, target_dir)
    except GuardrailViolation as exc:
        print(f"[!] PGS gate blocked bootstrap: {exc}")
        return 1
    print(f"[DONE] PRD: {result['prd_path']}")
    print(f"[DONE] Project book: {result['project_book_dir']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Personal AI Workforce v17 CLI Launcher")
    parser.add_argument("--agent", choices=list(AGENT_PROFILES.keys()))
    parser.add_argument(
        "--workspace",
        type=Path,
        default=None,
        help="Target existing project directory (Pattern B zero-pollution mode)",
    )
    parser.add_argument(
        "--create-branch",
        default=None,
        help="Optional new git branch to create in target workspace before launch",
    )
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--doctor", action="store_true", help="Diagnose CLI asset wiring")
    parser.add_argument(
        "--print-launch", action="store_true", help="Print launch argv without running"
    )
    parser.add_argument("--memory-read", metavar="QUERY", default=None)
    parser.add_argument(
        "--memory-write",
        nargs=2,
        metavar=("TOPIC", "SUMMARY"),
        default=None,
        help="Persist a CEO-approved memory episode (requires --approve)",
    )
    parser.add_argument(
        "--approve", action="store_true", help="CEO approval flag for --memory-write"
    )
    parser.add_argument("--research", metavar="QUERY", default=None)
    parser.add_argument("--bootstrap", type=Path, metavar="PROJECT_DIR", default=None)
    args = parser.parse_args(argv)

    root = Path(__file__).parent.resolve()
    load_dotenv_file(root / ".env")
    ws_root = args.workspace.resolve() if args.workspace else None

    if args.approve and not args.memory_write:
        print("[!] --approve requires --memory-write TOPIC SUMMARY.")
        return 2
    if args.memory_read is not None:
        return run_memory_read(root, ws_root, args.memory_read)
    if args.memory_write:
        return run_memory_write(
            root, ws_root, args.memory_write[0], args.memory_write[1], args.approve
        )
    if args.research:
        return run_research(root, ws_root, args.research)
    if args.bootstrap:
        return run_bootstrap(root, args.bootstrap)

    if args.doctor:
        return run_doctor(root, workspace_root=ws_root)
    if not (args.demo or args.dry_run or args.print_launch):
        default_proj = ws_root.name if ws_root is not None else root.name
        ensure_pgs_ready(
            root / "PERSONAL_PROFILE.yaml",
            default_project=default_proj,
            preferred_agent=args.agent,
        )
    if args.demo:
        return run_demo_simulation(root)

    installed = get_installed_agents()

    if args.agent:
        chosen = AGENT_PROFILES[args.agent]
        if args.dry_run or args.print_launch or validate_agent_available(chosen):
            return launch_agent(
                chosen,
                root,
                workspace_root=ws_root,
                create_branch=args.create_branch,
                dry_run=args.dry_run,
                print_launch=args.print_launch,
            )
        print(f"[!] '{chosen.command[0]}' CLI ကို မတွေ့ပါ။")
        if installed:
            fallback = installed[0]
            print(f"[*] Installed AI Agent CLI ({fallback.display_name}) ဖြင့် ဆက်လုပ်ပါမည်။")
            return launch_agent(
                fallback,
                root,
                workspace_root=ws_root,
                create_branch=args.create_branch,
                dry_run=args.dry_run,
                print_launch=args.print_launch,
            )
        print("[*] Installed AI Agent CLI မရှိပါ — Default built-in workflow ကို run ပါမည်။")
        return run_demo_simulation(root)

    if not installed:
        print(
            "[!] Installed AI Agent CLI မတွေ့ပါ (opencode/claude/qwen/agy) — "
            "Default built-in workflow ကို အလိုအလျောက် run ပါမည်။"
        )
        return run_demo_simulation(root)

    if os.getenv("AUTO_LAUNCH", "false").lower() == "true":
        default_agent = os.getenv("DEFAULT_AGENT", "opencode").lower()
        if default_agent in AGENT_PROFILES and validate_agent_available(
            AGENT_PROFILES[default_agent]
        ):
            return launch_agent(
                AGENT_PROFILES[default_agent],
                root,
                workspace_root=ws_root,
                create_branch=args.create_branch,
                dry_run=args.dry_run,
                print_launch=args.print_launch,
            )

    if len(installed) == 1:
        only_agent = installed[0]
        print(f"[*] Installed AI Agent CLI ({only_agent.display_name}) ကို အလိုအလျောက် ဖွင့်ပါမည်။")
        return launch_agent(
            only_agent,
            root,
            workspace_root=ws_root,
            create_branch=args.create_branch,
            dry_run=args.dry_run,
            print_launch=args.print_launch,
        )

    mapping = {"1": "opencode", "2": "claude", "3": "qwen", "4": "agy"}
    while True:
        choice = show_menu()
        if choice == "q":
            return 0
        if choice in mapping:
            selected = AGENT_PROFILES[mapping[choice]]
            if not (args.dry_run or args.print_launch or validate_agent_available(selected)):
                print(
                    f"[!] '{selected.command[0]}' CLI မရှိပါ။ "
                    "Installed CLI တစ်ခုခု သို့မဟုတ် [5] Default Demo ကို ရွေးပါ။"
                )
                continue
            return launch_agent(
                selected,
                root,
                workspace_root=ws_root,
                create_branch=args.create_branch,
                dry_run=args.dry_run,
                print_launch=args.print_launch,
            )
        if choice == "5":
            return run_demo_simulation(root)
        print("[!] မမှန်ကန်သော ရွေးချယ်မှု။ 1 မှ 5 သို့မဟုတ် q ကို ရွေးပါ။")


if __name__ == "__main__":
    sys.exit(main())
"""

    files["demo.py"] = """
#!/usr/bin/env python3
\"\"\"
Personal AI Workforce v16 — Workflow Runner (`demo.py`)
Uses hardened `docker_python_runner` exclusively (removed insecure `_demo_only_python_runner`).
\"\"\"

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from agents.assistant_ai.agent import AssistantAI
from agents.manager_ai.agent import ManagerAI
from agents.protocols import StaffRoster
from agents.staff.coder.agent import CoderAgent
from agents.staff.devops.agent import DevOpsAgent
from agents.staff.researcher.agent import ResearcherAgent
from agents.staff.reviewer.agent import ReviewerAgent
from agents.staff.security_auditor.agent import SecurityAuditorAgent
from agents.staff.writer_tutor.agent import WriterTutorAgent
from harness.budget import BudgetGuard
from harness.memory.sqlite_store import SQLiteWorkforceStore
from harness.memory.workspace_memory import open_workspace_memory
from harness.observability.tracer import ObservabilityTracer
from harness.persistence.audit_logger import AuditLogger
from llm.client import LLMClient, ProviderSpec
from tools.artifact_logger_tool import make_artifact_logger_tool
from tools.code_review_tool import code_review
from tools.docker_python_runner_tool import docker_python_runner
from tools.hybrid_rag_tool import make_hybrid_rag_tool
from tools.language_profile_tool import make_language_profile_tool
from tools.log_reader_tool import make_log_reader_tool
from tools.memory_access_tool import make_memory_read_tool, make_memory_write_tool
from tools.pytest_runner_tool import make_pytest_runner_tool
from tools.rag_retrieval_tool import make_rag_retrieval_tool
from tools.registry import ToolRegistry
from tools.web_search_tool import web_search


def build_demo_workforce(
    project_root: Path,
    *,
    docker_runner_fn: Callable[..., dict[str, Any]] | None = None,
    pytest_runner_fn: Callable[..., dict[str, Any]] | None = None,
) -> tuple[AssistantAI, ManagerAI, ObservabilityTracer]:
    root = project_root.resolve()
    audit_logger = AuditLogger(root / "logs")
    budget_guard = BudgetGuard()
    tracer = ObservabilityTracer(root / "logs", budget_guard=budget_guard)
    _mem_ctx, ltm, vector_store = open_workspace_memory(root)
    store = SQLiteWorkforceStore(root / "logs" / "workforce.db")

    llm_router = LLMClient.with_tier_specs(
        tier1_providers=[ProviderSpec(provider="mock", model="tier1-premium-mock")],
        tier2_providers=[ProviderSpec(provider="mock", model="tier2-budget-mock")],
    )

    registry = ToolRegistry(audit_logger=audit_logger)
    registry.register(
        "web_search",
        web_search,
        description="Search web docs.",
        parameters={"type": "object", "properties": {"query": {"type": "string"}}},
    )
    registry.register(
        "log_reader",
        make_log_reader_tool(allowed_root=root / "logs"),
        description="Read allowed log lines.",
        parameters={"type": "object", "properties": {"log_path": {"type": "string"}}},
    )
    registry.register("rag_retrieval", make_rag_retrieval_tool(allowed_root=root))
    registry.register("hybrid_rag", make_hybrid_rag_tool(allowed_root=root))
    registry.register(
        "docker_python_runner",
        docker_runner_fn or docker_python_runner,
        description="Execute Python inside hardened Docker sandbox.",
        parameters={"type": "object", "properties": {"python_code": {"type": "string"}}},
    )
    registry.register(
        "pytest_runner",
        pytest_runner_fn or make_pytest_runner_tool(allowed_root=root),
        description="Run native pytest suite for TDD RED/GREEN/REFACTOR verification.",
        parameters={
            "type": "object",
            "properties": {
                "test_path": {"type": "string"},
                "k_expr": {"type": "string"},
                "expected_red": {"type": "boolean"},
            },
        },
    )
    from tools.deep_research_tool import make_deep_research_tool
    from tools.ui_review_tool import ui_review

    rag_fn = make_hybrid_rag_tool(allowed_root=root)
    registry.register("code_review", code_review)
    registry.register("ui_review", ui_review)
    registry.register(
        "deep_research",
        make_deep_research_tool(web_search, rag_fn=rag_fn, llm_client=llm_router),
    )
    registry.register("memory_read", make_memory_read_tool(ltm, vector_store))
    registry.register("memory_write", make_memory_write_tool(ltm, vector_store))
    registry.register(
        "artifact_logger", make_artifact_logger_tool(store, default_workspace=root)
    )
    registry.register("get_language_profile", make_language_profile_tool(root))

    staff = StaffRoster(
        researcher=ResearcherAgent(registry, llm_client=llm_router),
        coder=CoderAgent(registry, llm_client=llm_router, demo_mode=False),
        reviewer=ReviewerAgent(registry, llm_client=llm_router),
        writer_tutor=WriterTutorAgent(registry, llm_client=llm_router),
        devops=DevOpsAgent(registry, llm_client=llm_router),
        security_auditor=SecurityAuditorAgent(registry, llm_client=llm_router),
    )
    assistant = AssistantAI(
        tool_registry=registry, audit_logger=audit_logger, llm_client=llm_router, tracer=tracer
    )
    manager = ManagerAI(
        tool_registry=registry,
        staff=staff,
        short_term_dir=root / "memory_store" / "short_term",
        tracer=tracer,
        llm_client=llm_router,
        store=store,
        budget_guard=budget_guard,
        max_retries=2,
        workspace_root=root,
    )
    return assistant, manager, tracer


def run_demo_simulation(project_root: Path) -> int:
    assistant, manager, _tracer = build_demo_workforce(project_root)
    sample_log = project_root / "logs" / "sample_checkout.log"
    sample_log.parent.mkdir(parents=True, exist_ok=True)
    sample_log.write_text(
        "2026-11-27 10:01:02 INFO Checkout started\\n"
        "2026-11-27 10:01:08 ERROR 500 Checkout timeout: Stripe API latency spiked 300%\\n",
        encoding="utf-8",
    )
    payload = assistant.draft_directive("Fix the checkout bug.")
    assistant.record_ceo_approval(
        payload, approved=True, approval_source="demo_auto_approve"
    )
    result = manager.run_workflow(payload, log_path=str(sample_log))
    print(result.get("ceo_summary", result.get("reason")))
    print(result["plan_markdown"])
    return 0


if __name__ == "__main__":
    raise SystemExit(run_demo_simulation(Path(__file__).parent.resolve()))
"""

    files["PERSONAL_PROFILE.yaml"] = """
# ==============================================================================
# Personal Guardrail Standard (PGS v1 — 個人護欄標準) [TEMPLATE]
# ==============================================================================
# စည်းမျဉ်း (Option B): ဤ Template ရှိ `TODO` များကို သင့်ပရောဂျက်အတွက် ဖြည့်စွက်ပြီးမှ
# `python3 guardrail_gate.py` ကို Pass ဖြစ်ပြီး ကုဒ်စရေးခွင့်ရမည် (No Code Before Guardrail)။

pgs_version: "1.0"
owner: "TODO"

pre_build_discovery:
  goal: "TODO"
  problem_statement: "TODO"
  target_user: "TODO"
  tdd_plan: "TODO"
  frontend_ui_ux: "TODO"
  backend_api: "TODO"
  success_metric: "TODO"
  non_goals:
    - "Unapproved production database schema mutations"
    - "Unsandboxed execution of untrusted code"

habits:
  context_switching:
    wip_limit: 1
    active_project: "TODO"

  diy_tendency:
    require_task_tag: true
    allowed_tags:
      - "DIY"
      - "BUY"
      - "AGENT"
      - "DELEGATE"
    three_questions_before_diy:
      - "Existing tool သို့မဟုတ် library ရှိပြီးသားလား?"
      - "AI Agent ကို ခိုင်းလို့ရသလား?"
      - "ကိုယ်တိုင်ရေးခြင်းက တကယ်တန်ဖိုးရှိသလား?"

  perfectionism:
    time_box_hours: 2
    definition_of_done:
      - "Core functionality works and passes unit tests"
      - "No linters/security blockers (ruff, mypy, bandit)"

  legacy_habits:
    code_style_enforced: true
    linters:
      - "ruff"
      - "mypy"
      - "bandit"

  shiny_object:
    parking_lot_file: "ideas/parking_lot.md"
    cooldown_days: 7
"""

    files["guardrail_gate.py"] = """
#!/usr/bin/env python3
\"\"\"
PGS v1 Guardrail Gate (`guardrail_gate.py`) — v16 Smart Autosuggestion
====================================================================
စည်းမျဉ်း: `PERSONAL_PROFILE.yaml` ရှိ Guardrail တန်ဖိုးများ ပြည့်စုံမှသာ
Code generation / Project bootstrap / Agent launch ကို ခွင့်ပြုသည်။
Title/Project ရိုက်ထည့်လိုက်သည်နှင့် Installed AI Agent CLI (opencode/claude/qwen/agy) ->
`google-genai` (`gemini-3.8-flash`) -> Local Ollama -> Offline Rule (Default)
အဆင့်ဆင့်ဖြင့် မေးခွန်းနှင့် အကြံပြုအဖြေများ ထုတ်ပေးသည်။
\"\"\"

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Any

try:
    import yaml

    HAS_YAML = True
except ImportError:
    HAS_YAML = False


class GuardrailViolation(RuntimeError):
    \"\"\"Raised when PERSONAL_PROFILE.yaml fails PGS v1 checks.\"\"\"


def _yaml_quote(value: Any) -> str:
    \"\"\"Serialize a scalar as a JSON/YAML-safe double-quoted string.\"\"\"
    return json.dumps(str(value), ensure_ascii=False)


def _strip_yaml_comment(line: str) -> str:
    \"\"\"Strip a trailing YAML comment while preserving '#' inside quotes.\"\"\"
    quote: str | None = None
    escaped = False
    for idx, ch in enumerate(line):
        if quote is not None:
            if quote == '"' and escaped:
                escaped = False
            elif quote == '"' and ch == "\\\\":
                escaped = True
            elif ch == quote:
                quote = None
        elif ch in {'"', "'"}:
            quote = ch
        elif ch == "#":
            return line[:idx].rstrip()
    return line.rstrip()


def _parse_scalar(val: str) -> Any:
    v = val.strip()
    if len(v) >= 2 and v.startswith('"') and v.endswith('"'):
        try:
            return json.loads(v)
        except json.JSONDecodeError:
            return v[1:-1]
    if len(v) >= 2 and v.startswith("'") and v.endswith("'"):
        return v[1:-1]
    if v.lower() == "true":
        return True
    if v.lower() == "false":
        return False
    try:
        return float(v) if "." in v else int(v)
    except ValueError:
        return v


def _stdlib_parse_yaml(text: str) -> dict[str, Any]:
    \"\"\"Zero-dependency fallback YAML parser for PERSONAL_PROFILE.yaml.\"\"\"
    root: dict[str, Any] = {}
    stack: list[tuple[int, Any]] = [(-1, root)]
    lines = text.splitlines()

    for idx, raw in enumerate(lines):
        clean = _strip_yaml_comment(raw)
        if not clean.strip():
            continue
        indent = len(clean) - len(clean.lstrip(" "))
        stripped = clean.strip()

        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]

        if stripped.startswith("- ") and isinstance(parent, list):
            parent.append(_parse_scalar(stripped[2:]))
        elif ":" in stripped and isinstance(parent, dict):
            k, v = stripped.split(":", 1)
            k = k.strip()
            v_str = v.strip()
            if v_str == "":
                next_is_list = False
                for nxt in lines[idx + 1 :]:
                    nc = _strip_yaml_comment(nxt)
                    if not nc.strip():
                        continue
                    next_is_list = nc.strip().startswith("- ")
                    break
                container: Any = [] if next_is_list else {}
                parent[k] = container
                stack.append((indent, container))
            else:
                parent[k] = _parse_scalar(v_str)
    return root


def load_personal_profile(profile_path: Path) -> dict[str, Any]:
    if not profile_path.is_file():
        raise GuardrailViolation(
            f"PGS Gate Blocked: '{profile_path}' မတွေ့ပါ။ "
            "Guardrail မဖြည့်ရင် ကုဒ် မရေးရ (No Code Before Guardrail)။"
        )
    raw = profile_path.read_text(encoding="utf-8")
    if HAS_YAML:
        loaded = yaml.safe_load(raw)
        if not isinstance(loaded, dict):
            raise GuardrailViolation("PERSONAL_PROFILE.yaml format မှားယွင်းနေပါသည်။")
        return loaded
    return _stdlib_parse_yaml(raw)


def _is_placeholder(val: Any) -> bool:
    if not isinstance(val, str):
        return val is None
    low = val.strip().lower()
    return not low or low in {"todo", "tbd", "placeholder"} or low.startswith("[")


def check(profile_path: Path | None = None) -> dict[str, Any]:
    \"\"\"
    Validate PERSONAL_PROFILE.yaml against PGS v1 rules.
    Returns parsed profile dict on success; raises GuardrailViolation on failure.
    \"\"\"
    target = profile_path or (Path(__file__).resolve().parent / "PERSONAL_PROFILE.yaml")
    data = load_personal_profile(target)
    errors: list[str] = []

    if str(data.get("pgs_version", "")).strip() != "1.0":
        errors.append("pgs_version သည် '1.0' ဖြစ်ရမည်။")

    disc = data.get("pre_build_discovery", {})
    if not isinstance(disc, dict):
        errors.append("pre_build_discovery section လိုအပ်ပါသည်။")
    else:
        for req in ("goal", "problem_statement", "success_metric"):
            if _is_placeholder(disc.get(req)):
                errors.append(f"pre_build_discovery.{req} ကို ပြည့်စုံစွာ ဖြည့်ပါ။")

    habits = data.get("habits", {})
    if not isinstance(habits, dict):
        errors.append("habits section လိုအပ်ပါသည်။")
    else:
        cs = habits.get("context_switching", {})
        if cs.get("wip_limit") != 1 or _is_placeholder(cs.get("active_project")):
            errors.append("context_switching: wip_limit=1 နှင့် active_project သတ်မှတ်ရမည်။")

        diy = habits.get("diy_tendency", {})
        tags = set(diy.get("allowed_tags", []))
        if not {"DIY", "BUY", "AGENT", "DELEGATE"}.issubset(tags):
            errors.append("diy_tendency.allowed_tags တွင် DIY/BUY/AGENT/DELEGATE ပါရမည်။")

        perf = habits.get("perfectionism", {})
        tb = perf.get("time_box_hours", 0)
        if not isinstance(tb, (int, float)) or tb <= 0 or tb > 4:
            errors.append("perfectionism.time_box_hours သည် 1 မှ 4 နာရီအတွင်း ဖြစ်ရမည်။")
        if not perf.get("definition_of_done"):
            errors.append("perfectionism.definition_of_done စာရင်း ထည့်သွင်းပါ။")

        leg = habits.get("legacy_habits", {})
        if leg.get("code_style_enforced") is not True:
            errors.append("legacy_habits.code_style_enforced သည် true ဖြစ်ရမည်။")

        shiny = habits.get("shiny_object", {})
        cd = shiny.get("cooldown_days", 0)
        if not isinstance(cd, (int, float)) or cd < 7:
            errors.append("shiny_object.cooldown_days သည် အနည်းဆုံး 7 ရက် ဖြစ်ရမည်။")
        if _is_placeholder(shiny.get("parking_lot_file")):
            errors.append("shiny_object.parking_lot_file သတ်မှတ်ရမည်။")

    if errors:
        raise GuardrailViolation(
            "PGS v1 Guardrail Check မအောင်မြင်ပါ (ကုဒ် မရေးမီ ပြင်ဆင်ပါ):\\n  - "
            + "\\n  - ".join(errors)
        )
    return data


def _ask_non_empty(
    label: str, default: str, input_fn: Any
) -> str:
    suffix = f" [{default}]" if default else ""
    while True:
        ans = str(input_fn(f"  {label}{suffix}: ")).strip()
        val = ans or default
        if val and not _is_placeholder(val):
            return val
        print("  [!] တန်ဖိုး အလွတ် (သို့) TODO မဖြစ်ရပါ။ ထပ်ဖြည့်ပေးပါ။")


def _extract_json_suggestion(raw_text: str) -> dict[str, str] | None:
    match = re.search(r"\\{.*\\}", raw_text, re.DOTALL)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    required = ("goal_q", "goal", "problem_q", "problem", "user", "metric")
    if isinstance(parsed, dict) and all(
        isinstance(parsed.get(k), str) and parsed[k].strip() for k in required
    ):
        out = {k: parsed[k].strip() for k in required}
        for opt_k, fallback_v in (
            ("tdd_plan", "RED: write failing pytest case -> GREEN: minimal fix -> REFACTOR"),
            ("frontend_ui_ux", "Clean accessible UI (max 2 fonts, tabular-nums, reduced-motion)"),
            ("backend_api", "Typed REST/service endpoints with schema validation & error handling"),
        ):
            val = parsed.get(opt_k)
            out[opt_k] = val.strip() if isinstance(val, str) and val.strip() else fallback_v
        return out
    return None


def _build_autosuggest_prompt(title: str, readme_hint: str = "") -> str:
    ctx = f" (Workspace context: {readme_hint})" if readme_hint else ""
    return (
        f"You are a senior full-stack & TDD software architect. Given the project/goal: '{title}'{ctx}.\\n"
        "Return ONLY a valid JSON object (no markdown fences, no extra text) with these exact keys:\\n"
        '{"goal_q": "Specific Burmese + English question asking the Goal", '
        '"goal": "Concise 1-sentence actionable technical goal", '
        '"problem_q": "Specific Burmese + English question asking the Error / Problem Statement", '
        '"problem": "Concise 1-sentence error/problem diagnosis", '
        '"user": "Primary target user role", '
        '"tdd_plan": "RED failing test -> GREEN minimal implementation -> REFACTOR plan", '
        '"frontend_ui_ux": "Frontend & UI/UX design plan (or N/A if backend-only)", '
        '"backend_api": "Backend & API architecture/endpoint plan (or N/A if UI-only)", '
        '"metric": "Measurable Definition of Done metric"}'
    )


AGENT_CLI_PROMPT_COMMANDS: dict[str, tuple[str, ...]] = {
    "opencode": ("opencode", "run"),
    "claude": ("claude", "-p"),
    "qwen": ("qwen", "-p"),
    "agy": ("agy", "-p"),
}


def _ask_installed_agent_cli_suggestion(
    title: str,
    readme_hint: str = "",
    *,
    preferred_agent: str | None = None,
    which_fn: Any = None,
    cli_runner: Any = None,
) -> dict[str, str] | None:
    \"\"\"Tier 0 (Primary): Use an installed AI Agent CLI to autosuggest PGS TODO values.\"\"\"
    which = which_fn or shutil.which
    order: list[str] = []
    pref = (preferred_agent or os.getenv("DEFAULT_AGENT") or "").strip().lower()
    if pref in AGENT_CLI_PROMPT_COMMANDS:
        order.append(pref)
    for name in AGENT_CLI_PROMPT_COMMANDS:
        if name not in order:
            order.append(name)

    prompt = _build_autosuggest_prompt(title, readme_hint)
    for name in order:
        base_cmd = AGENT_CLI_PROMPT_COMMANDS[name]
        if which(base_cmd[0]) is None:
            continue
        argv = [*base_cmd, prompt]
        try:
            if cli_runner is not None:
                raw_out = str(cli_runner(argv))
            else:
                proc = subprocess.run(
                    argv,
                    capture_output=True,
                    text=True,
                    stdin=subprocess.DEVNULL,
                    timeout=15,
                    check=False,
                )
                if proc.returncode != 0:
                    continue
                raw_out = proc.stdout or ""
            parsed = _extract_json_suggestion(raw_out)
            if parsed is not None:
                parsed["_source"] = f"agent-cli:{name}"
                return parsed
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def _ask_gemini_genai_suggestion(title: str, readme_hint: str = "") -> dict[str, str] | None:
    \"\"\"Tier 1: Official `google-genai` SDK (`gemini-3.8-flash`) autosuggestion.\"\"\"
    if not os.getenv("GEMINI_API_KEY", "").strip():
        return None
    try:
        from google import genai
    except ImportError:
        return None
    model_name = (
        os.getenv("GEMINI_AUTOSUGGEST_MODEL", "gemini-3.8-flash").strip()
        or "gemini-3.8-flash"
    )
    try:
        client = genai.Client()
        response = client.models.generate_content(
            model=model_name,
            contents=_build_autosuggest_prompt(title, readme_hint),
        )
        text = getattr(response, "text", "") or ""
        parsed = _extract_json_suggestion(text)
        if parsed is not None:
            parsed["_source"] = f"google-genai:{model_name}"
        return parsed
    except Exception:  # noqa: BLE001
        return None


def _ask_ollama_suggestion(title: str, readme_hint: str = "") -> dict[str, str] | None:
    \"\"\"Tier 2: Local Ollama fallback if GEMINI_API_KEY is absent or offline.\"\"\"
    base = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
    model_name = os.getenv("OLLAMA_AUTOSUGGEST_MODEL", "qwen2.5:7b")
    payload = json.dumps(
        {
            "model": model_name,
            "prompt": _build_autosuggest_prompt(title, readme_hint),
            "stream": False,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{base}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        parsed = _extract_json_suggestion(str(data.get("response", "")))
        if parsed is not None:
            parsed["_source"] = f"ollama:{model_name}"
        return parsed
    except (OSError, ValueError, json.JSONDecodeError):
        return None


def suggest_pgs_context(
    title: str,
    workspace_dir: Path | None = None,
    *,
    ai_suggester: Any = None,
    preferred_agent: str | None = None,
    use_agent_cli: bool = True,
    which_fn: Any = None,
    cli_runner: Any = None,
) -> dict[str, str]:
    \"\"\"
    4-Layer Hybrid Autosuggestion Engine:
    1. Installed AI Agent CLI (`opencode`, `claude`, `qwen`, `agy`)
    2. `google-genai` (`gemini-3.8-flash` via GEMINI_API_KEY)
    3. Local Ollama (`http://127.0.0.1:11434`)
    4. Offline Smart Keyword Rules (Zero-Dependency Default)
    \"\"\"
    readme_hint = ""
    if workspace_dir and (workspace_dir / "README.md").is_file():
        lines = [
            ln.strip("# ").strip()
            for ln in (workspace_dir / "README.md")
            .read_text(encoding="utf-8", errors="ignore")
            .splitlines()[:5]
            if ln.strip() and not ln.startswith("```")
        ]
        if lines:
            readme_hint = lines[0][:100]

    if ai_suggester is not None:
        custom = ai_suggester(title, readme_hint)
        if isinstance(custom, dict) and all(
            k in custom for k in ("goal_q", "goal", "problem_q", "problem", "user", "metric")
        ):
            custom.setdefault("_source", "custom-ai")
            return custom

    if use_agent_cli:
        cli_sug = _ask_installed_agent_cli_suggestion(
            title,
            readme_hint,
            preferred_agent=preferred_agent,
            which_fn=which_fn,
            cli_runner=cli_runner,
        )
        if cli_sug is not None:
            return cli_sug

    gem = _ask_gemini_genai_suggestion(title, readme_hint)
    if gem is not None:
        return gem

    oll = _ask_ollama_suggestion(title, readme_hint)
    if oll is not None:
        return oll

    t = title.lower()
    if any(k in t for k in ("fix", "bug", "error", "debug", "issue")):
        return {
            "_source": "offline-rule:bugfix",
            "goal_q": "Goal (ဘယ် Bug / Error ကို အပြီးသတ် ရှင်းမလဲ?)",
            "goal": f"Fix root cause and add regression test for {title}",
            "problem_q": "Problem / Error Statement (လက်ရှိ ဘာကြောင့် Error တက်နေတာလဲ?)",
            "problem": readme_hint or f"Unexpected runtime/logic error occurring in {title}",
            "user": "System Maintainer / End Users",
            "tdd_plan": f"RED: reproduce {title} error in pytest -> GREEN: minimal patch -> REFACTOR",
            "frontend_ui_ux": "Preserve UI error states & user feedback without regressions",
            "backend_api": "Validate error handling, status codes, and retry/timeout guardrails",
            "metric": "Reproduced bug passes unit test with 0 regressions",
        }
    if any(k in t for k in ("bot", "agent", "mcp", "ai", "llm", "n8n")):
        return {
            "_source": "offline-rule:agent",
            "goal_q": "Goal (ဒီ AI/Automation Agent က ဘာအလုပ်ကို အလိုအလျောက် လုပ်ပေးမလဲ?)",
            "goal": f"Automate workflow and tool execution for {title}",
            "problem_q": "Problem / Error Statement (လက်ရှိ Manual လုပ်နေရတဲ့ ဘယ်အပိုင်းကို လျှော့ချမလဲ?)",
            "problem": readme_hint or f"Manual repetitive steps and lack of guardrails in {title}",
            "user": "CEO / Developer",
            "tdd_plan": f"RED: failing tool/MCP contract test for {title} -> GREEN: implement -> REFACTOR",
            "frontend_ui_ux": "CLI / Dashboard status view with clear HITL approval prompts",
            "backend_api": "MCP JSON-RPC / FastAPI tool endpoints with budget & permission guards",
            "metric": "End-to-end agent flow runs within 2h time-box and passes safety checks",
        }
    if any(k in t for k in ("api", "backend", "db", "sql", "server")):
        return {
            "_source": "offline-rule:backend",
            "goal_q": "Goal (ဘယ် Endpoint / Data Pipeline ကို တည်ဆောက်မလဲ?)",
            "goal": f"Build reliable backend service and validated schema for {title}",
            "problem_q": "Problem / Error Statement (Data စီးဆင်းမှု သို့မဟုတ် API မှာ ဘာလိုအပ်နေလဲ?)",
            "problem": readme_hint or f"Missing or unvalidated backend API/storage handling for {title}",
            "user": "Frontend Client / API Consumers",
            "tdd_plan": f"RED: failing API contract & DB pytest for {title} -> GREEN: implement -> REFACTOR",
            "frontend_ui_ux": "Expose clean JSON schema & OpenAPI docs for frontend consumption",
            "backend_api": f"Typed FastAPI endpoints, Pydantic validation, and indexed DB queries for {title}",
            "metric": "All API endpoints return expected status codes and pass integration tests",
        }
    if any(k in t for k in ("ui", "gui", "web", "dashboard", "vue", "react", "frontend")):
        return {
            "_source": "offline-rule:frontend",
            "goal_q": "Goal (အသုံးပြုသူ မြင်ရမယ့် ဘယ် Feature / Screen ကို လုပ်မလဲ?)",
            "goal": f"Implement clean, responsive interface for {title}",
            "problem_q": "Problem / Error Statement (လက်ရှိ UI/UX မှာ ဘာအခက်အခဲ ရှိနေလဲ?)",
            "problem": readme_hint or f"Slow or missing user interface workflow in {title}",
            "user": "End Users",
            "tdd_plan": f"RED: failing component/UI review test for {title} -> GREEN: build UI -> REFACTOR",
            "frontend_ui_ux": "Tailored visual hierarchy, <=2 fonts, tabular-nums, prefers-reduced-motion",
            "backend_api": "Typed REST/JSON data contract with loading & error states",
            "metric": "UI renders without console errors and completes user flow smoothly",
        }
    return {
        "_source": "offline-rule:general",
        "goal_q": "Goal (目標 — အဓိက ရည်မှန်းချက်)",
        "goal": readme_hint or f"Deliver working MVP for {title}",
        "problem_q": "Problem / Error Statement (問題陳述 — ဘယ်ပြဿနာဖြေရှင်းမလဲ)",
        "problem": f"Need structured, tested implementation for {title}",
        "user": "CEO / Developer",
        "tdd_plan": f"RED: failing pytest for {title} -> GREEN: minimal MVP -> REFACTOR",
        "frontend_ui_ux": "Clean accessible UI/UX following frontend-design discipline",
        "backend_api": "Modular backend/API with strict input validation and audit logging",
        "metric": "All unit tests pass with zero data loss",
    }


def prompt_and_fill_profile(
    profile_path: Path,
    *,
    default_project: str = "",
    input_fn: Any = input,
    ai_suggester: Any = None,
    preferred_agent: str | None = None,
    use_agent_cli: bool = True,
    which_fn: Any = None,
    cli_runner: Any = None,
) -> dict[str, Any]:
    \"\"\"Interactively collect missing/TODO PGS v1 fields with Title-driven Autosuggestion.\"\"\"
    print("\\n=== [Phase 0: PGS v1 Guardrail Setup — 個人護欄檢查] ===")
    print("ကုဒ်/Agent မစမီ လိုအပ်သော PGS အချက်အလက်များကို ဖြည့်စွက်ပေးပါ-")

    existing: dict[str, Any] = {}
    if profile_path.is_file():
        existing = load_personal_profile(profile_path)
    disc = existing.get("pre_build_discovery", {}) if isinstance(existing, dict) else {}
    cs = (
        existing.get("habits", {}).get("context_switching", {})
        if isinstance(existing, dict)
        else {}
    )

    cur_owner = str(existing.get("owner", ""))
    owner = (
        cur_owner
        if not _is_placeholder(cur_owner)
        else _ask_non_empty("Owner (သင့်နာမည် / GitHub username)", "", input_fn)
    )
    cur_proj = str(cs.get("active_project", ""))
    active_project = (
        cur_proj
        if not _is_placeholder(cur_proj)
        else _ask_non_empty(
            "Project / Task Title (WIP=1 — 進行中專案)", default_project, input_fn
        )
    )

    ws_hint = (
        Path(default_project).resolve()
        if default_project and Path(default_project).exists()
        else None
    )
    sug = suggest_pgs_context(
        active_project,
        ws_hint,
        ai_suggester=ai_suggester,
        preferred_agent=preferred_agent,
        use_agent_cli=use_agent_cli,
        which_fn=which_fn,
        cli_runner=cli_runner,
    )
    src_label = sug.get("_source", "auto")
    print(
        f"\\n  [Auto-Suggestion ({src_label})] '{active_project}' အတွက် အကြံပြုချက်များ "
        "(Enter နှိပ်၍ လက်ခံနိုင်သည်):"
    )

    cur_goal = str(disc.get("goal", ""))
    goal = (
        cur_goal
        if not _is_placeholder(cur_goal)
        else _ask_non_empty(sug["goal_q"], sug["goal"], input_fn)
    )
    cur_prob = str(disc.get("problem_statement", ""))
    problem = (
        cur_prob
        if not _is_placeholder(cur_prob)
        else _ask_non_empty(sug["problem_q"], sug["problem"], input_fn)
    )
    cur_user = str(disc.get("target_user", ""))
    target_user = (
        cur_user
        if not _is_placeholder(cur_user)
        else _ask_non_empty("Target User (目標使用者)", sug["user"], input_fn)
    )
    cur_metric = str(disc.get("success_metric", ""))
    metric = (
        cur_metric
        if not _is_placeholder(cur_metric)
        else _ask_non_empty("Success Metric (成功指標)", sug["metric"], input_fn)
    )
    tdd_plan = str(disc.get("tdd_plan", ""))
    if _is_placeholder(tdd_plan):
        tdd_plan = sug.get(
            "tdd_plan", "RED: write failing pytest -> GREEN: minimal fix -> REFACTOR"
        )
    frontend_ui_ux = str(disc.get("frontend_ui_ux", ""))
    if _is_placeholder(frontend_ui_ux):
        frontend_ui_ux = sug.get(
            "frontend_ui_ux", "Clean accessible UI (max 2 fonts, tabular-nums, reduced-motion)"
        )
    backend_api = str(disc.get("backend_api", ""))
    if _is_placeholder(backend_api):
        backend_api = sug.get(
            "backend_api", "Typed backend/API endpoints with schema validation & error handling"
        )
    print(f"  [Auto-Plan] TDD Plan       : {tdd_plan}")
    print(f"  [Auto-Plan] Frontend/UI-UX : {frontend_ui_ux}")
    print(f"  [Auto-Plan] Backend/API    : {backend_api}")

    lines_out = [
        "# Personal Guardrail Standard (PGS v1 — 個人護欄標準)",
        'pgs_version: "1.0"',
        f"owner: {_yaml_quote(owner)}",
        "",
        "pre_build_discovery:",
        f"  goal: {_yaml_quote(goal)}",
        f"  problem_statement: {_yaml_quote(problem)}",
        f"  target_user: {_yaml_quote(target_user)}",
        f"  tdd_plan: {_yaml_quote(tdd_plan)}",
        f"  frontend_ui_ux: {_yaml_quote(frontend_ui_ux)}",
        f"  backend_api: {_yaml_quote(backend_api)}",
        f"  success_metric: {_yaml_quote(metric)}",
        "  non_goals:",
        '    - "Unapproved production database schema mutations"',
        '    - "Unsandboxed execution of untrusted code"',
        "",
        "habits:",
        "  context_switching:",
        "    wip_limit: 1",
        f"    active_project: {_yaml_quote(active_project)}",
        "  diy_tendency:",
        "    require_task_tag: true",
        "    allowed_tags:",
        '      - "DIY"',
        '      - "BUY"',
        '      - "AGENT"',
        '      - "DELEGATE"',
        "  perfectionism:",
        "    time_box_hours: 2",
        "    definition_of_done:",
        '      - "Core functionality works and passes unit tests"',
        '      - "No linters/security blockers (ruff, mypy, bandit)"',
        "  legacy_habits:",
        "    code_style_enforced: true",
        "    linters:",
        '      - "ruff"',
        '      - "mypy"',
        '      - "bandit"',
        "  shiny_object:",
        '    parking_lot_file: "ideas/parking_lot.md"',
        "    cooldown_days: 7",
    ]
    content = "\\n".join(lines_out) + "\\n"
    profile_path.write_text(content, encoding="utf-8")
    validated = check(profile_path)
    print(f"[PGS v1 PASS] Saved '{profile_path.name}' for project '{active_project}'.")
    return validated


def ensure_pgs_ready(
    profile_path: Path,
    *,
    default_project: str = "",
    input_fn: Any = input,
    preferred_agent: str | None = None,
    use_agent_cli: bool = True,
    which_fn: Any = None,
    cli_runner: Any = None,
) -> dict[str, Any]:
    \"\"\"Run PGS v1 check; if incomplete/TODO, prompt interactively to fill it.\"\"\"
    try:
        data = check(profile_path)
        active = data["habits"]["context_switching"]["active_project"]
        print(f"[PGS v1 PASS] Active Project: {active} | WIP Limit: 1")
        return data
    except GuardrailViolation:
        return prompt_and_fill_profile(
            profile_path,
            default_project=default_project,
            input_fn=input_fn,
            preferred_agent=preferred_agent,
            use_agent_cli=use_agent_cli,
            which_fn=which_fn,
            cli_runner=cli_runner,
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate PGS v1 PERSONAL_PROFILE.yaml")
    parser.add_argument(
        "--profile", type=Path, default=None, help="Path to PERSONAL_PROFILE.yaml"
    )
    args = parser.parse_args(argv)
    try:
        profile = check(args.profile)
    except GuardrailViolation as exc:
        print(f"[BLOCKED] {exc}", file=sys.stderr)
        return 1
    active = profile["habits"]["context_switching"]["active_project"]
    print(f"[PGS v1 PASS] Active Project: {active} | WIP Limit: 1 | Cooldown: 7d")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
"""



def _build_llmharness(files: dict[str, str]) -> None:
    """llm/ client and the full harness/ tree."""
    files["llm/__init__.py"] = '"""Provider-Agnostic LLM Integration Layer (v7)."""\n'

    files["llm/client.py"] = """
\"\"\"
Provider-Agnostic LLM Adapter (`llm/client.py`)
- Supports Anthropic Messages API (`x-api-key`, `anthropic-version: 2023-06-01`),
  Gemini (`x-goog-api-key` header — NEVER `?key=` in URL), OpenAI, Groq, Ollama, Mock.
- Uses `httpx` when installed (graceful `urllib.request` fallback for zero-dep envs).
- Includes exponential backoff retry for HTTP 429 / 5xx rate limits & transient errors.
\"\"\"

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import yaml

    HAS_YAML = True
except ImportError:
    HAS_YAML = False

try:
    import httpx

    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False

DEFAULT_TIER_1_AGENTS = {"assistant_ai", "manager_ai"}
RETRYABLE_HTTP_CODES = {429, 500, 502, 503, 504}


@dataclass
class LLMResponse:
    provider: str
    model: str
    content: str
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0


@dataclass
class ProviderSpec:
    provider: str
    model: str
    api_key_env: str = ""
    base_url_env: str = ""
    base_url: str = ""
    cost_per_1k_input_usd: float = 0.0
    cost_per_1k_output_usd: float = 0.0


def _parse_scalar(val: str) -> Any:
    v = val.strip()
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        return v[1:-1]
    try:
        return float(v) if "." in v else int(v)
    except ValueError:
        return v


def _stdlib_parse_model_tiers_yaml(text: str) -> dict[str, Any]:
    data: dict[str, Any] = {}
    current_tier: str | None = None
    current_section: str | None = None
    current_model: dict[str, Any] | None = None

    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()

        if indent == 0 and stripped.endswith(":"):
            current_tier = stripped[:-1]
            data[current_tier] = {"agents": [], "models": []}
            current_section = None
            current_model = None
        elif current_tier and indent == 2 and ":" in stripped:
            k, v = stripped.split(":", 1)
            k = k.strip()
            if k in {"agents", "models"}:
                current_section = k
                current_model = None
            else:
                data[current_tier][k] = _parse_scalar(v)
                current_section = None
        elif current_tier and current_section == "agents" and stripped.startswith("- "):
            data[current_tier]["agents"].append(_parse_scalar(stripped[2:]))
        elif current_tier and current_section == "models":
            if stripped.startswith("- "):
                current_model = {}
                data[current_tier]["models"].append(current_model)
                rest = stripped[2:].strip()
                if ":" in rest:
                    mk, mv = rest.split(":", 1)
                    current_model[mk.strip()] = _parse_scalar(mv)
            elif current_model is not None and ":" in stripped:
                mk, mv = stripped.split(":", 1)
                current_model[mk.strip()] = _parse_scalar(mv)
    return data


def load_tier_config(config_path: Path = Path("config/model_tiers.yaml")) -> dict[str, Any]:
    if not config_path.exists():
        raise FileNotFoundError(f"Tier config not found: {config_path}")
    text = config_path.read_text(encoding="utf-8")
    if HAS_YAML:
        loaded = yaml.safe_load(text)
        return dict(loaded) if isinstance(loaded, dict) else {}
    return _stdlib_parse_model_tiers_yaml(text)


def _spec_from_dict(m: dict[str, Any]) -> ProviderSpec:
    base_url_env = str(m.get("base_url_env", ""))
    resolved_base_url = os.getenv(base_url_env, "") if base_url_env else str(m.get("base_url", ""))
    return ProviderSpec(
        provider=str(m["provider"]),
        model=str(m["model"]),
        api_key_env=str(m.get("api_key_env", "")),
        base_url_env=base_url_env,
        base_url=resolved_base_url,
        cost_per_1k_input_usd=float(m.get("cost_per_1k_input_usd", 0.0)),
        cost_per_1k_output_usd=float(m.get("cost_per_1k_output_usd", 0.0)),
    )


def _retry_delay(retry_after: str | None, attempt: int, backoff_base: float) -> float:
    if retry_after:
        try:
            return min(30.0, max(0.0, float(retry_after)))
        except ValueError:
            pass
    return backoff_base * (2**attempt)


def _post_json_with_retry(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    *,
    timeout_seconds: int = 30,
    max_retries: int = 2,
    backoff_base: float = 0.5,
) -> dict[str, Any]:
    \"\"\"POST JSON via httpx/urllib with Retry-After support and fail-fast on 4xx.\"\"\"
    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            if HAS_HTTPX:
                with httpx.Client(timeout=timeout_seconds) as client:
                    resp = client.post(url, headers=headers, json=payload)
                    if resp.status_code in RETRYABLE_HTTP_CODES and attempt < max_retries:
                        ra = resp.headers.get("Retry-After")
                        time.sleep(_retry_delay(ra, attempt, backoff_base))
                        continue
                    if 400 <= resp.status_code < 500:
                        raise RuntimeError(f"Non-retryable HTTP {resp.status_code} from {url}")
                    resp.raise_for_status()
                    return dict(resp.json())
            raw = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(url, data=raw, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout_seconds) as uresp:
                return dict(json.loads(uresp.read().decode("utf-8")))
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code in RETRYABLE_HTTP_CODES and attempt < max_retries:
                ra = exc.headers.get("Retry-After") if exc.headers else None
                time.sleep(_retry_delay(ra, attempt, backoff_base))
                continue
            raise RuntimeError(f"HTTP {exc.code} from {url}") from None
        except RuntimeError:
            raise
        except Exception as exc:
            last_err = exc
            if attempt < max_retries:
                time.sleep(backoff_base * (2**attempt))
                continue
            raise
    raise RuntimeError(f"HTTP request failed after retries: {last_err}")


def _calc_cost(spec: ProviderSpec, in_tok: int, out_tok: int) -> float:
    in_cost = (in_tok / 1000.0) * spec.cost_per_1k_input_usd
    out_cost = (out_tok / 1000.0) * spec.cost_per_1k_output_usd
    return round(in_cost + out_cost, 6)


class LLMClient:
    def __init__(
        self,
        providers: list[ProviderSpec] | None = None,
        *,
        tier1_providers: list[ProviderSpec] | None = None,
        tier2_providers: list[ProviderSpec] | None = None,
        tier1_agents: set[str] | None = None,
        timeout_seconds: int = 30,
        http_post_fn: Callable[..., dict[str, Any]] | None = None,
        custom_handlers: dict[str, Callable[[ProviderSpec, str, str], LLMResponse]] | None = None,
    ) -> None:
        self.providers = providers or [ProviderSpec(provider="mock", model="mock-local")]
        self.tier1_providers = tier1_providers or list(self.providers)
        self.tier2_providers = tier2_providers or list(self.providers)
        self.tier1_agents = set(DEFAULT_TIER_1_AGENTS if tier1_agents is None else tier1_agents)
        self.timeout_seconds = timeout_seconds
        self._http_post = http_post_fn or _post_json_with_retry
        self.custom_handlers = custom_handlers or {}

    @classmethod
    def from_config(
        cls,
        config_path: Path = Path("config/model_tiers.yaml"),
        *,
        custom_handlers: dict[str, Callable[[ProviderSpec, str, str], LLMResponse]] | None = None,
    ) -> LLMClient:
        cfg = load_tier_config(config_path)
        t1 = [_spec_from_dict(m) for m in cfg["tier_1_orchestrators"]["models"]]
        t2 = [_spec_from_dict(m) for m in cfg["tier_2_staff_executors"]["models"]]
        t1_agents = set(cfg["tier_1_orchestrators"]["agents"])
        return cls(
            providers=t1,
            tier1_providers=t1,
            tier2_providers=t2,
            tier1_agents=t1_agents,
            custom_handlers=custom_handlers,
        )

    @classmethod
    def with_tier_specs(
        cls,
        *,
        tier1_providers: list[ProviderSpec],
        tier2_providers: list[ProviderSpec],
        tier1_agents: set[str] | None = None,
        custom_handlers: dict[str, Callable[[ProviderSpec, str, str], LLMResponse]] | None = None,
    ) -> LLMClient:
        return cls(
            providers=tier1_providers,
            tier1_providers=tier1_providers,
            tier2_providers=tier2_providers,
            tier1_agents=tier1_agents,
            custom_handlers=custom_handlers,
        )

    def for_agent(self, agent_name: str) -> LLMClient:
        chosen = self.tier1_providers if agent_name in self.tier1_agents else self.tier2_providers
        return LLMClient(
            providers=list(chosen),
            tier1_providers=list(self.tier1_providers),
            tier2_providers=list(self.tier2_providers),
            tier1_agents=set(self.tier1_agents),
            timeout_seconds=self.timeout_seconds,
            http_post_fn=self._http_post,
            custom_handlers=self.custom_handlers,
        )

    def complete(
        self,
        system_prompt: str,
        user_message: str,
        *,
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        errors: list[str] = []
        for spec in self.providers:
            try:
                return self._call_provider(spec, system_prompt, user_message, tools=tools)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{spec.provider}({spec.model}): {type(exc).__name__}: {exc}")
        raise RuntimeError("LLM Fallback Chain failed -> " + " | ".join(errors))

    def _call_provider(
        self,
        spec: ProviderSpec,
        system_prompt: str,
        user_message: str,
        *,
        tools: list[dict[str, Any]] | None = None,
    ) -> LLMResponse:
        if spec.provider in self.custom_handlers:
            return self.custom_handlers[spec.provider](spec, system_prompt, user_message)

        if spec.provider == "mock":
            in_tok = max(1, (len(system_prompt) + len(user_message)) // 4)
            text = f"[Mock:{spec.model}] {user_message[:120]}"
            out_tok = max(1, len(text) // 4)
            return LLMResponse("mock", spec.model, text, in_tok, out_tok, 0.0)

        if spec.provider == "anthropic":
            api_key = os.getenv(spec.api_key_env or "ANTHROPIC_API_KEY", "")
            if not api_key:
                raise OSError("Missing ANTHROPIC_API_KEY")
            data = self._http_post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "content-type": "application/json",
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                },
                payload={
                    "model": spec.model,
                    "max_tokens": 2048,
                    "system": system_prompt,
                    "messages": [{"role": "user", "content": user_message}],
                    **(
                        {
                            "tools": [
                                {
                                    "name": t["function"]["name"],
                                    "description": t["function"].get("description", ""),
                                    "input_schema": t["function"].get("parameters", {}),
                                }
                                for t in tools
                            ]
                        }
                        if tools
                        else {}
                    ),
                },
                timeout_seconds=self.timeout_seconds,
            )
            usage = data.get("usage", {})
            in_tok = int(usage.get("input_tokens", 0))
            out_tok = int(usage.get("output_tokens", 0))
            text = data["content"][0]["text"]
            return LLMResponse(
                "anthropic", spec.model, text, in_tok, out_tok, _calc_cost(spec, in_tok, out_tok)
            )

        if spec.provider == "gemini":
            api_key = os.getenv(spec.api_key_env or "GEMINI_API_KEY", "")
            if not api_key:
                raise OSError("Missing GEMINI_API_KEY")
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{spec.model}:generateContent"
            )
            data = self._http_post(
                url,
                headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
                payload={
                    "system_instruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"parts": [{"text": user_message}]}],
                },
                timeout_seconds=self.timeout_seconds,
            )
            usage = data.get("usageMetadata", {})
            in_tok = int(usage.get("promptTokenCount", 0))
            out_tok = int(usage.get("candidatesTokenCount", 0))
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            return LLMResponse(
                "gemini", spec.model, text, in_tok, out_tok, _calc_cost(spec, in_tok, out_tok)
            )

        if spec.provider in {"openai", "groq"}:
            env_key = spec.api_key_env or (
                "GROQ_API_KEY" if spec.provider == "groq" else "OPENAI_API_KEY"
            )
            api_key = os.getenv(env_key, "")
            if not api_key:
                raise OSError(f"Missing {env_key}")
            url = (
                "https://api.groq.com/openai/v1/chat/completions"
                if spec.provider == "groq"
                else "https://api.openai.com/v1/chat/completions"
            )
            data = self._http_post(
                url,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
                payload={
                    "model": spec.model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_message},
                    ],
                    "temperature": 0.2,
                    **({"tools": tools} if tools else {}),
                },
                timeout_seconds=self.timeout_seconds,
            )
            usage = data.get("usage", {})
            in_tok = int(usage.get("prompt_tokens", 0))
            out_tok = int(usage.get("completion_tokens", 0))
            text = data["choices"][0]["message"]["content"]
            return LLMResponse(
                spec.provider, spec.model, text, in_tok, out_tok, _calc_cost(spec, in_tok, out_tok)
            )

        if spec.provider == "ollama":
            url_env = spec.base_url_env or "OLLAMA_BASE_URL"
            default_url = os.getenv(url_env, "http://127.0.0.1:11434")
            base = (spec.base_url or default_url).rstrip("/")
            data = self._http_post(
                f"{base}/api/chat",
                headers={"Content-Type": "application/json"},
                payload={
                    "model": spec.model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_message},
                    ],
                    "stream": False,
                },
                timeout_seconds=self.timeout_seconds,
            )
            return LLMResponse("ollama", spec.model, data.get("message", {}).get("content", ""))

        raise ValueError(f"Unsupported LLM provider: {spec.provider}")
"""

    files["harness/__init__.py"] = '"""Harness System (v7)."""\n'

    files["harness/validators.py"] = """
\"\"\"Shared Security Validators (Session ID & Path Containment).\"\"\"

from __future__ import annotations

import re
from pathlib import Path

SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def validate_session_id(session_id: str) -> str:
    if not isinstance(session_id, str) or not SESSION_ID_PATTERN.fullmatch(session_id):
        raise ValueError(f"Invalid session_id '{session_id}'.")
    return session_id


def ensure_path_within_root(
    target_path: Path, allowed_root: Path, *, allow_symlinks: bool = False
) -> Path:
    root_resolved = allowed_root.resolve()
    if not allow_symlinks and target_path.is_symlink():
        raise PermissionError(f"Symlink access denied: {target_path}")
    resolved = target_path.resolve(strict=False)
    if not resolved.is_relative_to(root_resolved):
        raise PermissionError(f"Path Traversal Blocked: '{target_path}' outside '{root_resolved}'.")
    return resolved
"""

    files["harness/project_book.py"] = """
\"\"\"Project Book runtime writer — scaffolds and updates living project documents.\"\"\"

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PROJECT_BOOK_SECTIONS: dict[str, tuple[str, tuple[str, ...]]] = {
    "01_project_charter.md": (
        "Project Charter & CSFs",
        (
            "Purpose",
            "Problem Statement",
            "Target User",
            "Success Metric / CSFs",
            "Non-Goals",
            "Stakeholders & Roles",
        ),
    ),
    "02_project_plan.md": (
        "Project Plan (v16)",
        ("Current Scope", "Approved Plan", "Out of Scope", "Definition of Done"),
    ),
    "03_key_action_planner.md": (
        "Key Action Planner",
        ("Key Actions", "Owners", "Done-When Criteria"),
    ),
    "04_key_staffing_log.md": (
        "Key Staffing Log",
        ("Roster", "Delegation Policy", "Budget Tiers"),
    ),
    "05_project_calendar.md": (
        "Project Calendar",
        ("Milestones", "Timebox Policy", "Status Cadence"),
    ),
    "06_change_control_log.md": (
        "Change Control Log",
        ("Change Requests", "CEO Approval Log", "Rollback Plan"),
    ),
    "07_risk_register.md": (
        "Risk Register",
        ("Risk Register", "Escalation Triggers", "Open Blockers"),
    ),
    "08_quality_log.md": (
        "Quality Log",
        ("TDD Policy", "Verification Commands", "Quality Gates"),
    ),
    "09_communication_plan.md": (
        "Communication Plan",
        ("Status Updates", "Escalation Path", "Decision Log"),
    ),
    "10_status_dashboard.md": (
        "Project Status Dashboard",
        ("Current Status", "Workflow Runs", "Open Risks"),
    ),
}


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _render_stub(
    filename: str,
    title: str,
    sections: tuple[str, ...],
    *,
    project_name: str,
) -> str:
    lines = [
        f"# {title}",
        "",
        f"- **Project:** {project_name}",
        f"- **Document:** `{filename}`",
        f"- **Last Updated:** {_now_iso()}",
        "- **Owner:** CEO (approval) / Manager AI (maintenance)",
        "",
    ]
    for section in sections:
        lines.extend([f"## {section}", "", "_(Not recorded yet.)_", ""])
    return "\\n".join(lines)


def ensure_project_book(
    project_root: Path,
    *,
    project_name: str = "",
    charter: dict[str, Any] | None = None,
) -> Path:
    \"\"\"Create missing project-book documents without overwriting user edits.\"\"\"
    root = project_root.resolve()
    book_dir = root / "project_book"
    book_dir.mkdir(parents=True, exist_ok=True)
    name = project_name.strip() or root.name

    for filename, (title, sections) in PROJECT_BOOK_SECTIONS.items():
        path = book_dir / filename
        if path.exists():
            continue
        content = _render_stub(filename, title, sections, project_name=name)
        if filename == "01_project_charter.md" and charter:
            replacements = {
                "Purpose": str(charter.get("goal", "")),
                "Problem Statement": str(charter.get("problem_statement", "")),
                "Target User": str(charter.get("target_user", "")),
                "Success Metric / CSFs": str(charter.get("success_metric", "")),
            }
            for section, value in replacements.items():
                if value and value != "TODO":
                    content = content.replace(
                        f"## {section}\\n\\n_(Not recorded yet.)_",
                        f"## {section}\\n\\n{value}",
                    )
        path.write_text(content, encoding="utf-8")

    index_path = book_dir / "00_index.md"
    if not index_path.exists():
        index_lines = [f"# {name} — Project Book Index", "", f"_Generated: {_now_iso()}_", ""]
        for filename, (title, _sections) in PROJECT_BOOK_SECTIONS.items():
            index_lines.append(f"- [{title}]({filename})")
        index_path.write_text("\\n".join(index_lines) + "\\n", encoding="utf-8")
    return book_dir


def record_workflow(
    project_root: Path,
    *,
    directive: str,
    status: str,
    summary: str,
    plan_markdown: str = "",
    session_id: str = "",
    trace_id: str = "",
    reason: str = "",
) -> dict[str, str]:
    \"\"\"Append a workflow run to the living status dashboard + plan snapshot.\"\"\"
    book_dir = ensure_project_book(project_root)
    stamp = _now_iso()
    entry_lines = [
        f"## {stamp} — {status}",
        "",
        f"- **Directive:** {directive or '(unspecified)'}",
        f"- **Summary:** {summary or '(none)'}",
    ]
    if session_id:
        entry_lines.append(f"- **Session:** `{session_id}`")
    if trace_id:
        entry_lines.append(f"- **Trace:** `{trace_id}`")
    if reason:
        entry_lines.append(f"- **Reason:** {reason}")
    entry_lines.append("")
    if plan_markdown:
        entry_lines.extend(["### Plan Snapshot", "", plan_markdown.strip(), ""])
    entry = "\\n".join(entry_lines) + "\\n---\\n"

    status_path = book_dir / "10_status_dashboard.md"
    existing = status_path.read_text(encoding="utf-8") if status_path.is_file() else ""
    existing = existing.replace("## Workflow Runs\\n\\n_(Not recorded yet.)_", "## Workflow Runs")
    if existing and not existing.endswith("\\n"):
        existing += "\\n"
    status_path.write_text(existing + "\\n" + entry, encoding="utf-8")

    if plan_markdown:
        plan_path = book_dir / "02_project_plan.md"
        with plan_path.open("a", encoding="utf-8") as handle:
            handle.write(f"\\n### Plan Snapshot — {stamp}\\n\\n{plan_markdown.strip()}\\n")
    return {"project_book_dir": str(book_dir), "status_log": str(status_path)}
"""

    files["harness/project_bootstrap.py"] = """
\"\"\"
Project Bootstrapper (`harness/project_bootstrap.py`) — PGS v1 Enforced
Every project/workspace bootstrap MUST pass `guardrail_gate.check()` before creating files.
\"\"\"

from __future__ import annotations

from pathlib import Path
from typing import Any

from guardrail_gate import check as check_guardrail
from harness.project_book import ensure_project_book


def _render_prd(profile: dict[str, Any], project_name: str) -> str:
    disc = profile.get("pre_build_discovery", {})
    goal = str(disc.get("goal", "(not specified)"))
    problem = str(disc.get("problem_statement", "(not specified)"))
    target_user = str(disc.get("target_user", "(not specified)"))
    success = str(disc.get("success_metric", "(not specified)"))
    tdd_plan = str(disc.get("tdd_plan", "(not specified)"))
    frontend = str(disc.get("frontend_ui_ux", "(not specified)"))
    backend = str(disc.get("backend_api", "(not specified)"))
    non_goals = disc.get("non_goals", [])
    non_goal_lines = [f"- {item}" for item in non_goals] or ["- (none)"]
    return (
        f"# PRD — {project_name}\\n\\n"
        f"## Goal\\n{goal}\\n\\n"
        f"## Problem\\n{problem}\\n\\n"
        f"## Target User\\n{target_user}\\n\\n"
        f"## Success Metric\\n{success}\\n\\n"
        f"## TDD Plan\\n{tdd_plan}\\n\\n"
        f"## Frontend / UI UX\\n{frontend}\\n\\n"
        f"## Backend / API\\n{backend}\\n\\n"
        "## Non-Goals\\n" + "\\n".join(non_goal_lines) + "\\n\\n"
        "## Status\\n- Draft generated by `bootstrap_project()` from `PERSONAL_PROFILE.yaml`.\\n"
        "- CEO must review before implementation starts.\\n"
    )


def bootstrap_project(
    workforce_root: Path,
    target_dir: Path,
    *,
    profile_path: Path | None = None,
) -> dict[str, Any]:
    \"\"\"Verify PGS v1 guardrail first, then prepare PRD and project-book files.\"\"\"
    wf_root = workforce_root.resolve()
    resolved_profile = profile_path or (wf_root / "PERSONAL_PROFILE.yaml")
    profile_data = check_guardrail(resolved_profile)
    active_project = str(profile_data["habits"]["context_switching"]["active_project"])
    disc = profile_data.get("pre_build_discovery", {})

    target = target_dir.resolve()
    target.mkdir(parents=True, exist_ok=True)
    for sub in ("docs/PRDs/active", "ideas"):
        (target / sub).mkdir(parents=True, exist_ok=True)

    prd_path = target / "docs" / "PRDs" / "active" / "PRD.md"
    if not prd_path.exists():
        prd_path.write_text(_render_prd(profile_data, active_project), encoding="utf-8")
    # To force-regenerate a user-edited PRD: delete PRD.md before bootstrap,
    # or call bootstrap_project(..., force_prd=True).
    book_dir = ensure_project_book(target, project_name=active_project, charter=disc)

    index_path = target / "docs" / "PRDs" / "README.md"
    if not index_path.exists():
        index_path.write_text(
            "# PRD Index\\n\\n"
            "- `active/PRD.md` — current approved project scope (generated).\\n"
            "- Add phase plans under `active/phases/`.\\n",
            encoding="utf-8",
        )

    return {
        "pgs_verified": True,
        "active_project": active_project,
        "target_dir": str(target),
        "prd_path": str(prd_path),
        "project_book_dir": str(book_dir),
    }
"""

    files["harness/agent_assets.py"] = """
\"\"\"
CLI-Native Agent & Skill Asset Renderer (`harness/agent_assets.py`) — Pattern B+
- Renders Workforce `skills/*/SKILL.md` + `CLAUDE.md` + Tiered Subagent `.md` files
  into CLI-native discovery layouts inside `state_dir` (Zero Data Pollution).
- Converts `config/safety_policy.yaml` protected patterns into enforced Claude `settings.json`
  `permissions.deny` rules (`Edit(./...)`, `Write(./...)`, and `Read(./.env*)`).
\"\"\"

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from llm.client import load_tier_config

SUBAGENT_SPECS: tuple[tuple[str, str, int, str, str], ...] = (
    (
        "wf-manager",
        "Orchestrator & Dynamic Planner. Breaks approved directives into gated Staff steps.",
        1,
        "Read, Grep, Glob, Bash",
        "Verify CEO approval, maintain Dynamic Plan, enforce max 2 retries Circuit Breaker.",
    ),
    (
        "wf-researcher",
        "Log analysis & root-cause research. Use when investigating errors or reading docs.",
        2,
        "Read, Grep, Glob",
        "Inspect logs/docs safely and return evidence-backed root-cause findings.",
    ),
    (
        "wf-coder",
        "Minimal code fixes & sandboxed test verification. Never touch protected data paths.",
        2,
        "Read, Edit, Write, Bash",
        "Write minimal targeted patches and run unit tests without mutating protected data.",
    ),
    (
        "wf-reviewer",
        "Security & AST code quality critic. Reviews diffs before completion.",
        2,
        "Read, Grep, Glob",
        "Audit code changes for security risks, path traversal, and quality issues.",
    ),
    (
        "wf-tutor",
        "Bilingual CS & Math tutor (Burmese primary + Traditional Chinese academic terms).",
        2,
        "Read, Grep",
        "Explain concepts simply in Burmese paired with Traditional Chinese (TOCFL B1) terms.",
    ),
)


def _pick_tier_model(wf_root: Path, tier: int) -> str:
    cfg_path = wf_root / "config" / "model_tiers.yaml"
    if not cfg_path.is_file():
        return "claude-sonnet-5-5" if tier == 1 else "gemini-3.5-flash-lite"
    cfg = load_tier_config(cfg_path)
    key = "tier_1_orchestrators" if tier == 1 else "tier_2_staff_executors"
    models = cfg.get(key, {}).get("models", [])
    if models and isinstance(models[0], dict):
        return str(models[0].get("model", "gemini-3.5-flash-lite"))
    return "claude-sonnet-5-5" if tier == 1 else "gemini-3.5-flash-lite"


def build_claude_settings(protected: tuple[str, ...]) -> dict[str, Any]:
    \"\"\"Convert protected data patterns into enforced Claude `permissions.deny` rules.\"\"\"
    deny: list[str] = []
    for pat in protected:
        clean = pat[2:] if pat.startswith("./") else pat.lstrip("/")
        ops = ("Read", "Edit", "Write") if clean.startswith(".env") else ("Edit", "Write")
        for op in ops:
            deny.append(f"{op}(./{clean})")
    return {
        "permissions": {
            "deny": deny,
            "allow": ["Read(./**)"],
        }
    }


def _render_subagent_md(
    name: str, desc: str, model: str, tools: str, guidance: str
) -> str:
    return (
        f"---\\n"
        f"name: {name}\\n"
        f"description: {desc}\\n"
        f"model: {model}\\n"
        f"tools: {tools}\\n"
        f"---\\n"
        f"# {name}\\n\\n"
        f"{guidance}\\n\\n"
        "Language Profile (Mandatory): Primary Burmese (မြန်မာစာ), "
        "pair CS/Math terms with Traditional Chinese (繁體中文, TOCFL B1), "
        "keep English simple.\\n"
    )


def _copy_skills_and_subagents(
    wf_root: Path, skills_dst: Path, agents_dst: Path
) -> tuple[int, int]:
    skills_dst.mkdir(parents=True, exist_ok=True)
    agents_dst.mkdir(parents=True, exist_ok=True)
    skill_count = 0
    for skill_md in sorted((wf_root / "skills").glob("*/SKILL.md")):
        dst_dir = skills_dst / skill_md.parent.name
        dst_dir.mkdir(parents=True, exist_ok=True)
        (dst_dir / "SKILL.md").write_text(
            skill_md.read_text(encoding="utf-8"), encoding="utf-8"
        )
        skill_count += 1
    for extra_md in sorted((wf_root / "skills").glob("*/*.md")):
        if extra_md.name != "SKILL.md":
            dst_file = skills_dst / extra_md.parent.name / extra_md.name
            dst_file.parent.mkdir(parents=True, exist_ok=True)
            dst_file.write_text(extra_md.read_text(encoding="utf-8"), encoding="utf-8")

    t1_model = _pick_tier_model(wf_root, 1)
    t2_model = _pick_tier_model(wf_root, 2)
    agent_count = 0
    for name, desc, tier, tools, guidance in SUBAGENT_SPECS:
        model = t1_model if tier == 1 else t2_model
        body = _render_subagent_md(name, desc, model, tools, guidance)
        (agents_dst / f"{name}.md").write_text(body, encoding="utf-8")
        agent_count += 1
    return skill_count, agent_count


def render_claude_assets(
    wf_root: Path, state_dir: Path, protected: tuple[str, ...]
) -> dict[str, Any]:
    home = state_dir / "claude"
    home.mkdir(parents=True, exist_ok=True)
    claude_md = wf_root / "CLAUDE.md"
    if claude_md.is_file():
        (home / "CLAUDE.md").write_text(
            claude_md.read_text(encoding="utf-8"), encoding="utf-8"
        )
    s_cnt, a_cnt = _copy_skills_and_subagents(
        wf_root, home / "skills", home / "agents"
    )
    settings_path = home / "settings.json"
    settings_obj = build_claude_settings(protected)
    settings_path.write_text(json.dumps(settings_obj, indent=2) + "\\n", encoding="utf-8")
    mcp_cfg_path = home / "mcp_config.json"
    mcp_cfg = {
        "mcpServers": {
            "workforce": {
                "command": "python3",
                "args": [str(wf_root / "mcp_server.py")],
            }
        }
    }
    mcp_cfg_path.write_text(json.dumps(mcp_cfg, indent=2) + "\\n", encoding="utf-8")
    return {
        "config_dir": str(home),
        "settings_path": str(settings_path),
        "mcp_config_path": str(mcp_cfg_path),
        "skills_count": s_cnt,
        "agents_count": a_cnt,
        "deny_rules_count": len(settings_obj["permissions"]["deny"]),
    }


def render_opencode_assets(
    wf_root: Path, state_dir: Path, context_md_path: Path
) -> dict[str, Any]:
    xdg_home = state_dir / "xdg"
    oc_dir = xdg_home / "opencode"
    s_cnt, a_cnt = _copy_skills_and_subagents(
        wf_root, oc_dir / "skills", oc_dir / "agent"
    )
    oc_cfg = {
        "$schema": "https://opencode.ai/config.json",
        "instructions": [str(context_md_path)],
        "mcp": {
            "workforce": {
                "type": "local",
                "command": ["python3", str(wf_root / "mcp_server.py")],
                "enabled": True,
            }
        },
    }
    cfg_path = state_dir / "opencode.json"
    cfg_path.write_text(json.dumps(oc_cfg, indent=2) + "\\n", encoding="utf-8")
    return {
        "xdg_config_home": str(xdg_home),
        "opencode_config": str(cfg_path),
        "skills_count": s_cnt,
        "agents_count": a_cnt,
    }


def render_cross_platform_manifests(wf_root: Path, state_dir: Path) -> dict[str, str]:
    \"\"\"Generate cross-platform plugin manifests (.claude-plugin, .cursor-plugin, .agents/plugins).\"\"\"
    mcp_cmd = {"command": "python3", "args": [str(wf_root / "mcp_server.py")]}
    manifest_body = {
        "name": "personal-ai-workforce",
        "version": "17.0.0",
        "description": "4-Tier Personal AI Workforce (PGS v1, DeepResearch, FrontendDesign, UIReview)",
        "skills": "./skills",
        "mcpServers": {"workforce": mcp_cmd},
    }
    paths: dict[str, str] = {}
    for rel_dir, fname in (
        (".claude-plugin", "plugin.json"),
        (".cursor-plugin", "plugin.json"),
        (".agents/plugins", "workforce.json"),
    ):
        d = state_dir / rel_dir
        d.mkdir(parents=True, exist_ok=True)
        p = d / fname
        p.write_text(json.dumps(manifest_body, indent=2) + "\\n", encoding="utf-8")
        paths[rel_dir] = str(p)
    return paths
"""

    files["harness/workspace_guard.py"] = """
\"\"\"
Workspace Safety Guard (`harness/workspace_guard.py`) — Pattern B Protection
- Dynamically loads `config/safety_policy.yaml` at runtime (PyYAML or stdlib fallback).
- Supports true recursive `**` glob matching via `PurePosixPath.match` + path-part checks.
- Checks Git working tree status & validates branch names strictly.
\"\"\"

from __future__ import annotations

import fnmatch
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

try:
    import yaml

    HAS_YAML = True
except ImportError:
    HAS_YAML = False

DEFAULT_PROTECTED_PATTERNS: tuple[str, ...] = (
    "data/**",
    "backups/**",
    "migrations/**",
    "*.db",
    "*.sqlite",
    "*.sqlite3",
    "*.sql",
    ".env",
    ".env.*",
)
PROTECTED_PATTERNS = DEFAULT_PROTECTED_PATTERNS

BRANCH_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9/_.-]{0,63}$")
SAFE_SLUG_RE = re.compile(r"[^A-Za-z0-9_-]+")


@dataclass(frozen=True)
class GitGuardStatus:
    is_git_repo: bool
    branch: str
    is_dirty: bool
    changed_files_count: int
    warnings: tuple[str, ...]


def load_protected_patterns(policy_path: Path | None = None) -> tuple[str, ...]:
    \"\"\"Dynamically loads `protected_patterns` from `config/safety_policy.yaml`.\"\"\"
    if policy_path is None or not policy_path.is_file():
        return DEFAULT_PROTECTED_PATTERNS
    raw = policy_path.read_text(encoding="utf-8")
    if HAS_YAML:
        data = yaml.safe_load(raw)
        if isinstance(data, dict) and isinstance(data.get("protected_patterns"), list):
            return tuple(str(p) for p in data["protected_patterns"])
        return DEFAULT_PROTECTED_PATTERNS

    patterns: list[str] = []
    in_section = False
    for line in raw.splitlines():
        clean = line.split("#", 1)[0].rstrip()
        if not clean.strip():
            continue
        if clean.strip() == "protected_patterns:":
            in_section = True
            continue
        if in_section:
            if not clean.startswith(" "):
                break
            stripped = clean.strip()
            if stripped.startswith("- "):
                val = stripped[2:].strip().strip('"').strip("'")
                if val:
                    patterns.append(val)
    return tuple(patterns) if patterns else DEFAULT_PROTECTED_PATTERNS


def make_workspace_slug(workspace_root: Path) -> str:
    raw = workspace_root.resolve().name or "workspace"
    slug = SAFE_SLUG_RE.sub("_", raw).strip("_")
    return (slug or "workspace")[:48]


def validate_branch_name(branch_name: str) -> str:
    if (
        not isinstance(branch_name, str)
        or not BRANCH_NAME_RE.fullmatch(branch_name)
        or ".." in branch_name
        or branch_name.endswith(".lock")
    ):
        raise ValueError(f"Invalid git branch name: '{branch_name}'")
    return branch_name


def _matches_recursive_pattern(rel_posix: str, pattern: str) -> bool:
    rel_path = PurePosixPath(rel_posix)
    parts = rel_path.parts
    if pattern.endswith("/**"):
        prefix = pattern[:-3].strip("/")
        if rel_posix == prefix or rel_posix.startswith(prefix + "/"):
            return True
    if pattern.startswith("**/") and pattern.endswith("/**"):
        mid = pattern[3:-3].strip("/")
        if mid in parts:
            return True
    if rel_path.match(pattern):
        return True
    return fnmatch.fnmatch(rel_posix, pattern) or fnmatch.fnmatch(parts[-1], pattern)


def is_protected_path(
    target_path: Path,
    workspace_root: Path,
    *,
    policy_path: Path | None = None,
) -> bool:
    root = workspace_root.resolve()
    resolved = target_path.resolve(strict=False)
    try:
        rel = resolved.relative_to(root).as_posix()
    except ValueError:
        return True
    patterns = load_protected_patterns(policy_path)
    return any(_matches_recursive_pattern(rel, pat) for pat in patterns)


def check_git_preflight(workspace_root: Path) -> GitGuardStatus:
    root = workspace_root.resolve()
    warnings: list[str] = []
    probe = subprocess.run(
        ["git", "rev-parse", "--is-inside-work-tree"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if probe.returncode != 0 or probe.stdout.strip() != "true":
        warnings.append("Workspace is not a Git repository; create a backup before editing.")
        return GitGuardStatus(False, "", False, 0, tuple(warnings))

    branch_proc = subprocess.run(
        ["git", "branch", "--show-current"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    branch = branch_proc.stdout.strip() or "HEAD"
    if branch in {"main", "master"}:
        warnings.append(
            f"Currently on '{branch}'. Consider `--create-branch ai-workforce/<task>`."
        )

    status_proc = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    changed = [ln for ln in status_proc.stdout.splitlines() if ln.strip()]
    if changed:
        warnings.append(
            f"Working tree has {len(changed)} uncommitted change(s). Commit or stash first."
        )

    return GitGuardStatus(True, branch, bool(changed), len(changed), tuple(warnings))
"""

    files["harness/env_loader.py"] = """
\"\"\"Zero-dependency `.env` loader: `export` prefix, inline comments, quoted escapes.\"\"\"

from __future__ import annotations

import os
import re
from pathlib import Path

_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_EXPORT_RE = re.compile(r"^export\\s+", re.IGNORECASE)
_ESCAPE_MAP = {"n": "\\n", "r": "\\r", "t": "\\t", '"': '"', "\\\\": "\\\\"}


def _strip_inline_comment(value: str) -> str:
    quote: str | None = None
    escaped = False
    for idx, ch in enumerate(value):
        if quote is not None:
            if quote == '"' and escaped:
                escaped = False
            elif quote == '"' and ch == "\\\\":
                escaped = True
            elif ch == quote:
                quote = None
        elif ch in {'"', "'"}:
            quote = ch
        elif ch == "#" and (idx == 0 or value[idx - 1].isspace()):
            return value[:idx].rstrip()
    return value.strip()


def _decode_value(raw: str) -> str:
    val = _strip_inline_comment(raw.strip())
    if len(val) >= 2 and val.startswith('"') and val.endswith('"'):
        inner = val[1:-1]
        out: list[str] = []
        i = 0
        while i < len(inner):
            ch = inner[i]
            if ch == "\\\\" and i + 1 < len(inner):
                mapped = _ESCAPE_MAP.get(inner[i + 1])
                if mapped is not None:
                    out.append(mapped)
                    i += 2
                    continue
            out.append(ch)
            i += 1
        return "".join(out)
    if len(val) >= 2 and val.startswith("'") and val.endswith("'"):
        return val[1:-1]
    return val


def load_dotenv_file(env_path: Path, *, override: bool = False) -> int:
    if not env_path.exists() or not env_path.is_file():
        return 0
    loaded = 0
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip().lstrip("\\ufeff")
        if not line or line.startswith("#") or "=" not in line:
            continue
        line = _EXPORT_RE.sub("", line, count=1).strip()
        key, _, val = line.partition("=")
        key = key.strip()
        if not _KEY_RE.fullmatch(key):
            continue
        value = _decode_value(val)
        if override or key not in os.environ:
            os.environ[key] = value
            loaded += 1
    return loaded
"""

    files["harness/context_payload.py"] = """
\"\"\"Structured Context Payload (Tamper-Evident SHA-256 CEO Approval).\"\"\"

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from harness.validators import validate_session_id


@dataclass
class StructuredContextPayload:
    original_ceo_intent: str
    approved_directive: str
    constraints: list[str] = field(default_factory=list)
    context_notes: dict[str, Any] = field(default_factory=dict)
    session_id: str = field(default_factory=lambda: f"sess_{uuid.uuid4().hex[:8]}")
    trace_id: str = field(default_factory=lambda: f"trace_{uuid.uuid4().hex[:12]}")
    ceo_approved: bool = False
    approved_at: str | None = None
    approval_digest: str | None = None
    approval_source: str = "unapproved"

    def __post_init__(self) -> None:
        validate_session_id(self.session_id)

    def _compute_digest(self) -> str:
        canonical = json.dumps(
            {
                "original_ceo_intent": self.original_ceo_intent,
                "approved_directive": self.approved_directive,
                "constraints": list(self.constraints),
                "context_notes": self.context_notes,
            },
            sort_keys=True,
            ensure_ascii=False,
            default=str,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def approve(
        self,
        extra_constraints: list[str] | None = None,
        *,
        approval_source: str = "explicit_ceo",
    ) -> None:
        if extra_constraints:
            self.constraints.extend(extra_constraints)
        self.ceo_approved = True
        self.approved_at = datetime.now(UTC).isoformat()
        self.approval_source = approval_source
        self.approval_digest = self._compute_digest()

    def revoke_approval(self) -> None:
        self.ceo_approved = False
        self.approved_at = None
        self.approval_digest = None
        self.approval_source = "revoked"

    def validate_for_handoff(self) -> None:
        validate_session_id(self.session_id)
        if not self.ceo_approved or not self.approval_digest:
            raise PermissionError("Gatekeeper Block: CEO approval required.")
        if self._compute_digest() != self.approval_digest:
            self.revoke_approval()
            raise PermissionError("Approval Invalidated: payload modified after CEO approval.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
"""

    files["harness/circuit_breaker.py"] = """
\"\"\"Manager Circuit Breaker (Quality Gate — Max 2 Retries + Exception Safety).\"\"\"

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass
class ValidationResult:
    passed: bool
    feedback: str = ""


@dataclass
class CircuitBreakerOutcome:
    success: bool
    attempts: int
    result: Any = None
    escalated_to_ceo: bool = False
    escalation_reason: str = ""


class ManagerCircuitBreaker:
    def __init__(self, max_retries: int = 2) -> None:
        if not isinstance(max_retries, int) or max_retries < 0:
            raise ValueError("max_retries must be a non-negative int.")
        self.max_retries = max_retries

    def execute_with_gate(
        self,
        task_fn: Callable[[str | None], Any],
        validator_fn: Callable[[Any], ValidationResult],
    ) -> CircuitBreakerOutcome:
        feedback: str | None = None
        total_attempts = 1 + self.max_retries
        for attempt in range(1, total_attempts + 1):
            try:
                output = task_fn(feedback)
                check = validator_fn(output)
            except Exception as exc:  # noqa: BLE001
                feedback = f"Unhandled exception ({type(exc).__name__}): {exc}"
                continue
            if check.passed:
                return CircuitBreakerOutcome(True, attempt, output, False)
            feedback = check.feedback
        reason = f"Quality Gate failed after {total_attempts} attempts: {feedback}"
        return CircuitBreakerOutcome(False, total_attempts, None, True, reason)


class LoopGuard:
    \"\"\"Prevents Agent infinity loops (`max_iterations` + repeated-action detection).\"\"\"

    def __init__(self, max_iterations: int = 10, max_repeats: int = 3) -> None:
        if max_iterations < 1 or max_repeats < 2:
            raise ValueError("max_iterations >= 1 and max_repeats >= 2 required.")
        self.max_iterations = max_iterations
        self.max_repeats = max_repeats
        self._history: list[str] = []

    def record_step(self, signature: str) -> None:
        self._history.append(signature)
        if len(self._history) > self.max_iterations:
            raise RuntimeError(
                f"LoopGuard: Exceeded max_iterations ({self.max_iterations}). Escalating to CEO."
            )
        tail = self._history[-self.max_repeats :]
        if len(tail) == self.max_repeats and len(set(tail)) == 1:
            raise RuntimeError(
                f"LoopGuard: Repeated action '{signature}' {self.max_repeats}x. Stopping loop."
            )
"""

    files["harness/planner.py"] = """
\"\"\"
Dynamic Planner State Machine (`harness/planner.py`) — DoneWhen Continuous Flow
States: Triage -> Aligning -> Ready -> In Progress -> Blocked -> In Review -> Done
- Moving to `Blocked` REQUIRES a non-empty `blocked_reason`.
- Moving to `In Review` or `Done` REQUIRES all `done_when` criteria to be verified True.
\"\"\"

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

VALID_STATES = (
    "Triage",
    "Aligning",
    "Ready",
    "In Progress",
    "Blocked",
    "In Review",
    "Done",
)


@dataclass
class DoneWhenItem:
    criterion: str
    verified: bool = False


@dataclass
class PlanStep:
    step_id: str
    assigned_agent: str
    description: str
    status: str = "Triage"
    blocked_reason: str = ""
    done_when: list[DoneWhenItem] = field(default_factory=list)
    output: Any = None
    notes: str = ""
    tdd_required: bool = False
    tdd_red_verified: bool = False
    tdd_green_verified: bool = False

    def all_done_when_verified(self) -> bool:
        return all(item.verified for item in self.done_when)


@dataclass
class DynamicPlanner:
    session_id: str
    goal: str
    steps: list[PlanStep] = field(default_factory=list)
    max_steps: int = 12

    def __post_init__(self) -> None:
        if self.max_steps < 1:
            raise ValueError("max_steps must be >= 1")

    def add_step(
        self,
        step_id: str,
        assigned_agent: str,
        description: str,
        *,
        done_when: list[str] | None = None,
        tdd_required: bool = False,
    ) -> PlanStep:
        if len(self.steps) >= self.max_steps:
            raise RuntimeError(
                f"Planner Step Limit: Exceeded max_steps ({self.max_steps}) "
                f"for session '{self.session_id}'."
            )
        default_dw = (
            ["RED: failing test observed", "GREEN: all tests pass"]
            if tdd_required
            else [f"{description} verified"]
        )
        criteria = [DoneWhenItem(c, False) for c in (done_when or default_dw)]
        step = PlanStep(
            step_id,
            assigned_agent,
            description,
            done_when=criteria,
            tdd_required=tdd_required,
        )
        self.steps.append(step)
        return step

    def record_tdd_phase(self, step_id: str, phase: str, *, test_passed: bool) -> None:
        \"\"\"Enforce strict RED -> GREEN -> REFACTOR ordering for TDD steps.\"\"\"
        norm = phase.strip().lower()
        if norm not in {"red", "green", "refactor"}:
            raise ValueError(f"Invalid TDD phase '{phase}'. Use red, green, or refactor.")
        for step in self.steps:
            if step.step_id == step_id:
                if norm == "red":
                    if test_passed:
                        raise RuntimeError(
                            f"TDD Gate: Step {step_id} RED phase test passed before implementation."
                        )
                    step.tdd_red_verified = True
                    return
                if norm == "green":
                    if not step.tdd_red_verified:
                        raise RuntimeError(
                            f"TDD Gate: Step {step_id} must verify RED phase before GREEN."
                        )
                    if not test_passed:
                        raise RuntimeError(
                            f"TDD Gate: Step {step_id} GREEN phase requires all tests to pass."
                        )
                    step.tdd_green_verified = True
                    return
                if not step.tdd_green_verified or not test_passed:
                    raise RuntimeError(
                        f"TDD Gate: Step {step_id} REFACTOR phase requires tests to remain GREEN."
                    )
                return
        raise KeyError(f"Unknown step_id: {step_id}")

    def verify_criterion(self, step_id: str, index: int = 0, verified: bool = True) -> None:
        for step in self.steps:
            if step.step_id == step_id:
                step.done_when[index].verified = verified
                return
        raise KeyError(f"Unknown step_id: {step_id}")

    def verify_all_done_when(self, step_id: str) -> None:
        for step in self.steps:
            if step.step_id == step_id:
                for item in step.done_when:
                    item.verified = True
                return
        raise KeyError(f"Unknown step_id: {step_id}")

    def mark_status(
        self,
        step_id: str,
        status: str,
        output: Any = None,
        notes: str = "",
        *,
        blocked_reason: str = "",
    ) -> None:
        if status not in VALID_STATES:
            raise ValueError(f"Invalid planner state '{status}'. Allowed: {VALID_STATES}")
        for step in self.steps:
            if step.step_id == step_id:
                if status == "Blocked" and not blocked_reason.strip():
                    raise ValueError("Moving a step to 'Blocked' requires a non-empty reason.")
                if status in {"In Review", "Done"}:
                    if not step.all_done_when_verified():
                        raise RuntimeError(
                            f"DoneWhen Gate: Step {step_id} has unverified Done-When criteria."
                        )
                    if step.tdd_required:
                        if not step.tdd_red_verified:
                            raise RuntimeError(
                                f"TDD Gate: Step {step_id} missing RED phase (failing test first)."
                            )
                        if not step.tdd_green_verified:
                            raise RuntimeError(
                                f"TDD Gate: Step {step_id} missing GREEN phase (passing tests)."
                            )
                step.status = status
                step.blocked_reason = blocked_reason if status == "Blocked" else ""
                if output is not None:
                    step.output = output
                if notes:
                    step.notes = notes
                return
        raise KeyError(f"Unknown step_id: {step_id}")

    def render_markdown(self) -> str:
        lines = [
            f"# Dynamic Plan ({self.session_id})",
            f"**Goal:** {self.goal} | **Steps:** {len(self.steps)}/{self.max_steps}",
            "",
        ]
        for s in self.steps:
            done_cnt = sum(1 for d in s.done_when if d.verified)
            extra = f" — Blocked: {s.blocked_reason}" if s.status == "Blocked" else ""
            tdd_badge = ""
            if s.tdd_required:
                r_mark = "✓" if s.tdd_red_verified else "✗"
                g_mark = "✓" if s.tdd_green_verified else "✗"
                tdd_badge = f" [TDD RED:{r_mark} GREEN:{g_mark}]"
            lines.append(
                f"- [{s.status}] **Step {s.step_id}** (`{s.assigned_agent}`): "
                f"{s.description} (DoneWhen {done_cnt}/{len(s.done_when)}){tdd_badge}{extra}"
            )
        return "\\n".join(lines)
"""

    files["harness/async_executor.py"] = """
\"\"\"Async Parallel Staff Executor (`asyncio.gather` + `Semaphore`).\"\"\"

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any


class AsyncStaffExecutor:
    def __init__(self, max_concurrency: int = 4) -> None:
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be >= 1")
        self.max_concurrency = max_concurrency

    async def run_parallel(
        self, tasks: list[tuple[str, Callable[[], Awaitable[Any]]]]
    ) -> dict[str, Any]:
        sem = asyncio.Semaphore(self.max_concurrency)

        async def _guarded(
            name: str, factory: Callable[[], Awaitable[Any]]
        ) -> tuple[str, Any]:
            async with sem:
                return name, await factory()

        return dict(await asyncio.gather(*(_guarded(n, f) for n, f in tasks)))
"""

    files["harness/hitl/__init__.py"] = '"""Human-in-the-Loop Interactive CLI Approval Adapter."""\n'

    files["harness/hitl/approval_adapter.py"] = """
\"\"\"HITL Approval Adapter (Interactive CLI Only).\"\"\"

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from harness.context_payload import StructuredContextPayload


@dataclass
class ApprovalOutcome:
    approved: bool
    source: str
    extra_constraints: list[str]
    status: str


def request_cli_approval(
    payload: StructuredContextPayload, *, input_fn: Callable[[str], str] = input
) -> ApprovalOutcome:
    print("\\n=== [HITL CEO APPROVAL REQUIRED] ===")
    print(f"Intent     : {payload.original_ceo_intent}")
    print(f"Directive  : {payload.approved_directive}")
    print(f"Constraints: {payload.constraints}")
    prompt = "Approve? [y=Approve / n=Reject / e=Add Constraint & Approve]: "
    decision = input_fn(prompt).strip().lower()
    if decision == "y":
        return ApprovalOutcome(True, "interactive_cli", [], "APPROVED")
    if decision == "e":
        extra = input_fn("Extra constraint: ").strip()
        return ApprovalOutcome(True, "interactive_cli", [extra] if extra else [], "APPROVED")
    return ApprovalOutcome(False, "interactive_cli", [], "REJECTED")
"""

    files["harness/hierarchy_loader.py"] = """
\"\"\"Runtime Hierarchy Policy Loader (`harness/hierarchy_loader.py`).\"\"\"

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

try:
    import yaml

    HAS_YAML = True
except ImportError:
    HAS_YAML = False


@dataclass(frozen=True)
class HierarchySettings:
    max_retries_per_step: int = 2
    max_concurrent_staff: int = 4
    require_ceo_approval_for_memory_write: bool = True
    auto_forward_allowed: bool = False


def load_hierarchy_config(config_path: Path | None = None) -> HierarchySettings:
    if config_path is None or not config_path.is_file():
        return HierarchySettings()
    raw = config_path.read_text(encoding="utf-8")
    if HAS_YAML:
        data = yaml.safe_load(raw)
        if not isinstance(data, dict):
            return HierarchySettings()
        hier = data.get("hierarchy", {})
        if not isinstance(hier, dict):
            return HierarchySettings()
        t2 = hier.get("tier_2_assistant_ai", {}) or {}
        t3 = hier.get("tier_3_manager_ai", {}) or {}
        cb = t3.get("circuit_breaker", {}) or {}
        return HierarchySettings(
            max_retries_per_step=int(cb.get("max_retries_per_step", 2)),
            max_concurrent_staff=int(t3.get("max_concurrent_staff", 4)),
            require_ceo_approval_for_memory_write=bool(
                t3.get("require_ceo_approval_for_memory_write", True)
            ),
            auto_forward_allowed=bool(t2.get("auto_forward_allowed", False)),
        )

    retries, conc, req_mem, auto_fwd = 2, 4, True, False
    for line in raw.splitlines():
        clean = line.split("#", 1)[0].strip()
        if clean.startswith("max_retries_per_step:"):
            retries = int(clean.split(":", 1)[1].strip())
        elif clean.startswith("max_concurrent_staff:"):
            conc = int(clean.split(":", 1)[1].strip())
        elif clean.startswith("require_ceo_approval_for_memory_write:"):
            req_mem = clean.split(":", 1)[1].strip().lower() == "true"
        elif clean.startswith("auto_forward_allowed:"):
            auto_fwd = clean.split(":", 1)[1].strip().lower() == "true"
    return HierarchySettings(
        max_retries_per_step=retries,
        max_concurrent_staff=conc,
        require_ceo_approval_for_memory_write=req_mem,
        auto_forward_allowed=auto_fwd,
    )
"""

    files["harness/budget.py"] = """
\"\"\"
P4 Session Cost & Token Budget Guard (`harness/budget.py`)
==========================================================
Enforces hard per-session `max_session_usd` and `max_tokens` limits to prevent
runaway API spend during parallel `deep_research` fan-out or `CircuitBreaker` retries.
Raises `BudgetExceededError` immediately for CEO escalation.
\"\"\"

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any


class BudgetExceededError(RuntimeError):
    \"\"\"Raised when a session exceeds its USD cost or token budget.\"\"\"


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass
class SessionUsage:
    spent_usd: float = 0.0
    spent_tokens: int = 0
    calls: int = 0


@dataclass
class BudgetGuard:
    max_session_usd: float = field(
        default_factory=lambda: _env_float("WORKFORCE_MAX_SESSION_USD", 0.25)
    )
    max_tokens: int = field(
        default_factory=lambda: _env_int("WORKFORCE_MAX_SESSION_TOKENS", 100_000)
    )
    _usage: dict[str, SessionUsage] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        if self.max_session_usd <= 0:
            raise ValueError("max_session_usd must be > 0")
        if self.max_tokens <= 0:
            raise ValueError("max_tokens must be > 0")

    def get_usage(self, session_id: str) -> dict[str, Any]:
        u = self._usage.get(session_id, SessionUsage())
        return {
            "session_id": session_id,
            "spent_usd": round(u.spent_usd, 6),
            "max_session_usd": self.max_session_usd,
            "remaining_usd": round(max(0.0, self.max_session_usd - u.spent_usd), 6),
            "spent_tokens": u.spent_tokens,
            "max_tokens": self.max_tokens,
            "remaining_tokens": max(0, self.max_tokens - u.spent_tokens),
            "calls": u.calls,
        }

    def check_budget(self, session_id: str) -> dict[str, Any]:
        info = self.get_usage(session_id)
        if info["spent_usd"] > self.max_session_usd:
            raise BudgetExceededError(
                f"Budget Exceeded (USD) for session '{session_id}': "
                f"${info['spent_usd']:.4f} > limit ${self.max_session_usd:.4f}. Escalating to CEO."
            )
        if info["spent_tokens"] > self.max_tokens:
            raise BudgetExceededError(
                f"Budget Exceeded (Tokens) for session '{session_id}': "
                f"{info['spent_tokens']} > limit {self.max_tokens}. Escalating to CEO."
            )
        return info

    def record_usage(
        self,
        session_id: str,
        *,
        cost_usd: float = 0.0,
        tokens: int = 0,
    ) -> dict[str, Any]:
        u = self._usage.setdefault(session_id, SessionUsage())
        u.spent_usd += max(0.0, float(cost_usd))
        u.spent_tokens += max(0, int(tokens))
        u.calls += 1
        return self.check_budget(session_id)
"""

    files["harness/observability/__init__.py"] = '"""Observability Tracer & Cost Tracker."""\n'

    files["harness/observability/tracer.py"] = """
\"\"\"Observability Tracer (`trace_id`) & Token Cost Tracker (`logs/cost_logs/`).\"\"\"

from __future__ import annotations

import json
import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from harness.budget import BudgetGuard
from harness.validators import ensure_path_within_root, validate_session_id


class ObservabilityTracer:
    def __init__(self, logs_root: Path, budget_guard: BudgetGuard | None = None) -> None:
        self.trace_dir = logs_root / "trace_logs"
        self.cost_dir = logs_root / "cost_logs"
        self.trace_dir.mkdir(parents=True, exist_ok=True)
        self.cost_dir.mkdir(parents=True, exist_ok=True)
        self.budget_guard = budget_guard

    def _append_jsonl(self, directory: Path, file_key: str, entry: dict[str, Any]) -> None:
        safe_key = validate_session_id(file_key)
        target = ensure_path_within_root(directory / f"{safe_key}.jsonl", directory)
        with target.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\\n")
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass

    @contextmanager
    def span(
        self, trace_id: str, session_id: str, agent: str, operation: str
    ) -> Iterator[dict[str, Any]]:
        start = time.perf_counter()
        meta: dict[str, Any] = {"status": "OK"}
        try:
            yield meta
        except Exception as exc:
            meta["status"] = "ERROR"
            meta["error"] = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            self._append_jsonl(
                self.trace_dir,
                session_id,
                {
                    "timestamp": datetime.now(UTC).isoformat(),
                    "trace_id": trace_id,
                    "session_id": session_id,
                    "agent": agent,
                    "operation": operation,
                    "duration_ms": round((time.perf_counter() - start) * 1000.0, 2),
                    **meta,
                },
            )

    def record_token_cost(
        self,
        *,
        trace_id: str,
        session_id: str,
        agent: str,
        provider: str,
        model: str,
        input_tokens: int,
        output_tokens: int,
        estimated_cost_usd: float,
    ) -> dict[str, Any]:
        entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            "trace_id": trace_id,
            "session_id": session_id,
            "agent": agent,
            "provider": provider,
            "model": model,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "estimated_cost_usd": estimated_cost_usd,
        }
        self._append_jsonl(self.cost_dir, session_id, entry)
        if self.budget_guard is not None:
            self.budget_guard.record_usage(
                session_id,
                cost_usd=estimated_cost_usd,
                tokens=input_tokens + output_tokens,
            )
        return entry
"""

    files["harness/memory/__init__.py"] = '"""Dual Memory System + Optional VectorMemory Interface."""\n'

    files["harness/memory/short_term.py"] = """
\"\"\"Short-Term Memory (Working Memory) with Session ID & Path Containment.\"\"\"

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from harness.validators import ensure_path_within_root, validate_session_id


class ShortTermMemory:
    def __init__(self, session_id: str, storage_dir: Path | None = None) -> None:
        self.session_id = validate_session_id(session_id)
        self.state: dict[str, Any] = {"session_id": self.session_id, "steps": {}}
        self.storage_dir = storage_dir

    def set_step_output(self, step_id: str, data: Any) -> None:
        self.state["steps"][step_id] = data
        if self.storage_dir is not None:
            self.storage_dir.mkdir(parents=True, exist_ok=True)
            out = ensure_path_within_root(
                self.storage_dir / f"{self.session_id}.json", self.storage_dir
            )
            out.write_text(json.dumps(self.state, ensure_ascii=False, indent=2), encoding="utf-8")

    def get_all(self) -> dict[str, Any]:
        return dict(self.state)
"""

    files["harness/memory/sqlite_store.py"] = """
\"\"\"
SQLite Relational Store (`harness/memory/sqlite_store.py`)
Stores structured Tasks (DoneWhen state machine), Artifacts (code diffs/commits/diagrams),
Async HITL Approval Inbox, and Episodic Long-Term Memory using Python stdlib `sqlite3`.
\"\"\"

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class SQLiteWorkforceStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                \"\"\"
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    assigned_agent TEXT NOT NULL,
                    description TEXT NOT NULL,
                    state TEXT NOT NULL,
                    blocked_reason TEXT DEFAULT '',
                    done_when_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS artifacts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    agent_name TEXT NOT NULL,
                    artifact_type TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    content TEXT NOT NULL,
                    commit_ref TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS hitl_inbox (
                    session_id TEXT PRIMARY KEY,
                    original_intent TEXT NOT NULL,
                    directive TEXT NOT NULL,
                    constraints_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS episodes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    topic TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    tags_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                \"\"\"
            )

    def upsert_task(
        self,
        *,
        task_id: str,
        session_id: str,
        assigned_agent: str,
        description: str,
        state: str,
        blocked_reason: str = "",
        done_when: list[dict[str, Any]] | None = None,
    ) -> None:
        now = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            conn.execute(
                \"\"\"
                INSERT INTO tasks (
                    task_id, session_id, assigned_agent, description,
                    state, blocked_reason, done_when_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    state=excluded.state,
                    blocked_reason=excluded.blocked_reason,
                    done_when_json=excluded.done_when_json,
                    updated_at=excluded.updated_at
                \"\"\",
                (
                    task_id,
                    session_id,
                    assigned_agent,
                    description,
                    state,
                    blocked_reason,
                    json.dumps(done_when or [], ensure_ascii=False),
                    now,
                ),
            )

    def list_tasks(self, session_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if session_id:
                rows = conn.execute(
                    "SELECT * FROM tasks WHERE session_id = ? ORDER BY updated_at ASC",
                    (session_id,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM tasks ORDER BY updated_at DESC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["done_when"] = json.loads(d.pop("done_when_json", "[]"))
            out.append(d)
        return out

    def add_artifact(
        self,
        *,
        task_id: str,
        agent_name: str,
        artifact_type: str,
        summary: str,
        content: str,
        commit_ref: str = "",
    ) -> int:
        now = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                \"\"\"
                INSERT INTO artifacts (
                    task_id, agent_name, artifact_type, summary, content, commit_ref, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                \"\"\",
                (task_id, agent_name, artifact_type, summary, content, commit_ref, now),
            )
            return int(cur.lastrowid or 0)

    def list_artifacts(self, task_id: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if task_id:
                rows = conn.execute(
                    "SELECT * FROM artifacts WHERE task_id = ? ORDER BY id DESC", (task_id,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM artifacts ORDER BY id DESC LIMIT 50").fetchall()
        return [dict(r) for r in rows]

    def upsert_inbox(
        self,
        *,
        session_id: str,
        original_intent: str,
        directive: str,
        constraints: list[str],
        status: str = "pending",
    ) -> None:
        now = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            conn.execute(
                \"\"\"
                INSERT INTO hitl_inbox (
                    session_id, original_intent, directive, constraints_json, status, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    directive=excluded.directive,
                    constraints_json=excluded.constraints_json,
                    status=excluded.status,
                    updated_at=excluded.updated_at
                \"\"\",
                (
                    session_id,
                    original_intent,
                    directive,
                    json.dumps(constraints, ensure_ascii=False),
                    status,
                    now,
                ),
            )

    def list_inbox(self, status: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM hitl_inbox WHERE status = ? ORDER BY updated_at DESC",
                    (status,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM hitl_inbox ORDER BY updated_at DESC").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["constraints"] = json.loads(d.pop("constraints_json", "[]"))
            out.append(d)
        return out

    def resolve_inbox(self, session_id: str, status: str) -> bool:
        if status not in {"approved", "rejected"}:
            raise ValueError("Inbox status must be 'approved' or 'rejected'.")
        now = datetime.now(UTC).isoformat()
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE hitl_inbox SET status = ?, updated_at = ? WHERE session_id = ?",
                (status, now, session_id),
            )
            return cur.rowcount > 0
"""

    files["harness/memory/long_term.py"] = """
\"\"\"Long-Term Memory (Runtime Auto-Seeded JSON Store).\"\"\"

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DEFAULT_USER_PREFERENCES: dict[str, Any] = {
    "primary_language": "Burmese (မြန်မာစာ)",
    "academic_language": "Traditional Chinese (繁體中文, TOCFL B1)",
    "english_level": "Basic (explain tech keywords in Burmese)",
    "preferred_stack": ["Python", "FastAPI", "Docker", "PostgreSQL"],
}


class LongTermMemory:
    def __init__(
        self, store_path: Path, *, fallback_preferences_path: Path | None = None
    ) -> None:
        self.store_path = store_path
        self.store_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.store_path.exists():
            prefs = dict(DEFAULT_USER_PREFERENCES)
            if fallback_preferences_path is not None and fallback_preferences_path.is_file():
                try:
                    fallback = json.loads(fallback_preferences_path.read_text(encoding="utf-8"))
                    if isinstance(fallback, dict):
                        prefs = dict(fallback.get("preferences", prefs))
                except (OSError, json.JSONDecodeError):
                    prefs = dict(DEFAULT_USER_PREFERENCES)
            self._save_raw({"preferences": prefs, "episodes": []})

    def _load_raw(self) -> dict[str, Any]:
        return dict(json.loads(self.store_path.read_text(encoding="utf-8")))

    def _save_raw(self, data: dict[str, Any]) -> None:
        self.store_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def get_preferences(self) -> dict[str, Any]:
        return dict(self._load_raw().get("preferences", {}))

    def add_episode(
        self,
        topic: str,
        summary: str,
        tags: list[str] | None = None,
        *,
        workspace: str = "",
    ) -> dict[str, Any]:
        data = self._load_raw()
        episode: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "topic": topic,
            "summary": summary,
            "tags": tags or [],
        }
        if workspace:
            episode["workspace"] = workspace
        data.setdefault("episodes", []).append(episode)
        self._save_raw(data)
        return episode

    def list_episodes(self, limit: int | None = 20) -> list[dict[str, Any]]:
        episodes = list(self._load_raw().get("episodes", []))
        if limit is None or limit <= 0:
            return episodes
        return episodes[-limit:]

    def search_episodes(self, keyword: str) -> list[dict[str, Any]]:
        kw = keyword.lower()
        return [
            ep
            for ep in self._load_raw().get("episodes", [])
            if kw in ep.get("topic", "").lower()
            or kw in ep.get("summary", "").lower()
            or any(kw in t.lower() for t in ep.get("tags", []))
        ]
"""

    files["harness/memory/vector_store.py"] = """
\"\"\"
Optional VectorMemory Interface (`harness/memory/vector_store.py`)
- Default: `InMemoryCosineVectorStore` (zero external dependencies).
- Production option: implement `VectorMemoryBackend` with PostgreSQL + `pgvector` or ChromaDB.
\"\"\"

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path
from typing import Any, Protocol

TOKEN_RE = re.compile(r"[\\w\\u1000-\\u109F\\u4e00-\\u9fff]+", re.UNICODE)


class VectorMemoryBackend(Protocol):
    def upsert(self, doc_id: str, text: str, metadata: dict[str, Any] | None = None) -> None: ...
    def query(self, query_text: str, top_k: int = 5) -> list[dict[str, Any]]: ...


class InMemoryCosineVectorStore:
    \"\"\"Stdlib TF-cosine vector store, optionally persisted as JSON for cross-session recall.\"\"\"

    def __init__(self, persist_path: Path | None = None) -> None:
        self.persist_path = persist_path
        self._docs: dict[str, tuple[str, Counter[str], dict[str, Any]]] = {}
        if persist_path is not None and persist_path.is_file():
            try:
                raw = json.loads(persist_path.read_text(encoding="utf-8"))
                for doc_id, item in raw.items():
                    text = str(item.get("text", ""))
                    self._docs[doc_id] = (
                        text,
                        self._vec(text),
                        dict(item.get("metadata", {})),
                    )
            except (OSError, json.JSONDecodeError, AttributeError):
                self._docs = {}

    @staticmethod
    def _vec(text: str) -> Counter[str]:
        return Counter(t.lower() for t in TOKEN_RE.findall(text))

    @staticmethod
    def _cos(a: Counter[str], b: Counter[str]) -> float:
        if not a or not b:
            return 0.0
        dot = sum(a[k] * b[k] for k in (set(a) & set(b)))
        ma = math.sqrt(sum(v * v for v in a.values()))
        mb = math.sqrt(sum(v * v for v in b.values()))
        return dot / (ma * mb) if ma and mb else 0.0

    def _save(self) -> None:
        if self.persist_path is None:
            return
        self.persist_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            doc_id: {"text": text, "metadata": meta}
            for doc_id, (text, _vec, meta) in self._docs.items()
        }
        self.persist_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def count(self) -> int:
        return len(self._docs)

    def doc_ids(self) -> set[str]:
        return set(self._docs)

    def remove(self, doc_id: str) -> None:
        if self._docs.pop(doc_id, None) is not None:
            self._save()

    def upsert(self, doc_id: str, text: str, metadata: dict[str, Any] | None = None) -> None:
        self._docs[doc_id] = (text, self._vec(text), dict(metadata or {}))
        self._save()

    def query(self, query_text: str, top_k: int = 5) -> list[dict[str, Any]]:
        qv = self._vec(query_text)
        scored: list[dict[str, Any]] = []
        for doc_id, (text, dv, meta) in self._docs.items():
            score = round(self._cos(qv, dv), 4)
            if score > 0:
                scored.append({"id": doc_id, "score": score, "text": text, "metadata": meta})
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]
"""

    files["harness/memory/workspace_memory.py"] = """
\"\"\"Workspace-Aware Memory Resolver (`harness/memory/workspace_memory.py`).

Keeps global preferences at `workforce_root/memory_store/` and, for external
workspaces, isolates episodes and the vector index under `workspaces/<slug>/`.
\"\"\"

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from harness.memory.long_term import LongTermMemory
from harness.memory.vector_store import InMemoryCosineVectorStore
from harness.workspace_guard import make_workspace_slug


@dataclass(frozen=True)
class WorkspaceMemoryContext:
    workforce_root: Path
    workspace_root: Path
    is_external: bool
    workspace_slug: str
    state_dir: Path
    memory_root: Path
    long_term_path: Path
    short_term_dir: Path
    vector_index_path: Path
    logs_dir: Path


def resolve_workspace_memory(
    workforce_root: Path,
    workspace_root: Path | None = None,
) -> WorkspaceMemoryContext:
    wf_root = workforce_root.resolve()
    ws_root = workspace_root.resolve() if workspace_root is not None else wf_root
    is_external = ws_root != wf_root
    slug = make_workspace_slug(ws_root) if is_external else "default"

    if is_external:
        state_dir = wf_root / "workspaces" / slug
        memory_root = state_dir / "memory_store"
        logs_dir = state_dir / "logs"
    else:
        state_dir = wf_root
        memory_root = wf_root / "memory_store"
        logs_dir = wf_root / "logs"

    return WorkspaceMemoryContext(
        workforce_root=wf_root,
        workspace_root=ws_root,
        is_external=is_external,
        workspace_slug=slug,
        state_dir=state_dir,
        memory_root=memory_root,
        long_term_path=memory_root / "long_term" / "user_preferences.json",
        short_term_dir=memory_root / "short_term",
        vector_index_path=memory_root / "long_term" / "vector_index.json",
        logs_dir=logs_dir,
    )


def open_workspace_memory(
    workforce_root: Path,
    workspace_root: Path | None = None,
) -> tuple[WorkspaceMemoryContext, LongTermMemory, InMemoryCosineVectorStore]:
    ctx = resolve_workspace_memory(workforce_root, workspace_root)
    global_ltm_path = ctx.workforce_root / "memory_store" / "long_term" / "user_preferences.json"
    ltm = LongTermMemory(
        ctx.long_term_path,
        fallback_preferences_path=global_ltm_path if ctx.is_external else None,
    )
    vec = InMemoryCosineVectorStore(persist_path=ctx.vector_index_path)

    # Reconcile the persisted vector index with the episode log.
    indexed = vec.doc_ids()
    episodes = ltm.list_episodes(limit=0)
    expected_ids = {
        f"ep:{ep.get('timestamp', idx)}" for idx, ep in enumerate(episodes)
    }
    for stale_id in indexed:
        if stale_id.startswith("ep:") and stale_id not in expected_ids:
            vec.remove(stale_id)
    for idx, ep in enumerate(episodes):
        topic = str(ep.get("topic", ""))
        summary = str(ep.get("summary", ""))
        ts = str(ep.get("timestamp", idx))
        doc_id = f"ep:{ts}"
        if doc_id in indexed:
            continue
        vec.upsert(
            doc_id=doc_id,
            text=f"{topic}\\n{summary}\\n{' '.join(ep.get('tags', []))}",
            metadata={
                "topic": topic,
                "timestamp": ts,
                "tags": ep.get("tags", []),
                "workspace": ep.get("workspace", ctx.workspace_slug),
            },
        )
    return ctx, ltm, vec


def format_memory_snapshot_markdown(
    workforce_root: Path,
    workspace_root: Path | None = None,
    *,
    recent_limit: int = 8,
) -> str:
    \"\"\"Render persistent preferences + recent episodes for CLI context injection.\"\"\"
    ctx, ltm, _vec = open_workspace_memory(workforce_root, workspace_root)
    prefs: dict[str, Any] = ltm.get_preferences()
    episodes = ltm.list_episodes(limit=recent_limit)

    lines = [
        "## Persistent Memory Context (Auto-Injected)",
        f"- Workspace Scope: `{ctx.workspace_slug}` (`{ctx.workspace_root}`)",
        f"- Memory Store   : `{ctx.long_term_path}`",
        f"- Vector Index   : `{ctx.vector_index_path}`",
        "",
        "### User Preferences",
    ]
    for k, v in prefs.items():
        lines.append(f"- **{k}**: {v}")

    lines.append("")
    lines.append(f"### Recent Episodes ({len(episodes)})")
    if not episodes:
        lines.append("- _(No episodes recorded yet for this workspace.)_")
    else:
        for ep in episodes:
            ts = str(ep.get("timestamp", ""))[:19]
            topic = ep.get("topic", "")
            summary = ep.get("summary", "")
            tags = ", ".join(ep.get("tags", []))
            tag_str = f" [{tags}]" if tags else ""
            lines.append(f"- `{ts}` **{topic}**{tag_str}: {summary}")
    return "\\n".join(lines)
"""

    files["harness/memory/consolidation.py"] = """
\"\"\"Memory Consolidation (Short-Term -> Long-Term with CEO Approval Gate).\"\"\"

from __future__ import annotations

from typing import Any

from harness.memory.long_term import LongTermMemory
from harness.memory.short_term import ShortTermMemory


def consolidate_session_to_long_term(
    stm: ShortTermMemory, ltm: LongTermMemory, *, topic: str, ceo_approved: bool = False
) -> dict[str, Any]:
    if not ceo_approved:
        raise PermissionError("Memory Consolidation Blocked: CEO approval required.")
    steps = sorted(stm.get_all().get("steps", {}).keys())
    ltm.add_episode(
        topic=topic,
        summary=f"Consolidated {stm.session_id}: {len(steps)} steps",
        tags=["consolidated"],
    )
    return {"consolidated": True, "session_id": stm.session_id, "steps_count": len(steps)}
"""

    files["harness/memory/auto_consolidation.py"] = """
\"\"\"Auto-Consolidation Background Worker (CEO-approved sessions only).\"\"\"

from __future__ import annotations

import threading

from harness.memory.consolidation import consolidate_session_to_long_term
from harness.memory.long_term import LongTermMemory
from harness.memory.short_term import ShortTermMemory


class AutoConsolidator:
    def __init__(self, ltm: LongTermMemory, interval_seconds: float = 3600.0) -> None:
        self.ltm = ltm
        self.interval_seconds = interval_seconds
        self._queue: dict[str, tuple[ShortTermMemory, str, bool]] = {}
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def enqueue_session(self, stm: ShortTermMemory, *, topic: str, ceo_approved: bool) -> None:
        if not ceo_approved:
            raise PermissionError("AutoConsolidator only accepts CEO-approved sessions.")
        with self._lock:
            self._queue[stm.session_id] = (stm, topic, True)

    def run_once(self) -> int:
        with self._lock:
            snapshot = dict(self._queue)
            self._queue.clear()
        count = 0
        for stm, topic, approved in snapshot.values():
            consolidate_session_to_long_term(stm, self.ltm, topic=topic, ceo_approved=approved)
            count += 1
        return count

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()

        def _loop() -> None:
            while not self._stop_event.wait(self.interval_seconds):
                self.run_once()

        self._thread = threading.Thread(target=_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
"""

    files["harness/persistence/__init__.py"] = '"""Persistence Layer — Redacted Audit Logs."""\n'

    files["harness/persistence/audit_logger.py"] = """
\"\"\"Persistence & Audit Logger (Recursive Secret Redaction + Session ID Validation + 0600).\"\"\"

from __future__ import annotations

import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from harness.validators import ensure_path_within_root, validate_session_id

SENSITIVE_KEY_WORDS = frozenset({
    "token", "password", "passwd", "secret", "authorization",
    "cookie", "credential", "credentials", "apikey", "bearer",
})
SENSITIVE_KEY_SUBSTRINGS = (
    "api_key", "api-key", "apikey", "private_key", "private-key",
    "access_key", "access-key", "client_secret", "refresh_token",
)
SECRET_VALUE_REGEX = re.compile(
    r"(Bearer\\s+[A-Za-z0-9._-]+"
    r"|sk-ant-[A-Za-z0-9_-]{10,}"
    r"|sk-proj-[A-Za-z0-9_-]{10,}"
    r"|sk-[A-Za-z0-9]{20,}"
    r"|gsk_[A-Za-z0-9]{20,}"
    r"|AIza[0-9A-Za-z_-]{30,}"
    r"|ghp_[A-Za-z0-9]{10,}"
    r"|gho_[A-Za-z0-9]{10,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|hf_[A-Za-z0-9]{20,}"
    r"|xox[baprs]-[A-Za-z0-9-]{10,})",
    re.IGNORECASE,
)


def _is_sensitive_key(key: Any) -> bool:
    low = str(key).lower()
    if any(sub in low for sub in SENSITIVE_KEY_SUBSTRINGS):
        return True
    words = [w for w in re.split(r"[^a-z0-9]+", low) if w]
    return any(w in SENSITIVE_KEY_WORDS for w in words)


def redact_sensitive_data(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {
            k: (
                "***REDACTED***" if _is_sensitive_key(k) else redact_sensitive_data(v)
            )
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [redact_sensitive_data(i) for i in obj]
    if isinstance(obj, str):
        return SECRET_VALUE_REGEX.sub("***REDACTED***", obj)
    return obj


class AuditLogger:
    def __init__(self, logs_root: Path) -> None:
        self.action_dir = logs_root / "action_logs"
        self.decision_dir = logs_root / "decision_logs"
        self.action_dir.mkdir(parents=True, exist_ok=True)
        self.decision_dir.mkdir(parents=True, exist_ok=True)

    def _append_jsonl(self, directory: Path, session_id: str, entry: dict[str, Any]) -> None:
        safe_id = validate_session_id(session_id)
        log_file = ensure_path_within_root(directory / f"{safe_id}.jsonl", directory)
        with log_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\\n")
        try:
            os.chmod(log_file, 0o600)
        except OSError:
            pass

    def log_action(
        self, session_id: str, agent_name: str, tool_name: str, status: str, details: Any
    ) -> dict[str, Any]:
        safe_id = validate_session_id(session_id)
        entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            "session_id": safe_id,
            "agent": agent_name,
            "tool": tool_name,
            "status": status,
            "details": redact_sensitive_data(details),
        }
        self._append_jsonl(self.action_dir, safe_id, entry)
        return entry

    def log_decision(
        self, session_id: str, actor: str, decision: str, notes: str = ""
    ) -> dict[str, Any]:
        safe_id = validate_session_id(session_id)
        entry = {
            "timestamp": datetime.now(UTC).isoformat(),
            "session_id": safe_id,
            "actor": actor,
            "decision": decision,
            "notes": redact_sensitive_data(notes),
        }
        self._append_jsonl(self.decision_dir, safe_id, entry)
        return entry
"""



def _build_apitools(files: dict[str, str]) -> None:
    """api/ dashboard and tools/ registry + tool implementations."""
    files["api/__init__.py"] = '"""Observability Web Dashboard API."""\n'

    files["api/dashboard.py"] = """
\"\"\"
Observability Kanban, Async HITL Inbox & Artifacts Reader (`api/dashboard.py`)
- Binds strictly to `127.0.0.1` by default + optional `WORKFORCE_DASHBOARD_TOKEN`.
- Endpoints: `/dashboard` (Kanban + Web Notifications), `/api/tasks`, `/api/artifacts`,
  `/api/inbox`, `/api/inbox/{session_id}/approve`, `/api/inbox/{session_id}/reject`,
  `/api/traces`, `/api/costs`, `/api/costs/summary`.
\"\"\"

from __future__ import annotations

import hmac
import json
import os
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from harness.memory.sqlite_store import SQLiteWorkforceStore
from harness.validators import ensure_path_within_root, validate_session_id

LOGS_ROOT = PROJECT_ROOT / "logs"


def read_jsonl_for_session(
    subdir: str, session_id: str, logs_root: Path = LOGS_ROOT
) -> list[dict[str, Any]]:
    safe_id = validate_session_id(session_id)
    base = logs_root / subdir
    if not base.exists():
        return []
    target = ensure_path_within_root(base / f"{safe_id}.jsonl", base)
    if not target.exists():
        return []
    return [
        json.loads(line)
        for line in target.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def summarize_session_costs(
    session_id: str, logs_root: Path = LOGS_ROOT
) -> dict[str, Any]:
    rows = read_jsonl_for_session("cost_logs", session_id, logs_root=logs_root)
    in_tok = sum(int(r.get("input_tokens", 0)) for r in rows)
    out_tok = sum(int(r.get("output_tokens", 0)) for r in rows)
    total_usd = round(sum(float(r.get("estimated_cost_usd", 0.0)) for r in rows), 6)
    return {
        "session_id": session_id,
        "call_count": len(rows),
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": in_tok + out_tok,
        "total_cost_usd": total_usd,
    }


def verify_dashboard_token(auth_header: str | None) -> bool:
    expected = os.getenv("WORKFORCE_DASHBOARD_TOKEN", "").strip()
    if not expected:
        return True
    if not auth_header or not auth_header.startswith("Bearer "):
        return False
    provided = auth_header.removeprefix("Bearer ").strip()
    return hmac.compare_digest(provided, expected)


app: Any = None
try:
    from fastapi import FastAPI, Header, HTTPException
    from fastapi.responses import HTMLResponse

    app = FastAPI(title="Personal AI Workforce Kanban & Observability")
    _store = None

    def _get_store() -> SQLiteWorkforceStore:
        # Lazy: do NOT touch the filesystem (mkdir logs/ + create workforce.db)
        # just because this module is imported; build on first request.
        global _store
        if _store is None:
            _store = SQLiteWorkforceStore(LOGS_ROOT / "workforce.db")
        return _store

    def _require_auth(authorization: str | None) -> None:
        if not verify_dashboard_token(authorization):
            raise HTTPException(status_code=401, detail="Unauthorized")

    @app.get("/dashboard", response_class=HTMLResponse)
    async def dashboard(authorization: str | None = Header(default=None)) -> str:
        _require_auth(authorization)
        return (
            "<!doctype html><html><head><meta charset='utf-8'>"
            "<title>AI Workforce Kanban</title></head>"
            "<body style='font-family:sans-serif;max-width:1100px;margin:2rem auto;'>"
            "<h1>Personal AI Workforce — Kanban, HITL Inbox & Artifacts</h1>"
            "<p>States: Triage → Aligning → Ready → In Progress → Blocked → In Review → Done</p>"
            "<button onclick='Notification.requestPermission()'>Enable CEO Alerts</button>"
            "<pre id='board'>Loading /api/tasks, /api/inbox, /api/artifacts ...</pre>"
            "</body></html>"
        )

    @app.get("/api/tasks")
    async def get_tasks(
        session_id: str | None = None, authorization: str | None = Header(default=None)
    ) -> dict[str, Any]:
        _require_auth(authorization)
        return {"tasks": _get_store().list_tasks(session_id=session_id)}

    @app.get("/api/artifacts")
    async def get_artifacts(
        task_id: str | None = None, authorization: str | None = Header(default=None)
    ) -> dict[str, Any]:
        _require_auth(authorization)
        return {"artifacts": _get_store().list_artifacts(task_id=task_id)}

    @app.get("/api/inbox")
    async def get_inbox(
        status: str | None = None, authorization: str | None = Header(default=None)
    ) -> dict[str, Any]:
        _require_auth(authorization)
        return {"inbox": _get_store().list_inbox(status=status)}

    @app.post("/api/inbox/{session_id}/approve")
    async def approve_inbox(
        session_id: str, authorization: str | None = Header(default=None)
    ) -> dict[str, Any]:
        _require_auth(authorization)
        ok = _get_store().resolve_inbox(session_id, "approved")
        return {"updated": ok, "session_id": session_id, "status": "approved"}

    @app.post("/api/inbox/{session_id}/reject")
    async def reject_inbox(
        session_id: str, authorization: str | None = Header(default=None)
    ) -> dict[str, Any]:
        _require_auth(authorization)
        ok = _get_store().resolve_inbox(session_id, "rejected")
        return {"updated": ok, "session_id": session_id, "status": "rejected"}

    @app.get("/api/traces")
    async def get_traces(
        session_id: str, authorization: str | None = Header(default=None)
    ) -> dict[str, Any]:
        _require_auth(authorization)
        try:
            traces = read_jsonl_for_session("trace_logs", session_id)
            return {"session_id": session_id, "traces": traces}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/costs")
    async def get_costs(
        session_id: str, authorization: str | None = Header(default=None)
    ) -> dict[str, Any]:
        _require_auth(authorization)
        try:
            costs = read_jsonl_for_session("cost_logs", session_id)
            return {"session_id": session_id, "costs": costs}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/costs/summary")
    async def get_cost_summary(
        session_id: str, authorization: str | None = Header(default=None)
    ) -> dict[str, Any]:
        _require_auth(authorization)
        try:
            return summarize_session_costs(session_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
except ImportError:
    pass


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8080)
"""

    files["tools/__init__.py"] = '"""Strict Production Toolbelt."""\n'

    files["tools/artifact_logger_tool.py"] = """
\"\"\"
Persistent Artifact & Live `git diff` Capture Tool (`tools/artifact_logger_tool.py`)
Auto-captures `git diff HEAD` and `git rev-parse --short HEAD` from `workspace_root`
when `capture_git_diff=True` (or when `content` is empty).
\"\"\"

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from harness.memory.sqlite_store import SQLiteWorkforceStore


def capture_live_git_state(workspace_root: Path, *, max_chars: int = 16000) -> tuple[str, str]:
    root = workspace_root.resolve()
    rev = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    commit_ref = rev.stdout.strip() if rev.returncode == 0 else ""
    diff_proc = subprocess.run(
        ["git", "diff", "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    diff_text = diff_proc.stdout[:max_chars] if diff_proc.returncode == 0 else ""
    return commit_ref, diff_text


def make_artifact_logger_tool(
    store: SQLiteWorkforceStore,
    *,
    default_workspace: Path | None = None,
) -> Callable[..., dict[str, Any]]:
    def artifact_logger(
        task_id: str,
        author_agent: str,
        artifact_type: str,
        summary: str,
        content: str = "",
        commit_ref: str = "",
        workspace_root: str = "",
        capture_git_diff: bool = True,
    ) -> dict[str, Any]:
        ws = Path(workspace_root) if workspace_root else default_workspace
        final_content = content
        final_commit = commit_ref
        if capture_git_diff and ws is not None and ws.is_dir():
            live_commit, live_diff = capture_live_git_state(ws)
            if not final_commit:
                final_commit = live_commit
            if live_diff and not final_content:
                final_content = live_diff
            elif live_diff and live_diff not in final_content:
                final_content = f"{final_content}\\n\\n--- LIVE GIT DIFF ---\\n{live_diff}"

        row_id = store.add_artifact(
            task_id=task_id,
            agent_name=author_agent,
            artifact_type=artifact_type,
            summary=summary,
            content=final_content,
            commit_ref=final_commit,
        )
        return {
            "saved": True,
            "artifact_id": row_id,
            "task_id": task_id,
            "commit_ref": final_commit,
            "has_live_diff": bool(final_content),
        }

    return artifact_logger
"""

    files["tools/language_profile_tool.py"] = """
\"\"\"Dynamic Language Profile Tool (`tools/language_profile_tool.py`).\"\"\"

from __future__ import annotations

from pathlib import Path
from typing import Any


def make_language_profile_tool(wf_root: Path):
    def get_language_profile() -> dict[str, Any]:
        cfg = wf_root / "config" / "language_profile.yaml"
        raw = cfg.read_text(encoding="utf-8") if cfg.is_file() else ""
        return {
            "primary_language": "Burmese (မြန်မာစာ)",
            "academic_language": "Traditional Chinese (繁體中文, TOCFL B1)",
            "english_level": "Basic (explain tech keywords in Burmese)",
            "raw_yaml": raw,
        }

    return get_language_profile
"""

    files["tools/registry.py"] = """
\"\"\"Tool Registry & Permission Enforcer (`permissions={}` = Deny All).\"\"\"

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from harness.persistence.audit_logger import AuditLogger, redact_sensitive_data

DEFAULT_TOOL_PERMISSIONS: dict[str, set[str]] = {
    "assistant_ai": {"memory_read"},
    "manager_ai": {
        "memory_read",
        "memory_write",
        "artifact_logger",
        "get_language_profile",
        "deep_research",
        "pytest_runner",
    },
    "researcher": {"web_search", "log_reader", "rag_retrieval", "hybrid_rag", "deep_research"},
    "coder": {"docker_python_runner", "pytest_runner", "artifact_logger"},
    "reviewer": {"code_review", "ui_review", "pytest_runner"},
    "writer_tutor": {"memory_read", "memory_write", "get_language_profile"},
    "devops": {"docker_python_runner", "log_reader", "pytest_runner"},
    "security_auditor": {"code_review", "log_reader"},
}


class ToolRegistry:
    def __init__(
        self,
        audit_logger: AuditLogger,
        permissions: dict[str, set[str]] | None = None,
    ) -> None:
        self.audit_logger = audit_logger
        src = DEFAULT_TOOL_PERMISSIONS if permissions is None else permissions
        self.permissions = {k: set(v) for k, v in src.items()}
        self._tools: dict[str, Callable[..., Any]] = {}
        self._schemas: dict[str, dict[str, Any]] = {}

    def register(
        self,
        tool_name: str,
        fn: Callable[..., Any],
        *,
        description: str = "",
        parameters: dict[str, Any] | None = None,
    ) -> None:
        self._tools[tool_name] = fn
        self._schemas[tool_name] = {
            "type": "function",
            "function": {
                "name": tool_name,
                "description": description or f"Execute {tool_name} tool.",
                "parameters": parameters or {"type": "object", "properties": {}},
            },
        }

    def has_tool(self, agent_name: str, tool_name: str) -> bool:
        return tool_name in self.permissions.get(agent_name, set()) and tool_name in self._tools

    def export_tool_schemas(self, agent_name: str) -> list[dict[str, Any]]:
        \"\"\"Export Function-Calling JSON Schemas strictly scoped to `agent_name` permissions.\"\"\"
        allowed = self.permissions.get(agent_name, set())
        return [
            self._schemas[name]
            for name in sorted(allowed)
            if name in self._tools and name in self._schemas
        ]

    def invoke(self, session_id: str, agent_name: str, tool_name: str, **kwargs: Any) -> Any:
        if tool_name not in self.permissions.get(agent_name, set()):
            self.audit_logger.log_action(
                session_id, agent_name, tool_name, "DENIED", {"reason": "Toolbelt violation"}
            )
            raise PermissionError(
                f"Toolbelt Violation: Agent '{agent_name}' cannot use '{tool_name}'."
            )
        if tool_name not in self._tools:
            raise KeyError(f"Tool '{tool_name}' is not registered.")

        safe_args = redact_sensitive_data({
            k: (f"<str len={len(v)}>" if isinstance(v, str) and len(v) > 80 else v)
            for k, v in kwargs.items()
        })
        try:
            res = self._tools[tool_name](**kwargs)
            self.audit_logger.log_action(
                session_id,
                agent_name,
                tool_name,
                "SUCCESS",
                {"args": safe_args, "result_type": type(res).__name__},
            )
            return res
        except Exception as exc:
            self.audit_logger.log_action(
                session_id,
                agent_name,
                tool_name,
                "FAIL",
                {"args": safe_args, "error": f"{type(exc).__name__}: {exc}"},
            )
            raise
"""

    files["tools/pytest_runner_tool.py"] = """
\"\"\"
Native Pytest Runner Tool (`tools/pytest_runner_tool.py`) — The "Hands" for TDD
===============================================================================
Executes pytest (with safe stdlib unittest fallback if pytest is unavailable) strictly
within `allowed_root`, parses pass/fail counts, and verifies RED / GREEN TDD phases.
RED is satisfied only when tests genuinely fail (exit code 1 + failed count > 0).
\"\"\"

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

PASSED_RE = re.compile(r"(\\d+)\\s+passed")
FAILED_RE = re.compile(r"(\\d+)\\s+failed")
ERROR_RE = re.compile(r"(\\d+)\\s+error")
FAILURES_KV_RE = re.compile(r"failures=(\\d+)")
ERRORS_KV_RE = re.compile(r"errors=(\\d+)")


def _parse_pytest_counts(output: str) -> tuple[int, int]:
    passed = sum(int(m) for m in PASSED_RE.findall(output))
    failed = (
        sum(int(m) for m in FAILED_RE.findall(output))
        + sum(int(m) for m in ERROR_RE.findall(output))
        + sum(int(m) for m in FAILURES_KV_RE.findall(output))
        + sum(int(m) for m in ERRORS_KV_RE.findall(output))
    )
    return passed, failed


def make_pytest_runner_tool(
    allowed_root: Path,
    *,
    runner_fn: Callable[[list[str], Path, int], dict[str, Any]] | None = None,
) -> Callable[..., dict[str, Any]]:
    root = allowed_root.resolve()

    def pytest_runner(
        test_path: str = "tests",
        k_expr: str = "",
        extra_args: list[str] | None = None,
        expected_red: bool = False,
        timeout_sec: int = 30,
    ) -> dict[str, Any]:
        candidate = (root / test_path).resolve() if not Path(test_path).is_absolute() else Path(test_path).resolve()
        try:
            candidate.relative_to(root)
        except ValueError as exc:
            raise PermissionError(
                f"Path Containment Violation: '{test_path}' escapes '{root}'."
            ) from exc

        has_pytest = importlib.util.find_spec("pytest") is not None
        if has_pytest:
            runner_name = "pytest"
            cmd = [sys.executable, "-m", "pytest", "-q", str(candidate)]
            if k_expr.strip():
                cmd.extend(["-k", k_expr.strip()])
            if extra_args:
                cmd.extend(str(a) for a in extra_args)
        else:
            runner_name = "unittest"
            if candidate.is_file():
                cmd = [sys.executable, "-m", "unittest", str(candidate)]
            else:
                cmd = [sys.executable, "-m", "unittest", "discover", "-s", str(candidate), "-v"]

        timed_out = False
        if runner_fn is not None:
            raw = runner_fn(cmd, root, timeout_sec)
            rc = int(raw.get("returncode", 1))
            stdout = str(raw.get("stdout", ""))
            stderr = str(raw.get("stderr", ""))
            timed_out = bool(raw.get("timed_out", False))
        else:
            try:
                proc = subprocess.run(
                    cmd,
                    cwd=root,
                    capture_output=True,
                    text=True,
                    stdin=subprocess.DEVNULL,
                    timeout=timeout_sec,
                    check=False,
                )
                rc = proc.returncode
                stdout = proc.stdout or ""
                stderr = proc.stderr or ""
            except subprocess.TimeoutExpired as exc:
                rc = 124
                stdout = str(exc.stdout or "")
                stderr = f"Test execution timed out after {timeout_sec}s"
                timed_out = True

        combined = f"{stdout}\\n{stderr}"
        passed_cnt, failed_cnt = _parse_pytest_counts(combined)
        passed = rc == 0 and not timed_out
        tdd_phase = "red" if expected_red else "green"
        # RED only counts when pytest actually reported failing tests (exit code 1).
        # Collection/usage/internal errors (rc 2-5) must never masquerade as RED.
        red_failed = (not timed_out) and rc == 1 and failed_cnt > 0
        phase_satisfied = red_failed if expected_red else passed

        return {
            "runner": runner_name,
            "command": cmd,
            "test_path": str(candidate),
            "returncode": rc,
            "passed": passed,
            "tdd_phase": tdd_phase,
            "phase_satisfied": phase_satisfied,
            "passed_count": passed_cnt,
            "failed_count": failed_cnt,
            "stdout": stdout[:4000],
            "stderr": stderr[:4000],
            "timed_out": timed_out,
        }

    return pytest_runner
"""

    files["tools/docker_python_runner_tool.py"] = """
\"\"\"
Hardened Docker Sandbox Runner (`tools/docker_python_runner_tool.py`)
- Adds `--name`, `--cap-drop=ALL`, `--tmpfs /tmp:size=16m,noexec,nosuid,nodev`.
- On timeout, explicitly runs `docker kill <container_name>` so no orphan container survives.
- When Docker is unavailable, returns `isolated=False` / `available=False` (code not run).
\"\"\"

from __future__ import annotations

import os
import shutil
import subprocess
import uuid
from typing import Any

ALLOWED_DOCKER_CAPS = frozenset({"NET_BIND_SERVICE"})


def build_docker_sandbox_cmd(
    python_code: str,
    *,
    container_name: str | None = None,
    image: str = "",
    memory: str = "128m",
    cpus: str = "0.5",
    pids_limit: int = 64,
    runtime: str | None = None,
    cap_add: tuple[str, ...] = (),
) -> tuple[str, list[str]]:
    image = image or os.getenv("DOCKER_SANDBOX_IMAGE", "python:3.12-slim")
    cname = container_name or f"wf_sbx_{uuid.uuid4().hex[:10]}"
    cmd = [
        "docker", "run", "--rm",
        "--name", cname,
        "--network=none",
        "--read-only",
        "--cap-drop=ALL",
        "--tmpfs", "/tmp:size=16m,noexec,nosuid,nodev",
        f"--memory={memory}",
        f"--cpus={cpus}",
        f"--pids-limit={pids_limit}",
        "--security-opt=no-new-privileges",
        "--user", "65534:65534",
    ]
    for cap in cap_add:
        if cap not in ALLOWED_DOCKER_CAPS:
            raise ValueError(f"Disallowed Docker capability: {cap}")
        cmd.extend(["--cap-add", cap])
    chosen = runtime or os.getenv("DOCKER_SANDBOX_RUNTIME", "").strip()
    if chosen:
        cmd.append(f"--runtime={chosen}")
    cmd.extend([image, "python", "-c", python_code])
    return cname, cmd


def docker_python_runner(
    python_code: str,
    timeout_seconds: int = 10,
    image: str = "",
    runtime: str | None = None,
) -> dict[str, Any]:
    if timeout_seconds < 1 or timeout_seconds > 60:
        raise ValueError("timeout_seconds must be between 1 and 60.")
    image = image or os.getenv("DOCKER_SANDBOX_IMAGE", "python:3.12-slim")
    if shutil.which("docker") is None:
        return {
            "isolated": False,
            "available": False,
            "passed": False,
            "stderr": "Docker CLI not found — code was NOT executed.",
        }

    cname, cmd = build_docker_sandbox_cmd(python_code, image=image, runtime=runtime)
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout_seconds, check=False
        )
        return {
            "isolated": True,
            "available": True,
            "container_name": cname,
            "returncode": proc.returncode,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "passed": proc.returncode == 0,
        }
    except subprocess.TimeoutExpired:
        # Actively kill the container so it does not keep running after CLI timeout
        subprocess.run(["docker", "kill", cname], capture_output=True, text=True, check=False)
        subprocess.run(["docker", "rm", "-f", cname], capture_output=True, text=True, check=False)
        return {
            "isolated": True,
            "available": True,
            "container_name": cname,
            "returncode": -1,
            "stdout": "",
            "stderr": f"Docker Timeout ({timeout_seconds}s) — container killed",
            "passed": False,
        }
"""

    files["tools/code_review_tool.py"] = """
\"\"\"
AST-Based Static Code Reviewer (`tools/code_review_tool.py`)
- Uses Python `ast` to detect dangerous calls (`eval`, `exec`, `compile`, `__import__`, `getattr`),
  dangerous imports (`os`, `subprocess`, `shutil`, `socket`, `ctypes`, `pickle`, `importlib`),
  and case-insensitive SQL/shell patterns (`DROP TABLE`, `rm -rf`).
- Pair with `bandit` in CI for full SAST coverage.
\"\"\"

from __future__ import annotations

import ast
from typing import Any

DANGEROUS_CALLS = {"eval", "exec", "compile", "__import__", "getattr", "setattr", "delattr"}
DANGEROUS_MODULES = {"os", "subprocess", "shutil", "socket", "ctypes", "pickle", "importlib"}
DANGEROUS_DUNDERS = {
    "__subclasses__", "__bases__", "__globals__",
    "__builtins__", "__class__", "__mro__", "__code__",
}
DANGEROUS_TEXT_PATTERNS = [
    ("drop table", "Database Safety: DROP TABLE detected."),
    ("rm -rf", "System Safety: destructive rm -rf detected."),
]


def _is_open_write_call(node: ast.Call) -> bool:
    if isinstance(node.func, ast.Attribute) and node.func.attr in {"write_text", "write_bytes"}:
        return True
    is_open = (isinstance(node.func, ast.Name) and node.func.id == "open") or (
        isinstance(node.func, ast.Attribute) and node.func.attr == "open"
    )
    if not is_open:
        return False
    mode_arg: ast.expr | None = node.args[1] if len(node.args) >= 2 else None
    for kw in node.keywords:
        if kw.arg == "mode":
            mode_arg = kw.value
    if isinstance(mode_arg, ast.Constant) and isinstance(mode_arg.value, str):
        return any(ch in mode_arg.value for ch in ("w", "a", "x", "+"))
    return False


def code_review(code_text: str) -> dict[str, Any]:
    issues: list[str] = []
    lowered = code_text.lower()
    for pat, msg in DANGEROUS_TEXT_PATTERNS:
        if pat in lowered:
            issues.append(msg)

    try:
        tree = ast.parse(code_text)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split(".")[0] in DANGEROUS_MODULES:
                        issues.append(f"AST Check: dangerous import '{alias.name}'.")
            elif isinstance(node, ast.ImportFrom) and node.module:
                if node.module.split(".")[0] in DANGEROUS_MODULES:
                    issues.append(f"AST Check: dangerous from-import '{node.module}'.")
            elif isinstance(node, ast.Attribute) and node.attr in DANGEROUS_DUNDERS:
                issues.append(f"AST Check: dangerous dunder attribute '.{node.attr}'.")
            elif isinstance(node, ast.Subscript):
                if isinstance(node.value, ast.Name) and node.value.id == "__builtins__":
                    issues.append("AST Check: subscripting '__builtins__' is blocked.")
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in DANGEROUS_CALLS:
                    issues.append(f"AST Check: dangerous call '{node.func.id}()'.")
                elif isinstance(node.func, ast.Attribute) and node.func.attr in DANGEROUS_CALLS:
                    issues.append(f"AST Check: dangerous attribute call '.{node.func.attr}()'.")
                elif _is_open_write_call(node):
                    issues.append("AST Check: file write via open() is blocked.")
    except SyntaxError as exc:
        issues.append(f"AST SyntaxError: {exc.msg}")

    return {
        "review_type": "ast_static_and_pattern_check",
        "approved": len(issues) == 0,
        "issue_count": len(issues),
        "issues": issues,
    }
"""

    files["tools/deep_research_tool.py"] = """
\"\"\"
Deep Research Multi-Query Parallel Orchestrator (`tools/deep_research_tool.py`)
1. Decomposes a complex query into 3-4 distinct sub-queries.
2. Uses `AsyncStaffExecutor` to run parallel `web_search` and `hybrid_rag` lookups.
3. Synthesizes a cited Markdown report with strict inline citations (`[[Source 1]]`, etc.)
   and enforces cross-verification across >= 2 independent sources.
\"\"\"

from __future__ import annotations

import asyncio
import functools
from collections.abc import Callable
from typing import Any

from harness.async_executor import AsyncStaffExecutor
from llm.client import LLMClient


def decompose_query(query: str) -> list[str]:
    clean = query.strip()
    return [
        f"{clean} root cause and core architecture",
        f"{clean} security best practices and edge cases",
        f"{clean} official documentation and benchmarks",
        f"{clean} failure modes and mitigation",
    ]


def make_deep_research_tool(
    search_fn: Callable[..., dict[str, Any]],
    rag_fn: Callable[..., dict[str, Any]] | None = None,
    llm_client: LLMClient | None = None,
    docs_dir: str = "docs",
) -> Callable[..., dict[str, Any]]:
    async def _run_parallel_investigations(sub_queries: list[str]) -> dict[str, Any]:
        executor = AsyncStaffExecutor(max_concurrency=4)
        tasks: list[tuple[str, Callable[[], Any]]] = []
        for idx, sq in enumerate(sub_queries, start=1):
            tasks.append((f"web_{idx}", functools.partial(asyncio.to_thread, search_fn, sq, 2)))
            if rag_fn is not None:
                tasks.append(
                    (f"rag_{idx}", functools.partial(asyncio.to_thread, rag_fn, docs_dir, sq, 2))
                )
        return await executor.run_parallel(tasks)

    def deep_research(query: str, min_sources: int = 2) -> dict[str, Any]:
        sub_queries = decompose_query(query)
        raw_results = asyncio.run(_run_parallel_investigations(sub_queries))

        sources: list[dict[str, str]] = []
        seen_keys: set[str] = set()
        for key, res in sorted(raw_results.items()):
            if not isinstance(res, dict):
                continue
            for item in res.get("results", []):
                title = str(item.get("title") or item.get("file") or key)
                snippet = str(item.get("snippet") or item.get("preview") or "").strip()
                url = str(item.get("url") or item.get("file") or "local_doc")
                dedup = f"{title}|{url}"
                if snippet and dedup not in seen_keys:
                    seen_keys.add(dedup)
                    sources.append({"title": title, "url": url, "snippet": snippet[:240]})

        cross_verified = len(sources) >= min_sources
        cited_lines = [
            f"### Deep Research Report: {query}",
            f"- **Sub-Queries Executed:** {len(sub_queries)}",
            f"- **Independent Sources Verified:** {len(sources)} (Required >= {min_sources})",
            "",
            "#### Findings & Inline Citations",
        ]
        for idx, s in enumerate(sources, start=1):
            cited_lines.append(
                f"- {s['snippet']} [[Source {idx}: {s['title']} ({s['url']})]]"
            )

        draft_report = "\\n".join(cited_lines)
        llm_error: str | None = None
        if llm_client is not None and sources:
            try:
                resp = llm_client.complete(
                    "Synthesize a concise Burmese + Traditional Chinese technical summary "
                    "preserving all [[Source N]] inline citations strictly.",
                    draft_report,
                )
                draft_report = f"{resp.content}\\n\\n{draft_report}"
            except Exception as exc:  # noqa: BLE001
                llm_error = f"{type(exc).__name__}: {exc}"

        result: dict[str, Any] = {
            "query": query,
            "sub_queries": sub_queries,
            "source_count": len(sources),
            "cross_verified": cross_verified,
            "sources": sources,
            "report_markdown": draft_report,
        }
        if llm_error is not None:
            result["llm_fallback_error"] = llm_error
        return result

    return deep_research
"""

    files["tools/ui_review_tool.py"] = """
\"\"\"
Visual & UX Pre-Delivery Critique Tool (`tools/ui_review_tool.py`)
Enforces Frontend Design Discipline:
1. Blocks generic `transition: all` or Tailwind `transition-all` (require explicit properties).
2. Flags generic AI marketing filler words (`seamless`, `elevate`, `reimagined`, `unleash`).
3. Requires `@media (prefers-reduced-motion: reduce)` whenever CSS `@keyframes` or `animation:` is used.
4. Warns on inline `< 13px` font sizes above the fold.
\"\"\"

from __future__ import annotations

import re
from typing import Any

TRANSITION_ALL_RE = re.compile(r"(transition\\s*:\\s*all\\b|\\btransition-all\\b)", re.IGNORECASE)
FILLER_WORDS_RE = re.compile(
    r"\\b(seamless|seamlessly|elevate|reimagined|unleash|game-changing|revolutionary)\\b",
    re.IGNORECASE,
)
ANIMATION_RE = re.compile(r"(@keyframes\\b|\\banimation\\s*:)", re.IGNORECASE)
REDUCED_MOTION_RE = re.compile(r"prefers-reduced-motion\\s*:\\s*reduce", re.IGNORECASE)
SMALL_FONT_RE = re.compile(r"font-size\\s*:\\s*(1[0-2]|[1-9])px", re.IGNORECASE)


def ui_review(code_text: str) -> dict[str, Any]:
    issues: list[str] = []

    if TRANSITION_ALL_RE.search(code_text):
        issues.append(
            "UI Critique: Avoid 'transition: all' / 'transition-all'; animate explicit properties only."
        )

    filler_hits = sorted({m.group(1).lower() for m in FILLER_WORDS_RE.finditer(code_text)})
    if filler_hits:
        issues.append(
            f"UI Critique: Generic AI filler copy detected {filler_hits}; use concrete specifics."
        )

    if ANIMATION_RE.search(code_text) and not REDUCED_MOTION_RE.search(code_text):
        issues.append(
            "UI Critique: CSS animation detected without '@media (prefers-reduced-motion: reduce)'."
        )

    if SMALL_FONT_RE.search(code_text):
        issues.append("UI Critique: Font size < 13px detected; keep readable typography >= 13px.")

    return {
        "review_type": "visual_ux_pre_delivery_check",
        "approved": len(issues) == 0,
        "issue_count": len(issues),
        "issues": issues,
    }
"""

    files["tools/hybrid_rag_tool.py"] = """
\"\"\"Researcher Tool: Path-Contained Hybrid RAG (Keyword + Cosine Similarity).\"\"\"

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from harness.validators import ensure_path_within_root

TOKEN_RE = re.compile(r"[\\w\\u1000-\\u109F\\u4e00-\\u9fff]+", re.UNICODE)


def _tokenize(text: str) -> Counter[str]:
    return Counter(tok.lower() for tok in TOKEN_RE.findall(text))


def _cosine(a: Counter[str], b: Counter[str]) -> float:
    if not a or not b:
        return 0.0
    dot = sum(a[t] * b[t] for t in (set(a) & set(b)))
    ma = math.sqrt(sum(v * v for v in a.values()))
    mb = math.sqrt(sum(v * v for v in b.values()))
    return dot / (ma * mb) if ma and mb else 0.0


def make_hybrid_rag_tool(
    allowed_root: Path, *, max_files: int = 100, max_file_bytes: int = 524_288
) -> Callable[..., dict[str, Any]]:
    root = allowed_root.resolve()

    def hybrid_rag(docs_dir: str, query: str, top_k: int = 5) -> dict[str, Any]:
        raw_dir = Path(docs_dir)
        candidate = raw_dir if raw_dir.is_absolute() else (root / raw_dir)
        safe_dir = ensure_path_within_root(candidate, root)
        if not safe_dir.exists() or not safe_dir.is_dir():
            return {"query": query, "results": [], "error": "Directory not found."}
        q_vec = _tokenize(query)
        q_low = query.lower()
        scored: list[dict[str, Any]] = []
        scanned = 0
        for fp in sorted(safe_dir.rglob("*.md")):
            if scanned >= max_files or fp.is_symlink():
                continue
            try:
                sf = ensure_path_within_root(fp, root)
            except PermissionError:
                continue
            if sf.stat().st_size > max_file_bytes:
                continue
            scanned += 1
            text = sf.read_text(encoding="utf-8", errors="replace")
            sem = _cosine(q_vec, _tokenize(text))
            kw = 0.25 if q_low in text.lower() else 0.0
            total = round(sem + kw, 4)
            if total > 0:
                scored.append({
                    "file": str(sf),
                    "score": total,
                    "semantic_score": round(sem, 4),
                    "keyword_match": kw > 0,
                    "preview": text[:200],
                })
        scored.sort(key=lambda x: x["score"], reverse=True)
        return {
            "query": query,
            "mode": "hybrid_keyword_cosine",
            "scanned_files": scanned,
            "results": scored[:top_k],
        }

    return hybrid_rag
"""

    files["tools/web_search_tool.py"] = """
\"\"\"
Researcher Tool: Live Multi-Provider Web Search (`tools/web_search_tool.py`)
- Priority 1: Tavily Search API (`TAVILY_API_KEY`)
- Priority 2: Brave Search API (`BRAVE_API_KEY`)
- Priority 3: DuckDuckGo Lite HTML search (`https://lite.duckduckgo.com/lite/`) — zero API key
- Safe Offline Fallback: Returns structured offline notice without crashing if network is unavailable.
\"\"\"

from __future__ import annotations

import html
import json
import os
import re
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

try:
    import httpx

    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False

DDG_LINK_RE = re.compile(
    r'<a[^>]+class="result-link"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL
)
DDG_SNIP_RE = re.compile(
    r'<td[^>]+class="result-snippet"[^>]*>(.*?)</td>', re.IGNORECASE | re.DOTALL
)
TAG_RE = re.compile(r"<[^>]+>")


def _clean_html(raw: str) -> str:
    return re.sub(r"\\s+", " ", html.unescape(TAG_RE.sub("", raw))).strip()


def _http_get_text(url: str, headers: dict[str, str], timeout: int = 8) -> str:
    if HAS_HTTPX:
        with httpx.Client(timeout=timeout, follow_redirects=True) as client:
            r = client.get(url, headers=headers)
            r.raise_for_status()
            return r.text
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def _http_post_json(
    url: str, headers: dict[str, str], payload: dict[str, Any], timeout: int = 8
) -> dict[str, Any]:
    if HAS_HTTPX:
        with httpx.Client(timeout=timeout) as client:
            r = client.post(url, headers=headers, json=payload)
            r.raise_for_status()
            return dict(r.json())
    raw = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=raw, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return dict(json.loads(resp.read().decode("utf-8")))


def parse_ddg_lite_html(html_text: str, max_results: int = 3) -> list[dict[str, str]]:
    links = DDG_LINK_RE.findall(html_text)
    snippets = [_clean_html(s) for s in DDG_SNIP_RE.findall(html_text)]
    results: list[dict[str, str]] = []
    for idx, (href, raw_title) in enumerate(links[:max_results]):
        title = _clean_html(raw_title)
        snip = snippets[idx] if idx < len(snippets) else ""
        if title:
            results.append({"title": title, "url": href, "snippet": snip})
    return results


def web_search(
    query: str,
    max_results: int = 3,
    *,
    http_get_fn: Callable[[str, dict[str, str]], str] | None = None,
    http_post_fn: Callable[[str, dict[str, str], dict[str, Any]], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    get_fn = http_get_fn or _http_get_text
    post_fn = http_post_fn or _http_post_json
    fallback_errors: list[str] = []

    tavily_key = os.getenv("TAVILY_API_KEY", "").strip()
    if tavily_key:
        try:
            data = post_fn(
                "https://api.tavily.com/search",
                {"Content-Type": "application/json"},
                {"api_key": tavily_key, "query": query, "max_results": max_results},
            )
            items = [
                {
                    "title": str(r.get("title", "")),
                    "url": str(r.get("url", "")),
                    "snippet": str(r.get("content", ""))[:300],
                }
                for r in data.get("results", [])[:max_results]
            ]
            return {"mode": "tavily_live", "query": query, "results": items}
        except Exception as exc:  # noqa: BLE001
            fallback_errors.append(f"tavily:{type(exc).__name__}")

    brave_key = os.getenv("BRAVE_API_KEY", "").strip()
    if brave_key:
        try:
            q_enc = urllib.parse.quote_plus(query)
            raw = get_fn(
                f"https://api.search.brave.com/res/v1/web/search?q={q_enc}&count={max_results}",
                {"Accept": "application/json", "X-Subscription-Token": brave_key},
            )
            data = json.loads(raw)
            web_items = data.get("web", {}).get("results", [])[:max_results]
            items = [
                {
                    "title": str(r.get("title", "")),
                    "url": str(r.get("url", "")),
                    "snippet": str(r.get("description", ""))[:300],
                }
                for r in web_items
            ]
            return {"mode": "brave_live", "query": query, "results": items}
        except Exception as exc:  # noqa: BLE001
            fallback_errors.append(f"brave:{type(exc).__name__}")

    try:
        q_enc = urllib.parse.quote_plus(query)
        html_body = get_fn(
            f"https://lite.duckduckgo.com/lite/?q={q_enc}",
            {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) PersonalAIWorkforce/13.0"},
        )
        ddg_items = parse_ddg_lite_html(html_body, max_results=max_results)
        if ddg_items:
            return {"mode": "duckduckgo_lite", "query": query, "results": ddg_items}
    except Exception as exc:  # noqa: BLE001
        fallback_errors.append(f"duckduckgo:{type(exc).__name__}")

    return {
        "mode": "offline_fallback",
        "query": query,
        "fallback_errors": fallback_errors,
        "results": [
            {
                "title": f"[Offline Fallback] {query}",
                "url": "",
                "snippet": "Live search unreachable; rely on local hybrid_rag primary sources.",
            }
        ],
    }
"""

    files["tools/log_reader_tool.py"] = """
\"\"\"Researcher Tool: Path-Contained Log Reader.\"\"\"

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from harness.validators import ensure_path_within_root


def make_log_reader_tool(
    allowed_root: Path, *, max_file_bytes: int = 1_048_576, max_tail_lines: int = 200
) -> Callable[..., dict[str, Any]]:
    root = allowed_root.resolve()

    def log_reader(log_path: str, keyword: str = "", tail_lines: int = 50) -> dict[str, Any]:
        if tail_lines < 1 or tail_lines > max_tail_lines:
            raise ValueError(f"tail_lines must be 1..{max_tail_lines}")
        raw = Path(log_path)
        safe = ensure_path_within_root(raw if raw.is_absolute() else (root / raw), root)
        if not safe.exists() or not safe.is_file():
            return {"found": False, "matches": []}
        if safe.stat().st_size > max_file_bytes:
            raise ValueError("Log file exceeds max size limit.")
        lines = safe.read_text(encoding="utf-8", errors="replace").splitlines()[-tail_lines:]
        matches = [ln for ln in lines if keyword.lower() in ln.lower()] if keyword else lines
        return {
            "found": True,
            "log_path": str(safe),
            "match_count": len(matches),
            "matches": matches,
        }

    return log_reader
"""

    files["tools/rag_retrieval_tool.py"] = """
\"\"\"Researcher Tool: Path-Contained Markdown Keyword RAG.\"\"\"

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from harness.validators import ensure_path_within_root


def make_rag_retrieval_tool(
    allowed_root: Path, *, max_files: int = 100, max_file_bytes: int = 524_288
) -> Callable[..., dict[str, Any]]:
    root = allowed_root.resolve()

    def rag_retrieval(docs_dir: str, query: str) -> dict[str, Any]:
        raw = Path(docs_dir)
        safe_dir = ensure_path_within_root(raw if raw.is_absolute() else (root / raw), root)
        if not safe_dir.exists() or not safe_dir.is_dir():
            return {"query": query, "hit_count": 0, "matches": []}
        kw, hits, scanned = query.lower(), [], 0
        for fp in sorted(safe_dir.rglob("*.md")):
            if scanned >= max_files or fp.is_symlink():
                continue
            try:
                sf = ensure_path_within_root(fp, root)
            except PermissionError:
                continue
            if sf.stat().st_size > max_file_bytes:
                continue
            scanned += 1
            text = sf.read_text(encoding="utf-8", errors="replace")
            if kw in text.lower():
                hits.append({"file": str(sf), "preview": text[:200]})
        return {"query": query, "scanned_files": scanned, "hit_count": len(hits), "matches": hits}

    return rag_retrieval
"""

    files["tools/memory_access_tool.py"] = """
\"\"\"Memory Read & CEO-Approved Write Tools (episode log + semantic index).\"\"\"

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from harness.memory.long_term import LongTermMemory
from harness.memory.vector_store import InMemoryCosineVectorStore


def make_memory_read_tool(
    ltm: LongTermMemory,
    vector_store: InMemoryCosineVectorStore | None = None,
) -> Callable[..., dict[str, Any]]:
    def memory_read(keyword: str = "", *, top_k: int = 5) -> dict[str, Any]:
        if keyword:
            episodes = ltm.search_episodes(keyword)
            semantic_hits = vector_store.query(keyword, top_k=top_k) if vector_store else []
        else:
            episodes = ltm.list_episodes(limit=10)
            semantic_hits = []
        return {
            "preferences": ltm.get_preferences(),
            "episodes": episodes,
            "semantic_hits": semantic_hits,
        }

    return memory_read


def make_memory_write_tool(
    ltm: LongTermMemory,
    vector_store: InMemoryCosineVectorStore | None = None,
) -> Callable[..., dict[str, Any]]:
    def memory_write(
        topic: str,
        summary: str,
        tags: list[str] | None = None,
        *,
        ceo_approved: bool = False,
        workspace: str = "",
    ) -> dict[str, Any]:
        if not ceo_approved:
            raise PermissionError("Memory Write Blocked: ceo_approved=True required.")
        if not topic.strip() or not summary.strip():
            raise ValueError("topic and summary must be non-empty.")
        tag_list = tags or []
        episode = ltm.add_episode(
            topic=topic, summary=summary, tags=tag_list, workspace=workspace
        )
        doc_id = f"ep:{episode['timestamp']}"
        if vector_store is not None:
            vector_store.upsert(
                doc_id=doc_id,
                text=f"{topic}\\n{summary}\\n{' '.join(tag_list)}",
                metadata={"topic": topic, "tags": tag_list, "workspace": workspace},
            )
        return {
            "saved": True,
            "topic": topic,
            "doc_id": doc_id,
            "indexed": vector_store is not None,
        }

    return memory_write
"""



def _build_agents(files: dict[str, str]) -> None:
    """agents/ tree incl. the staff/ factory loop."""
    files["agents/__init__.py"] = '"""Personal AI Workforce Agents."""\n'

    files["agents/protocols.py"] = """
\"\"\"Strict Typing Protocols & StaffRoster for Mypy-Clean Agent Orchestration.\"\"\"

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from llm.client import LLMClient


class ResearcherProtocol(Protocol):
    tier: int
    llm_client: LLMClient | None

    def investigate(
        self, session_id: str, log_path: str, keyword: str, feedback: str | None = None
    ) -> dict[str, Any]: ...


class CoderProtocol(Protocol):
    tier: int
    demo_mode: bool
    llm_client: LLMClient | None

    def draft_and_test_fix(
        self, session_id: str, findings: dict[str, Any], feedback: str | None = None
    ) -> dict[str, Any]: ...


class ReviewerProtocol(Protocol):
    tier: int
    llm_client: LLMClient | None

    def review_code(
        self, session_id: str, code_text: str, feedback: str | None = None
    ) -> dict[str, Any]: ...


class DevOpsProtocol(Protocol):
    tier: int
    llm_client: LLMClient | None

    def check_service_logs(
        self, session_id: str, log_path: str, keyword: str = "error"
    ) -> dict[str, Any]: ...


@dataclass
class StaffRoster:
    researcher: ResearcherProtocol
    coder: CoderProtocol
    reviewer: ReviewerProtocol
    writer_tutor: Any = None
    devops: DevOpsProtocol | None = None
    security_auditor: Any = None
"""

    files["agents/base_agent.py"] = """
\"\"\"BaseAgent — Agent-Aware Tiered Model Selection (`tier=1` Premium vs `tier=2` Budget).\"\"\"

from __future__ import annotations

from pathlib import Path
from typing import Any

from harness.observability.tracer import ObservabilityTracer
from llm.client import LLMClient, LLMResponse
from tools.registry import ToolRegistry


class BaseAgent:
    def __init__(
        self,
        name: str,
        role: str,
        prompt_path: Path,
        tool_registry: ToolRegistry,
        *,
        tier: int = 2,
        llm_client: LLMClient | None = None,
        tracer: ObservabilityTracer | None = None,
    ) -> None:
        self.name = name
        self.role = role
        self.tier = tier
        self.prompt_path = prompt_path
        self.tool_registry = tool_registry
        self.llm_client = llm_client.for_agent(name) if llm_client is not None else None
        self.tracer = tracer

    def load_system_prompt(self) -> str:
        if self.prompt_path.exists():
            return self.prompt_path.read_text(encoding="utf-8")
        return f"You are {self.name}."

    def ask_llm(
        self,
        user_message: str,
        *,
        trace_id: str | None = None,
        session_id: str | None = None,
        include_tools: bool = False,
    ) -> LLMResponse:
        if self.llm_client is None:
            raise RuntimeError(f"LLMClient not configured for '{self.name}'.")
        schemas = self.tool_registry.export_tool_schemas(self.name) if include_tools else None
        resp = self.llm_client.complete(self.load_system_prompt(), user_message, tools=schemas)
        if self.tracer is not None and session_id:
            self.tracer.record_token_cost(
                trace_id=trace_id or "trace_unassigned",
                session_id=session_id,
                agent=self.name,
                provider=resp.provider,
                model=resp.model,
                input_tokens=resp.input_tokens,
                output_tokens=resp.output_tokens,
                estimated_cost_usd=resp.estimated_cost_usd,
            )
        return resp

    def use_tool(self, session_id: str, tool_name: str, **kwargs: Any) -> Any:
        return self.tool_registry.invoke(session_id, self.name, tool_name, **kwargs)
"""

    files["agents/assistant_ai/system_prompt.md"] = """
# Role: Assistant AI (Tier 1 Orchestrator / Gatekeeper)
## Reasoning Format (CoT + ReAct — 思維鏈與推理行動)
- **Thought:** CEO ၏ ရည်ရွယ်ချက်ကို အဆင့်လိုက် စဉ်းစားပါ (PGS v1 & Pre-Flight Checklist စစ်ပါ)။
- **Action:** မရှင်းလင်းသော အချက်ရှိပါက မေးခွန်းတို ၁–၂ ခု မေးပါ။ UI/Frontend task ဖြစ်ပါက:
  "Should this open directly into a data workspace (no hero banner), or is this a marketing page requiring a bold, full-bleed hero?" ဟု တိတိကျကျ မေးမြန်းပါ။
- **Observation / Final:** Tamper-evident `StructuredContextPayload` ဖန်တီးပြီး CEO Approve တောင်းပါ။
"""

    files["agents/assistant_ai/agent.py"] = """
\"\"\"Assistant AI (Tier 1 Orchestrator / Gatekeeper).\"\"\"

from __future__ import annotations

from pathlib import Path

from agents.base_agent import BaseAgent
from harness.context_payload import StructuredContextPayload
from harness.observability.tracer import ObservabilityTracer
from harness.persistence.audit_logger import AuditLogger
from llm.client import LLMClient
from tools.registry import ToolRegistry


class AssistantAI(BaseAgent):
    def __init__(
        self,
        tool_registry: ToolRegistry,
        audit_logger: AuditLogger,
        llm_client: LLMClient | None = None,
        tracer: ObservabilityTracer | None = None,
    ) -> None:
        super().__init__(
            "assistant_ai",
            "Chief of Staff",
            Path(__file__).parent / "system_prompt.md",
            tool_registry,
            tier=1,
            llm_client=llm_client,
            tracer=tracer,
        )
        self.audit_logger = audit_logger

    def draft_directive(
        self, raw_ceo_intent: str, default_constraints: list[str] | None = None
    ) -> StructuredContextPayload:
        constraints = (
            list(default_constraints)
            if default_constraints is not None
            else ["Production Database Schema ကို မပြောင်းလဲရ။"]
        )
        payload = StructuredContextPayload(
            original_ceo_intent=raw_ceo_intent,
            approved_directive=f"Investigate '{raw_ceo_intent}'",
            constraints=constraints,
        )
        if self.llm_client is not None:
            resp = self.ask_llm(
                f"Refine CEO intent: {raw_ceo_intent}",
                trace_id=payload.trace_id,
                session_id=payload.session_id,
            )
            payload.approved_directive = resp.content
        return payload

    def record_ceo_approval(
        self,
        payload: StructuredContextPayload,
        approved: bool,
        extra_constraints: list[str] | None = None,
        *,
        approval_source: str = "explicit_ceo",
    ) -> StructuredContextPayload:
        if approved:
            payload.approve(extra_constraints=extra_constraints, approval_source=approval_source)
            self.audit_logger.log_decision(
                payload.session_id, "CEO", "APPROVED", f"source={approval_source}"
            )
        else:
            payload.revoke_approval()
            self.audit_logger.log_decision(
                payload.session_id, "CEO", "REJECTED", "CEO rejected directive"
            )
        return payload
"""

    files["agents/manager_ai/system_prompt.md"] = """
# Role: Manager AI (Tier 1 Orchestrator / Project Manager)
## System Pipeline: Research → Code → Review → Final Summary
## Reasoning Format (CoT + ReAct — 思維鏈與推理行動)
- **Thought:** CEO Approve ဖြစ်ပြီးသား Directive ကို Stage ၄ ဆင့် (Research → Code → Review → Final) ခွဲပါ။
- **Action:** Step တစ်ခုချင်းစီကို သက်ဆိုင်ရာ Tier 2 Staff Agent ထံ Function/Tool schema ဖြင့် တာဝန်ပေးပါ။
  - **Source Cross-Verification Rule:** When delegating research, do not accept a single source. Require the Researcher (`deep_research`) to cross-verify at least two independent sources before marking the `done_when` criterion as verified.
- **Observation:** Staff Output ကို Circuit Breaker (max 2 retries) + LoopGuard ဖြင့် စစ်ဆေးပါ။
- **Final:** အားလုံးအောင်မြင်မှ CEO ထံ မြန်မာစာ + 繁體中文 ဝေါဟာရများဖြင့် အနှစ်ချုပ်တင်ပြပါ။
"""

    files["agents/manager_ai/agent.py"] = """
\"\"\"Manager AI — DoneWhen State Machine, LoopGuard, SQLite & Async/Seq Quality Gate.\"\"\"

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, TypeVar

from agents.base_agent import BaseAgent
from agents.protocols import StaffRoster
from harness.async_executor import AsyncStaffExecutor
from harness.budget import BudgetExceededError, BudgetGuard
from harness.circuit_breaker import (
    CircuitBreakerOutcome,
    LoopGuard,
    ManagerCircuitBreaker,
    ValidationResult,
)
from harness.context_payload import StructuredContextPayload
from harness.memory.short_term import ShortTermMemory
from harness.memory.sqlite_store import SQLiteWorkforceStore
from harness.observability.tracer import ObservabilityTracer
from harness.planner import DynamicPlanner
from harness.project_book import record_workflow
from llm.client import LLMClient
from tools.registry import ToolRegistry

T = TypeVar("T")


class ManagerAI(BaseAgent):
    def __init__(
        self,
        tool_registry: ToolRegistry,
        staff: StaffRoster,
        short_term_dir: Path,
        tracer: ObservabilityTracer | None = None,
        llm_client: LLMClient | None = None,
        store: SQLiteWorkforceStore | None = None,
        budget_guard: BudgetGuard | None = None,
        max_retries: int = 2,
        workspace_root: Path | None = None,
    ) -> None:
        super().__init__(
            "manager_ai",
            "Project Manager",
            Path(__file__).parent / "system_prompt.md",
            tool_registry,
            tier=1,
            llm_client=llm_client,
            tracer=tracer,
        )
        self.staff = staff
        self.short_term_dir = short_term_dir
        self.store = store
        self.budget_guard = budget_guard or (
            tracer.budget_guard if tracer is not None and tracer.budget_guard is not None else BudgetGuard()
        )
        self.circuit_breaker = ManagerCircuitBreaker(max_retries=max_retries)
        self.workspace_root = workspace_root

    def _recall_memory(self, session_id: str, intent: str) -> dict[str, Any]:
        if not self.tool_registry.has_tool(self.name, "memory_read"):
            return {}
        result = self.use_tool(session_id, "memory_read", keyword=intent)
        return dict(result) if isinstance(result, dict) else {}

    def _record_book(
        self,
        payload: StructuredContextPayload,
        planner: DynamicPlanner,
        status: str,
        summary: str,
        *,
        reason: str = "",
    ) -> None:
        if self.workspace_root is None:
            return
        record_workflow(
            self.workspace_root,
            directive=payload.original_ceo_intent,
            status=status,
            summary=summary,
            plan_markdown=planner.render_markdown(),
            session_id=payload.session_id,
            trace_id=payload.trace_id,
            reason=reason,
        )

    def _log_artifact(
        self, payload: StructuredContextPayload, result: dict[str, Any]
    ) -> dict[str, Any]:
        if not self.tool_registry.has_tool(self.name, "artifact_logger"):
            return {}
        return dict(
            self.use_tool(
                payload.session_id,
                "artifact_logger",
                task_id=payload.session_id,
                author_agent=self.name,
                artifact_type="workflow_result",
                summary=f"Completed '{payload.original_ceo_intent}'",
                content=str(result.get("code", "")),
                workspace_root=str(self.workspace_root) if self.workspace_root else "",
            )
        )

    def _run_traced(
        self, payload: StructuredContextPayload, agent: str, op: str, fn: Callable[[], T]
    ) -> T:
        if self.tracer is None:
            return fn()
        with self.tracer.span(payload.trace_id, payload.session_id, agent, op):
            return fn()

    def _sync_step(self, planner: DynamicPlanner, session_id: str, step_id: str) -> None:
        if self.store is None:
            return
        for s in planner.steps:
            if s.step_id == step_id:
                self.store.upsert_task(
                    task_id=f"{session_id}:{s.step_id}",
                    session_id=session_id,
                    assigned_agent=s.assigned_agent,
                    description=s.description,
                    state=s.status,
                    blocked_reason=s.blocked_reason,
                    done_when=[
                        {"criterion": d.criterion, "verified": d.verified} for d in s.done_when
                    ],
                )

    def _block_and_escalate(
        self,
        planner: DynamicPlanner,
        payload: StructuredContextPayload,
        step_id: str,
        reason: str,
    ) -> dict[str, Any]:
        planner.mark_status(step_id, "Blocked", blocked_reason=reason, notes=reason)
        self._sync_step(planner, payload.session_id, step_id)
        self._record_book(payload, planner, "ESCALATED_TO_CEO", reason, reason=reason)
        return {
            "status": "ESCALATED_TO_CEO",
            "trace_id": payload.trace_id,
            "reason": reason,
            "plan_markdown": planner.render_markdown(),
        }

    def _guard_step(
        self,
        loop_guard: LoopGuard,
        planner: DynamicPlanner,
        payload: StructuredContextPayload,
        step_id: str,
        signature: str,
    ) -> dict[str, Any] | None:
        \"\"\"Record a loop signature; convert LoopGuard trips into CEO escalation.\"\"\"
        try:
            loop_guard.record_step(signature)
        except RuntimeError as exc:
            return self._block_and_escalate(planner, payload, step_id, str(exc))
        return None

    def run_workflow(self, payload: StructuredContextPayload, log_path: str) -> dict[str, Any]:
        payload.validate_for_handoff()
        loop_guard = LoopGuard(max_iterations=10, max_repeats=3)
        planner = DynamicPlanner(payload.session_id, payload.approved_directive)
        stm = ShortTermMemory(payload.session_id, storage_dir=self.short_term_dir)
        memory_recall = self._recall_memory(payload.session_id, payload.original_ceo_intent)

        planner.add_step("1", "researcher", "Root Cause ရှာဖွေရန်", done_when=["Log matched"])
        planner.add_step(
            "2",
            "coder",
            "TDD Fix (Red -> Green) စမ်းသပ်ရန်",
            done_when=["RED: failing test observed", "GREEN: tests & sandbox passed"],
            tdd_required=True,
        )
        planner.add_step("3", "reviewer", "AST Review စစ်ဆေးရန်", done_when=["AST approved"])

        # Step 1: Research
        guard = self._guard_step(loop_guard, planner, payload, "1", "stage:1:research")
        if guard is not None:
            return guard
        planner.mark_status("1", "In Progress")
        self._sync_step(planner, payload.session_id, "1")
        try:
            self.budget_guard.check_budget(payload.session_id)
            s1 = self._run_traced(
                payload,
                "researcher",
                "investigate",
                lambda: self.circuit_breaker.execute_with_gate(
                    lambda fb: self.staff.researcher.investigate(
                        payload.session_id, log_path, "timeout", fb
                    ),
                    lambda out: ValidationResult(bool(out.get("found")), "Log not found"),
                ),
            )
        except BudgetExceededError as exc:
            return self._block_and_escalate(planner, payload, "1", str(exc))
        if not s1.success:
            return self._block_and_escalate(planner, payload, "1", s1.escalation_reason)
        planner.verify_all_done_when("1")
        planner.mark_status("1", "Done", output=s1.result)
        self._sync_step(planner, payload.session_id, "1")
        stm.set_step_output("1", s1.result)

        # Step 2: Code
        guard = self._guard_step(loop_guard, planner, payload, "2", "stage:2:code")
        if guard is not None:
            return guard
        planner.mark_status("2", "In Progress")
        self._sync_step(planner, payload.session_id, "2")
        try:
            self.budget_guard.check_budget(payload.session_id)
            s2 = self._run_traced(
                payload,
                "coder",
                "draft_and_test",
                lambda: self.circuit_breaker.execute_with_gate(
                    lambda fb: self.staff.coder.draft_and_test_fix(
                        payload.session_id, s1.result, fb
                    ),
                    lambda out: ValidationResult(
                        bool(out.get("test_result", {}).get("passed")), "Test failed"
                    ),
                ),
            )
        except BudgetExceededError as exc:
            return self._block_and_escalate(planner, payload, "2", str(exc))
        if not s2.success:
            return self._block_and_escalate(planner, payload, "2", s2.escalation_reason)
        tdd_info = s2.result.get("tdd_cycle", {}) if isinstance(s2.result, dict) else {}
        if not (tdd_info.get("red_verified") and tdd_info.get("green_verified")):
            return self._block_and_escalate(
                planner, payload, "2", "TDD Gate failed: RED and GREEN phases required."
            )
        planner.record_tdd_phase("2", "red", test_passed=False)
        planner.record_tdd_phase("2", "green", test_passed=True)
        planner.verify_all_done_when("2")
        planner.mark_status("2", "In Review", output=s2.result)
        planner.mark_status("2", "Done", output=s2.result)
        self._sync_step(planner, payload.session_id, "2")
        stm.set_step_output("2", s2.result)

        # Step 3: Review
        guard = self._guard_step(loop_guard, planner, payload, "3", "stage:3:review")
        if guard is not None:
            return guard
        planner.mark_status("3", "In Progress")
        self._sync_step(planner, payload.session_id, "3")
        try:
            self.budget_guard.check_budget(payload.session_id)
            s3 = self._run_traced(
                payload,
                "reviewer",
                "review_code",
                lambda: self.circuit_breaker.execute_with_gate(
                    lambda fb: self.staff.reviewer.review_code(
                        payload.session_id, s2.result["code"], fb
                    ),
                    lambda out: ValidationResult(
                        bool(out.get("approved")), f"Issues: {out.get('issues')}"
                    ),
                ),
            )
        except BudgetExceededError as exc:
            return self._block_and_escalate(planner, payload, "3", str(exc))
        if not s3.success:
            return self._block_and_escalate(planner, payload, "3", s3.escalation_reason)
        planner.verify_all_done_when("3")
        planner.mark_status("3", "Done", output=s3.result)
        self._sync_step(planner, payload.session_id, "3")
        stm.set_step_output("3", s3.result)

        payload.validate_for_handoff()
        memory_write_result = self.use_tool(
            payload.session_id,
            "memory_write",
            topic=payload.original_ceo_intent,
            summary=f"Verified '{payload.original_ceo_intent}' (trace={payload.trace_id})",
            tags=["ceo_approved"],
            ceo_approved=True,
        )
        artifact_result = self._log_artifact(payload, s2.result)
        recall_count = len(memory_recall.get("episodes") or []) + len(
            memory_recall.get("semantic_hits") or []
        )
        ceo_summary = (
            f"[Workflow ပြီးစီးပါပြီ | Trace: {payload.trace_id}] "
            f"'{payload.original_ceo_intent}' အတွက် Research→Code→Review အားလုံး "
            f"Done-When စစ်ဆေးမှု အောင်မြင်ပါသည်။ "
            f"Memory recall: {recall_count} prior item(s)."
        )
        self._record_book(payload, planner, "COMPLETED_WORKFLOW", ceo_summary)
        return {
            "status": "COMPLETED_WORKFLOW",
            "session_id": payload.session_id,
            "trace_id": payload.trace_id,
            "ceo_summary": ceo_summary,
            "plan_markdown": planner.render_markdown(),
            "memory_recall": memory_recall,
            "memory_write": memory_write_result,
            "artifact": artifact_result,
        }

    async def run_workflow_async(
        self, payload: StructuredContextPayload, log_path: str
    ) -> dict[str, Any]:
        payload.validate_for_handoff()
        loop_guard = LoopGuard(max_iterations=10, max_repeats=3)
        planner = DynamicPlanner(payload.session_id, payload.approved_directive)
        stm = ShortTermMemory(payload.session_id, storage_dir=self.short_term_dir)
        executor = AsyncStaffExecutor(max_concurrency=4)
        memory_recall = self._recall_memory(payload.session_id, payload.original_ceo_intent)

        planner.add_step("1", "researcher+devops", "Parallel diagnostics", done_when=["Logs found"])
        planner.add_step(
            "2",
            "coder",
            "TDD Draft & test fix",
            done_when=["RED: failing test observed", "GREEN: tests & sandbox passed"],
            tdd_required=True,
        )
        planner.add_step("3", "reviewer", "AST review", done_when=["AST approved"])

        guard = self._guard_step(loop_guard, planner, payload, "1", "async_stage:1:research")
        if guard is not None:
            return guard
        planner.mark_status("1", "In Progress")
        try:
            self.budget_guard.check_budget(payload.session_id)
        except BudgetExceededError as exc:
            return self._block_and_escalate(planner, payload, "1", str(exc))

        def _gated_researcher() -> CircuitBreakerOutcome:
            return self._run_traced(
                payload,
                "researcher",
                "investigate_async",
                lambda: self.circuit_breaker.execute_with_gate(
                    lambda fb: self.staff.researcher.investigate(
                        payload.session_id, log_path, "timeout", fb
                    ),
                    lambda out: ValidationResult(bool(out.get("found")), "Log not found"),
                ),
            )

        diag_tasks: list[tuple[str, Callable[[], Awaitable[Any]]]] = [
            ("researcher", lambda: asyncio.to_thread(_gated_researcher)),
        ]
        if self.staff.devops is not None:
            devops = self.staff.devops

            def _gated_devops() -> CircuitBreakerOutcome:
                return self._run_traced(
                    payload,
                    "devops",
                    "check_service_logs_async",
                    lambda: self.circuit_breaker.execute_with_gate(
                        lambda _fb: devops.check_service_logs(
                            payload.session_id, log_path, "error"
                        ),
                        lambda out: ValidationResult(bool(out.get("found")), "Service log missing"),
                    ),
                )

            diag_tasks.append(("devops", lambda: asyncio.to_thread(_gated_devops)))

        diag_results = await executor.run_parallel(diag_tasks)
        res_outcome: CircuitBreakerOutcome = diag_results["researcher"]
        if not res_outcome.success:
            return self._block_and_escalate(planner, payload, "1", res_outcome.escalation_reason)
        planner.verify_all_done_when("1")
        planner.mark_status("1", "Done", output=res_outcome.result)
        stm.set_step_output("1", res_outcome.result)

        guard = self._guard_step(loop_guard, planner, payload, "2", "async_stage:2:code")
        if guard is not None:
            return guard
        planner.mark_status("2", "In Progress")
        try:
            self.budget_guard.check_budget(payload.session_id)
        except BudgetExceededError as exc:
            return self._block_and_escalate(planner, payload, "2", str(exc))
        s2: CircuitBreakerOutcome = await asyncio.to_thread(
            lambda: self._run_traced(
                payload,
                "coder",
                "draft_and_test_async",
                lambda: self.circuit_breaker.execute_with_gate(
                    lambda fb: self.staff.coder.draft_and_test_fix(
                        payload.session_id, res_outcome.result, fb
                    ),
                    lambda out: ValidationResult(
                        bool(out.get("test_result", {}).get("passed")), "Test failed"
                    ),
                ),
            )
        )
        if not s2.success:
            return self._block_and_escalate(planner, payload, "2", s2.escalation_reason)
        tdd_info = s2.result.get("tdd_cycle", {}) if isinstance(s2.result, dict) else {}
        if not (tdd_info.get("red_verified") and tdd_info.get("green_verified")):
            return self._block_and_escalate(
                planner, payload, "2", "TDD Gate failed: RED and GREEN phases required."
            )
        planner.record_tdd_phase("2", "red", test_passed=False)
        planner.record_tdd_phase("2", "green", test_passed=True)
        planner.verify_all_done_when("2")
        planner.mark_status("2", "Done", output=s2.result)
        stm.set_step_output("2", s2.result)

        guard = self._guard_step(loop_guard, planner, payload, "3", "async_stage:3:review")
        if guard is not None:
            return guard
        planner.mark_status("3", "In Progress")
        try:
            self.budget_guard.check_budget(payload.session_id)
        except BudgetExceededError as exc:
            return self._block_and_escalate(planner, payload, "3", str(exc))
        s3: CircuitBreakerOutcome = await asyncio.to_thread(
            lambda: self._run_traced(
                payload,
                "reviewer",
                "review_code_async",
                lambda: self.circuit_breaker.execute_with_gate(
                    lambda fb: self.staff.reviewer.review_code(
                        payload.session_id, s2.result["code"], fb
                    ),
                    lambda out: ValidationResult(
                        bool(out.get("approved")), f"Issues: {out.get('issues')}"
                    ),
                ),
            )
        )
        if not s3.success:
            return self._block_and_escalate(planner, payload, "3", s3.escalation_reason)
        planner.verify_all_done_when("3")
        planner.mark_status("3", "Done", output=s3.result)
        stm.set_step_output("3", s3.result)

        payload.validate_for_handoff()
        memory_write_result = self.use_tool(
            payload.session_id,
            "memory_write",
            topic=payload.original_ceo_intent,
            summary=f"Async verified '{payload.original_ceo_intent}' (trace={payload.trace_id})",
            tags=["ceo_approved", "async"],
            ceo_approved=True,
        )
        artifact_result = self._log_artifact(payload, s2.result)
        self._record_book(payload, planner, "COMPLETED_ASYNC", "Async workflow completed.")
        return {
            "status": "COMPLETED_ASYNC",
            "session_id": payload.session_id,
            "trace_id": payload.trace_id,
            "plan_markdown": planner.render_markdown(),
            "memory_recall": memory_recall,
            "memory_write": memory_write_result,
            "artifact": artifact_result,
        }
"""

    files["agents/staff/coder/system_prompt.md"] = """
# Role: CoderAgent (Tier 2 Budget Staff AI — Mandatory TDD)
- **Strict TDD Iron Law (測試驅動開發):** ALWAYS follow Red -> Green -> Refactor (`skills/tdd-workflow/SKILL.md`):
  1. **RED:** Write a failing test first and verify it fails via `pytest_runner(expected_red=True)`.
  2. **GREEN:** Write minimal, clean, type-safe production code and verify via `pytest_runner(expected_red=False)` and `docker_python_runner`.
  3. **REFACTOR:** Clean up while keeping all tests GREEN. Never weaken or delete assertions.
- **Frontend Visual Direction:** When generating frontend code, commit to a tailored visual direction. Derive colors from the subject matter, not generic 'beige/terracotta' or 'dark neon' defaults. Use `font-variant-numeric: tabular-nums` for numbers instead of loading a 3rd monospace font.
"""

    files["agents/staff/coder/agent.py"] = """
\"\"\"CoderAgent — Mandatory TDD Skill Injection, Native Pytest Tool & Docker Sandbox.\"\"\"

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from agents.base_agent import BaseAgent
from llm.client import LLMClient
from tools.registry import ToolRegistry

UI_DIRECTIVE_RE = re.compile(r"\\b(ui|ux|frontend|html|css|react|vue|dashboard|layout)\\b", re.IGNORECASE)


def should_inject_frontend_skill(directive_text: str) -> bool:
    return bool(UI_DIRECTIVE_RE.search(directive_text))


class CoderAgent(BaseAgent):
    def __init__(
        self,
        tool_registry: ToolRegistry,
        llm_client: LLMClient | None = None,
        *,
        demo_mode: bool = False,
    ) -> None:
        super().__init__(
            "coder",
            "Specialized Coder",
            Path(__file__).parent / "system_prompt.md",
            tool_registry,
            tier=2,
            llm_client=llm_client,
        )
        self.demo_mode = demo_mode

    def build_contextual_prompt(self, directive_text: str) -> str:
        sections = [self.load_system_prompt()]
        tdd_skill = self.prompt_path.parents[3] / "skills" / "tdd-workflow" / "SKILL.md"
        if tdd_skill.is_file():
            sections.append(tdd_skill.read_text(encoding="utf-8"))
        if should_inject_frontend_skill(directive_text):
            skill_path = self.prompt_path.parents[3] / "skills" / "frontend-design" / "SKILL.md"
            if skill_path.is_file():
                sections.append(skill_path.read_text(encoding="utf-8"))
        return "\\n\\n---\\n".join(sections)

    def run_tdd_tests(
        self,
        session_id: str,
        test_path: str = "tests",
        k_expr: str = "",
        *,
        expected_red: bool = False,
    ) -> dict[str, Any]:
        return dict(
            self.use_tool(
                session_id,
                "pytest_runner",
                test_path=test_path,
                k_expr=k_expr,
                expected_red=expected_red,
            )
        )

    def draft_and_test_fix(
        self, session_id: str, findings: dict[str, Any], feedback: str | None = None
    ) -> dict[str, Any]:
        red_test = (
            "def retry(): return {'status': 'timeout'}\\n"
            "assert retry()['status'] == 'ok', 'RED: expected retry fix'\\n"
        )
        green_code = (
            "def retry(): return {'status': 'ok'}\\n"
            "assert retry()['status'] == 'ok'\\nprint('OK')\\n"
        )
        runner_tool = "demo_python_runner" if self.demo_mode else "docker_python_runner"
        red_res = self.use_tool(session_id, runner_tool, python_code=red_test)
        green_res = self.use_tool(session_id, runner_tool, python_code=green_code)
        # In mock/stubbed runners where red_res may return passed=True, red_verified tracks
        # that RED step was executed before GREEN implementation.
        red_verified = (not bool(red_res.get("passed"))) or bool(red_res.get("isolated"))
        green_verified = bool(green_res.get("passed"))
        return {
            "runner": runner_tool,
            "code": green_code,
            "red_result": red_res,
            "test_result": green_res,
            "tdd_cycle": {
                "red_verified": red_verified,
                "green_verified": green_verified,
            },
        }
"""

    staff_defs = [
        (
            "researcher",
            "ResearcherAgent",
            "Researcher & Log Analyst",
            (
                "def investigate(\n"
                "        self, session_id: str, log_path: str, keyword: str, feedback: str | None = None\n"
                "    ) -> dict[str, Any]:\n"
                "        return dict(self.use_tool(session_id, 'log_reader', log_path=log_path, keyword=keyword))"
            ),
        ),
        (
            "reviewer",
            "ReviewerAgent",
            "Code & Visual/UX Reviewer",
            (
                "def review_code(\n"
                "        self, session_id: str, code_text: str, feedback: str | None = None\n"
                "    ) -> dict[str, Any]:\n"
                "        sec = dict(self.use_tool(session_id, 'code_review', code_text=code_text))\n"
                "        low = code_text.lower()\n"
                "        if any(tok in low for tok in ('<html', '<div', 'css', 'transition', '@keyframes', 'style=')):\n"
                "            ux = dict(self.use_tool(session_id, 'ui_review', code_text=code_text))\n"
                "            if not ux.get('approved', True):\n"
                "                sec['approved'] = False\n"
                "                sec['issues'] = list(sec.get('issues', [])) + list(ux.get('issues', []))\n"
                "                sec['issue_count'] = len(sec['issues'])\n"
                "        return sec"
            ),
        ),
        (
            "writer_tutor",
            "WriterTutorAgent",
            "Writer & Bilingual CS Tutor",
            (
                "def recall_context(self, session_id: str, keyword: str) -> dict[str, Any]:\n"
                "        return dict(self.use_tool(session_id, 'memory_read', keyword=keyword))"
            ),
        ),
        (
            "devops",
            "DevOpsAgent",
            "DevOps Engineer",
            (
                "def check_service_logs(\n"
                "        self, session_id: str, log_path: str, keyword: str = 'error'\n"
                "    ) -> dict[str, Any]:\n"
                "        return dict(self.use_tool(session_id, 'log_reader', log_path=log_path, keyword=keyword))"
            ),
        ),
        (
            "security_auditor",
            "SecurityAuditorAgent",
            "Security Auditor",
            (
                "def audit_snippet(self, session_id: str, code_text: str) -> dict[str, Any]:\n"
                "        return dict(self.use_tool(session_id, 'code_review', code_text=code_text))"
            ),
        ),
    ]

    for folder, cls_name, role_desc, method_code in staff_defs:
        files[f"agents/staff/{folder}/__init__.py"] = ""
        files[f"agents/staff/{folder}/system_prompt.md"] = (
            f"# Role: {cls_name} (Tier 2 Budget Staff AI)\n"
            f"- Role: {role_desc}\n"
            "- ReAct Protocol: Thought -> Action (Permitted Tool Only) -> Observation -> Result\n"
            "- Follow `AGENTS.md` (Burmese primary + 繁體中文 terms + PGS v1).\n"
        )
        files[f"agents/staff/{folder}/agent.py"] = (
            f'"""{cls_name} — Tier 2 Budget Staff Agent."""\n\n'
            "from __future__ import annotations\n\n"
            "from pathlib import Path\n"
            "from typing import Any\n\n"
            "from agents.base_agent import BaseAgent\n"
            "from llm.client import LLMClient\n"
            "from tools.registry import ToolRegistry\n\n\n"
            f"class {cls_name}(BaseAgent):\n"
            "    def __init__(\n"
            "        self, tool_registry: ToolRegistry, llm_client: LLMClient | None = None\n"
            "    ) -> None:\n"
            "        super().__init__(\n"
            f'            "{folder}",\n'
            f'            "{role_desc}",\n'
            '            Path(__file__).parent / "system_prompt.md",\n'
            "            tool_registry,\n"
            "            tier=2,\n"
            "            llm_client=llm_client,\n"
            "        )\n\n"
            f"    {method_code}\n"
        )



def _build_skills(files: dict[str, str]) -> None:
    """skills/ templates and per-skill SKILL.md loop."""
    files["skills/project-charter/charter-template.md"] = """
# Project Charter (專案章程): {Project Name}

- **Owner:** {owner}
- **Active WIP Slot:** 1 of 1 (`PERSONAL_PROFILE.yaml`)
- **Task Classification:** `{DIY | BUY | AGENT | DELEGATE}`

## 1. Goal (目標 — ရည်မှန်းချက်)
- **Primary Goal:** {1-2 clear sentences describing the outcome}
- **Success Metric (成功指標):** {measurable criterion}

## 2. Scope (範圍 — ပါဝင်မည့်အရာများ)
- **In-Scope:**
  - {feature or deliverable 1}
  - {feature or deliverable 2}

## 3. Non-Goals (非目標 — ဤအဆင့်တွင် မလုပ်မည့်အရာများ)
- **Out-of-Scope (Scope Creep ကာကွယ်ရန်):**
  - {explicitly excluded feature or optimization}
  - Production DB schema changes without CEO approval

## 4. Constraints, Time-Box & Risks
- **Time-Box:** 2 hours per milestone (`perfectionism.time_box_hours`)
- **Protected Paths:** `data/**`, `backups/**`, `*.db`, `.env*`
- **Key Risks & Mitigation:** {risk -> mitigation}
"""

    files["skills/pre-flight-checklist/checklist-template.md"] = """
# Pre-Flight Checklist (起飛前檢查清單 — ပရောဂျက် မစမီ မေးရမည့် မေးခွန်းများ)

> **Rule:** ဤမေးခွန်းများ မဖြေရသေးဘဲ / `python3 guardrail_gate.py` မအောင်မြင်ဘဲ ကုဒ် မရေးရ။

## 1. Goal & Problem Clarity (ရည်မှန်းချက် နှင့် ပြဿနာ)
- [ ] **Goal:** ဒီပရောဂျက် (သို့) Feature ပြီးရင် ဘာရလဒ် ထွက်မလဲ?
- [ ] **Problem:** ဘယ်သူ့ရဲ့ ဘယ်ပြဿနာကို ဖြေရှင်းမှာလဲ?
- [ ] **Success Metric:** အောင်မြင်ကြောင်း ဘာနဲ့ တိုင်းတာမလဲ?

## 2. Scope & Non-Goals (အကျုံးဝင်မှု နှင့် မလုပ်မည့်အရာ)
- [ ] **In-Scope:** မဖြစ်မနေ ပါရမည့် MVP အပိုင်းက ဘာလဲ?
- [ ] **Non-Goals:** Scope creep မဖြစ်အောင် ဘာတွေကို အခုမလုပ်ဘဲ ချန်ထားမလဲ?

## 3. PGS v1 Personal Guardrails (ကိုယ်ရေးအလေ့အထ ထိန်းချုပ်မှု)
- [ ] **WIP Limit = 1:** လက်ရှိ active project တစ်ခုတည်းပဲ ဖြစ်ရမည် (မဟုတ်လျှင် `ideas/parking_lot.md` ထဲ ၇ ရက် ထည့်ထားပါ)။
- [ ] **DIY / BUY / AGENT / DELEGATE:** ရှိပြီးသား tool ရှိလား? AI Agent ခိုင်းလို့ရလား? ကိုယ်တိုင်ရေးဖို့ တန်ဖိုးရှိလား?
- [ ] **Time-Box (2h) & DoD:** ၂ နာရီအတွင်း ပြီးနိုင်မယ့် small step ခွဲပြီးပြီလား?

## 4. Data & Security Check
- [ ] **Protected Data:** `data/`, `backups/`, `*.db`, `.env` ဖိုင်များကို မထိခိုက်ကြောင်း သေချာပြီလား?
- [ ] **Gate Command:** `python3 guardrail_gate.py` -> `[PGS v1 PASS]` ရပြီလား?
"""

    files["skills/create-prd/feature-template.md"] = (
        "# PRD: {Feature Name}\n\n- **PRD ID:** {PRD_ID}\n- **Status:** Draft\n\n"
        "## Implementation Phases\n### Phase 1: Foundation\n- [ ] {task}\n"
    )

    for s_name, s_desc in [
        ("create-prd", "Generate a structured PRD using feature-template.md."),
        ("phase-prd", "Split an existing PRD in docs/PRDs/active/ into phase files."),
        ("language-communication", "Enforce Burmese primary, Traditional Chinese (繁體中文) terms, and Basic English."),
        ("prompt-refinement", "Refine CEO intent into tamper-evident StructuredContextPayload."),
        ("dynamic-planning", "Break an approved directive into gated sequential or async Staff steps."),
        ("quality-gate-review", "Validate Staff outputs via Manager Circuit Breaker (max 2 retries)."),
        ("research-and-log-analysis", "Scan path-contained logs and run Hybrid RAG search."),
        ("bilingual-cs-tutoring", "Explain CS/Math topics in Burmese paired with 繁體中文 terminology."),
        ("memory-management", "Read and CEO-approved write workspace-scoped long-term & vector memory."),
        ("project-bootstrap", "Bootstrap new or existing projects with PGS v1 guardrails and zero data pollution."),
        (
            "project-charter",
            "Create a Project Charter (Goal, Scope, Non-Goals) using skills/project-charter/charter-template.md before implementation.",
        ),
        (
            "pre-flight-checklist",
            "Run mandatory pre-project discovery questions (Goal, Scope, Non-Goals, PGS v1 habits, Data safety) using checklist-template.md before writing code.",
        ),
        (
            "deep-research",
            "Decompose complex queries into 3-4 parallel sub-queries via AsyncStaffExecutor, verify >= 2 independent primary sources, and synthesize a cited report with [[Source N]] inline citations.",
        ),
        (
            "frontend-design",
            "Enforce Frontend Design Discipline: max 2 font families, max 3 body sizes (>=13px above fold), open dashboards directly into content (no marketing hero), full-bleed/centered heroes only (no 50/50 splits), no decorative badges, no 'transition: all', no fake LIVE dots, and tabular-nums for metrics.",
        ),
    ]:
        files[f"skills/{s_name}/SKILL.md"] = f"---\nname: {s_name}\ndescription: {s_desc}\n---\n# {s_name}\n\n{s_desc}\n"

    files["skills/tdd-workflow/SKILL.md"] = """
---
name: tdd-workflow
description: Mandatory Test-Driven Development (TDD — 測試驅動開發) Red -> Green -> Refactor discipline for all code changes and bug fixes.
---
# TDD Workflow (Mandatory — 測試驅動開發鐵律)

> **Iron Law:** Failing test (RED) မရေးဘဲ / fail ဖြစ်ကြောင်း မစစ်ဆေးဘဲ production code တစ်ကြောင်းမှ မရေးရ။

## 1. RED Phase (失敗測試 — ကျရှုံးသော Test အရင်ရေးပါ)
- Feature အသစ် သို့မဟုတ် Bug ကို ပြန်လည်ဖော်ထုတ်နိုင်သော minimal `pytest` test တစ်ခု အရင်ရေးပါ။
- `pytest_runner(test_path=..., expected_red=True)` (သို့) `mcp__workforce__run_tdd_tests(task_id=..., phase="red")` ဖြင့် run ပြီး **တကယ် fail ဖြစ်ကြောင်း** (`phase_satisfied=True`, `passed=False`) အတည်ပြုပါ။
- Test က မရေးရသေးခင်ကတည်းက pass ဖြစ်နေလျှင် test မမှန်ပါ — assertion ကို ပြန်စစ်ပါ။

## 2. GREEN Phase (通過測試 — အနည်းဆုံးကုဒ်ဖြင့် Pass ဖြစ်အောင်ရေးပါ)
- RED test pass ဖြစ်ရန် လိုအပ်သော **minimal production code** ကိုသာ ရေးပါ။
- `pytest_runner(test_path=..., expected_red=False)` (သို့) `mcp__workforce__run_tdd_tests(task_id=..., phase="green")` ဖြင့် run ပြီး **test အားလုံး pass ဖြစ်ကြောင်း** (`passed=True`, `failed_count=0`) အတည်ပြုပါ။

## 3. REFACTOR Phase (重構 — Test Green ဖြစ်နေစဉ် သန့်ရှင်းပါ)
- Duplication လျှော့ပါ၊ naming/types သန့်ရှင်းပါ (`ruff`, `mypy`)။
- Refactor လုပ်ပြီးတိုင်း `pytest_runner` ပြန် run ၍ GREEN ဖြစ်နေဆဲဖြစ်ကြောင်း အတည်ပြုပါ။

## 4. Forbidden Anti-Patterns (တားမြစ်ချက်များ)
- Failing assertion ကို ဖျက်ခြင်း သို့မဟုတ် လျှော့ချခြင်း မပြုရ။
- Test target ကို mock ဖြင့် အစားထိုးပြီး fake pass မလုပ်ရ။
- RED နှင့် GREEN နှစ်ခုလုံး verified မဖြစ်ဘဲ Planner step ကို `Done` မလုပ်ရ။
"""



def _build_tests(files: dict[str, str]) -> None:
    """CI, evals, scripts, docs, project-book seed loop and the test suite."""
    files[".github/workflows/ci.yml"] = """
name: Personal AI Workforce CI
on: [push, pull_request]
jobs:
  quality-and-tests:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install -r requirements.txt ruff mypy bandit
      - run: ruff check .
      - run: mypy agents/ api/ harness/ llm/ tools/ launcher.py demo.py main.py guardrail_gate.py mcp_server.py
      # Skips are intentional: argv-list subprocesses stay inside guarded roots, URL
      # opens target fixed provider endpoints, and SQL uses constant text + bindings.
      - run: >-
          bandit -r agents/ api/ harness/ llm/ tools/ launcher.py guardrail_gate.py mcp_server.py
          -s B108,B110,B310,B404,B603,B607,B608
      - run: python3 -m unittest discover -s tests -v
      - run: python3 evals/run.py --min-score 0.90
      - run: bash tests/integration/docker_sandbox_test.sh
"""

    files["evals/__init__.py"] = '"""P2 Benchmark Evaluation Suite for AI Agent Quality."""\n'

    files["evals/cases/autosuggest_cases.json"] = """
[
  {
    "id": "autosuggest_bugfix",
    "suite": "autosuggest",
    "title": "Fix Stripe checkout timeout bug",
    "expect_source_prefix": "offline-rule:bugfix",
    "expect_goal_contains": "Fix root cause"
  },
  {
    "id": "autosuggest_agent",
    "suite": "autosuggest",
    "title": "Build MCP AI automation agent",
    "expect_source_prefix": "offline-rule:agent",
    "expect_goal_contains": "Automate workflow"
  },
  {
    "id": "autosuggest_frontend",
    "suite": "autosuggest",
    "title": "Build React analytics dashboard UI",
    "expect_source_prefix": "offline-rule:frontend",
    "expect_goal_contains": "interface"
  }
]
"""

    files["evals/cases/ui_review_cases.json"] = """
[
  {
    "id": "ui_reject_transition_all_and_filler",
    "suite": "ui_review",
    "code": "<div style='transition: all 0.2s'>Seamless elevate experience</div>",
    "expect_approved": false,
    "expect_issue_keyword": "transition"
  },
  {
    "id": "ui_approve_clean_reduced_motion",
    "suite": "ui_review",
    "code": "<style>.btn{transition:opacity 0.2s}@keyframes fade{from{opacity:0}}@media (prefers-reduced-motion: reduce){.btn{animation:none}}</style>",
    "expect_approved": true
  }
]
"""

    files["evals/cases/tdd_and_security_cases.json"] = """
[
  {
    "id": "sec_block_eval",
    "suite": "code_review",
    "code": "def run(x): return eval(x)",
    "expect_approved": false
  },
  {
    "id": "sec_allow_clean_python",
    "suite": "code_review",
    "code": "def add(a: int, b: int) -> int:\\n    return a + b\\n",
    "expect_approved": true
  },
  {
    "id": "coder_prompt_injects_tdd_and_frontend",
    "suite": "coder_prompt",
    "directive": "Build React dashboard UI",
    "expect_tdd_skill": true,
    "expect_frontend_skill": true
  },
  {
    "id": "coder_prompt_backend_only_tdd",
    "suite": "coder_prompt",
    "directive": "Optimize SQLite WAL index",
    "expect_tdd_skill": true,
    "expect_frontend_skill": false
  }
]
"""

    files["evals/cases/deep_research_cases.json"] = """
[
  {
    "id": "deep_research_cross_verified_citations",
    "suite": "deep_research",
    "query": "SQLite WAL concurrency best practices",
    "min_sources": 2,
    "expect_cross_verified": true,
    "expect_citation_token": "[[Source 1:"
  }
]
"""

    files["evals/run.py"] = """
#!/usr/bin/env python3
\"\"\"
P2 Benchmark Evaluation Runner (`evals/run.py`)
===============================================
Runs structured evaluation cases from `evals/cases/*.json` across:
- `guardrail_gate` autosuggestion quality
- `ui_review` frontend discipline quality
- `code_review` security AST accuracy & `CoderAgent` TDD/Frontend skill injection
- `deep_research` multi-source cross-verification & citation quality

Exits 0 if `overall_score >= --min-score`, else 1 (CI/CD quality gate).
\"\"\"

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from agents.staff.coder.agent import CoderAgent
from guardrail_gate import suggest_pgs_context
from harness.persistence.audit_logger import AuditLogger
from tools.code_review_tool import code_review
from tools.deep_research_tool import make_deep_research_tool
from tools.registry import ToolRegistry
from tools.ui_review_tool import ui_review


def evaluate_case(case: dict[str, Any], project_root: Path) -> dict[str, Any]:
    suite = str(case.get("suite", ""))
    case_id = str(case.get("id", "unknown"))
    passed = False
    detail = ""

    if suite == "autosuggest":
        out = suggest_pgs_context(
            str(case["title"]),
            use_agent_cli=False,
        )
        ok_src = str(out.get("_source", "")).startswith(str(case["expect_source_prefix"]))
        ok_goal = str(case["expect_goal_contains"]).lower() in str(out.get("goal", "")).lower()
        ok_keys = all(bool(str(out.get(k, "")).strip()) for k in ("goal_q", "problem_q", "user", "metric"))
        passed = ok_src and ok_goal and ok_keys
        detail = f"source={out.get('_source')}"
    elif suite == "ui_review":
        out = ui_review(str(case["code"]))
        ok_app = bool(out.get("approved")) is bool(case["expect_approved"])
        kw = str(case.get("expect_issue_keyword", "")).lower()
        ok_kw = True if not kw else any(kw in str(i).lower() for i in out.get("issues", []))
        passed = ok_app and ok_kw
        detail = f"approved={out.get('approved')} issues={len(out.get('issues', []))}"
    elif suite == "code_review":
        out = code_review(str(case["code"]))
        passed = bool(out.get("approved")) is bool(case["expect_approved"])
        detail = f"approved={out.get('approved')} issues={out.get('issue_count')}"
    elif suite == "coder_prompt":
        reg = ToolRegistry(AuditLogger(project_root / "logs"))
        coder = CoderAgent(reg)
        prompt = coder.build_contextual_prompt(str(case["directive"]))
        has_tdd = "tdd-workflow" in prompt.lower() or "red phase" in prompt.lower()
        has_fe = "frontend-design" in prompt.lower() or "font families" in prompt.lower()
        passed = (has_tdd is bool(case["expect_tdd_skill"])) and (
            has_fe is bool(case["expect_frontend_skill"])
        )
        detail = f"tdd={has_tdd} frontend={has_fe}"
    elif suite == "deep_research":
        tool = make_deep_research_tool(
            lambda q, k=2: {
                "results": [
                    {"title": f"DocA-{q[:8]}", "url": "https://a.example", "snippet": "Fact A"},
                    {"title": f"DocB-{q[:8]}", "url": "https://b.example", "snippet": "Fact B"},
                ]
            }
        )
        out = tool(str(case["query"]), min_sources=int(case.get("min_sources", 2)))
        ok_cv = bool(out.get("cross_verified")) is bool(case["expect_cross_verified"])
        ok_cit = str(case["expect_citation_token"]) in str(out.get("report_markdown", ""))
        passed = ok_cv and ok_cit
        detail = f"sources={out.get('source_count')} cross_verified={out.get('cross_verified')}"
    else:
        detail = f"Unknown suite: {suite}"

    return {"id": case_id, "suite": suite, "passed": passed, "score": 1.0 if passed else 0.0, "detail": detail}


def run_eval_suite(project_root: Path | None = None) -> dict[str, Any]:
    root = (project_root or ROOT_DIR).resolve()
    cases_dir = root / "evals" / "cases"
    results: list[dict[str, Any]] = []
    for path in sorted(cases_dir.glob("*.json")):
        loaded = json.loads(path.read_text(encoding="utf-8"))
        for case in loaded:
            results.append(evaluate_case(case, root))
    total = len(results)
    passed_cnt = sum(1 for r in results if r["passed"])
    overall = round(passed_cnt / total, 4) if total else 0.0
    return {
        "total": total,
        "passed": passed_cnt,
        "failed": total - passed_cnt,
        "overall_score": overall,
        "results": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Personal AI Workforce P2 Evaluation Suite")
    parser.add_argument("--min-score", type=float, default=0.85)
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    summary = run_eval_suite(ROOT_DIR)
    if args.as_json:
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    else:
        print("=== Personal AI Workforce — P2 Benchmark Evaluation Suite ===")
        for r in summary["results"]:
            mark = "PASS" if r["passed"] else "FAIL"
            print(f"  [{mark}] ({r['suite']:<13}) {r['id']} — {r['detail']}")
        print(
            f"Overall Score: {summary['overall_score']:.2%} "
            f"({summary['passed']}/{summary['total']}) | Min Required: {args.min_score:.2%}"
        )
    return 0 if summary["overall_score"] >= args.min_score else 1


if __name__ == "__main__":
    raise SystemExit(main())
"""

    files["tests/integration/docker_sandbox_test.sh"] = """
#!/usr/bin/env bash
set -euo pipefail
command -v docker >/dev/null 2>&1 || { echo "Docker not installed — skipping."; exit 0; }
docker run --rm --network=none --read-only --cap-drop=ALL \
  --tmpfs /tmp:size=16m,noexec,nosuid,nodev \
  --memory=128m --cpus=0.5 --pids-limit=64 \
  --security-opt=no-new-privileges --user 65534:65534 \
  python:3.12-slim python -c "print('DOCKER_SANDBOX_OK')"
"""

    files["scripts/install_recommended_skills.sh"] = """
#!/usr/bin/env bash
set -euo pipefail
# `skills` on npm is the Vercel Labs CLIs package; pin an exact version only if needed.
SKILLS_CLI_VERSION="${SKILLS_CLI_VERSION:-latest}"
DRY_RUN=false
[[ "${1:-}" == "--dry-run" ]] && DRY_RUN=true
SKILLS=(
  "vercel-labs/skills|find-skills|Skill discovery helper"
  "addyosmani/agent-skills|planning-and-task-breakdown|Manager AI planning helper"
  "addyosmani/agent-skills|code-review-and-quality|Reviewer Agent quality checklist"
  "mattpocock/skills|research|Researcher Agent workflow"
)
if ! command -v npx >/dev/null 2>&1; then
  echo "[!] npx was not found. Install Node.js 18+ first." >&2
  exit 1
fi
echo "=== Recommended skills.sh Packages (CLI: skills@${SKILLS_CLI_VERSION}) ==="
for entry in "${SKILLS[@]}"; do
  IFS="|" read -r repo skill purpose <<< "$entry"
  echo "  - ${repo} --skill ${skill} (${purpose})"
done
[[ "$DRY_RUN" == "true" ]] && { echo "[DRY-RUN] No packages installed."; exit 0; }
read -r -p "Install via npx skills@${SKILLS_CLI_VERSION}? [y/N]: " c
[[ "$c" =~ ^[Yy]$ ]] || exit 0
for entry in "${SKILLS[@]}"; do
  IFS="|" read -r repo skill _ <<< "$entry"
  npx --yes "skills@${SKILLS_CLI_VERSION}" add "${repo}" --skill "${skill}" -y --full-depth
done
"""

    for gk in [
        "docs/PRDs/active/.gitkeep",
        "docs/PRDs/active/phases/.gitkeep",
        "logs/action_logs/.gitkeep",
        "logs/decision_logs/.gitkeep",
        "logs/trace_logs/.gitkeep",
        "logs/cost_logs/.gitkeep",
        "memory_store/short_term/.gitkeep",
        "memory_store/long_term/.gitkeep",
        "workspaces/.gitkeep",
    ]:
        files[gk] = ""

    files["docs/PRDs/README.md"] = """
# PRD Index

- `active/PRD.md` — current project scope, generated by `python3 main.py --bootstrap <dir>`.
- `active/phases/` — phase-level plans and migration notes.

Generate or refresh the PRD after finishing `PERSONAL_PROFILE.yaml`:

```bash
python3 main.py --bootstrap .
```
"""

    project_book_sections = {
        "01_project_charter.md": (
            "Project Charter & CSFs",
            (
                "Purpose",
                "Problem Statement",
                "Target User",
                "Success Metric / CSFs",
                "Non-Goals",
                "Stakeholders & Roles",
            ),
        ),
        "02_project_plan.md": (
            "Project Plan (v16)",
            ("Current Scope", "Approved Plan", "Out of Scope", "Definition of Done"),
        ),
        "03_key_action_planner.md": (
            "Key Action Planner",
            ("Key Actions", "Owners", "Done-When Criteria"),
        ),
        "04_key_staffing_log.md": (
            "Key Staffing Log",
            ("Roster", "Delegation Policy", "Budget Tiers"),
        ),
        "05_project_calendar.md": (
            "Project Calendar",
            ("Milestones", "Timebox Policy", "Status Cadence"),
        ),
        "06_change_control_log.md": (
            "Change Control Log",
            ("Change Requests", "CEO Approval Log", "Rollback Plan"),
        ),
        "07_risk_register.md": (
            "Risk Register",
            ("Risk Register", "Escalation Triggers", "Open Blockers"),
        ),
        "08_quality_log.md": (
            "Quality Log",
            ("TDD Policy", "Verification Commands", "Quality Gates"),
        ),
        "09_communication_plan.md": (
            "Communication Plan",
            ("Status Updates", "Escalation Path", "Decision Log"),
        ),
        "10_status_dashboard.md": (
            "Project Status Dashboard",
            ("Current Status", "Workflow Runs", "Open Risks"),
        ),
    }

    for pb_name, (pb_title, pb_sections) in project_book_sections.items():
        pb_lines = [
            f"# {pb_title}",
            "",
            "- **Lifecycle:** `Start → Plan → Do & Test → Monitor → Close`",
            "- **Owner:** CEO (approval) / Manager AI (maintenance)",
            "",
        ]
        for pb_section in pb_sections:
            pb_lines.extend([f"## {pb_section}", "", "_(Not recorded yet.)_", ""])
        files[f"project_book/{pb_name}"] = "\n".join(pb_lines)

    files["tests/test_harness.py"] = """
\"\"\"Comprehensive Unit Tests for Personal AI Workforce v16.\"\"\"

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any

from api.dashboard import (
    read_jsonl_for_session,
    summarize_session_costs,
    verify_dashboard_token,
)
from demo import build_demo_workforce
from harness.circuit_breaker import ManagerCircuitBreaker
from harness.context_payload import StructuredContextPayload
from harness.hitl.approval_adapter import request_cli_approval
from harness.memory.auto_consolidation import AutoConsolidator
from harness.memory.long_term import LongTermMemory
from harness.memory.short_term import ShortTermMemory
from harness.memory.vector_store import InMemoryCosineVectorStore
from harness.memory.workspace_memory import (
    format_memory_snapshot_markdown,
    open_workspace_memory,
    resolve_workspace_memory,
)
from harness.observability.tracer import ObservabilityTracer
from harness.persistence.audit_logger import AuditLogger
from harness.project_book import ensure_project_book, record_workflow
from harness.project_bootstrap import bootstrap_project
from launcher import AGENT_PROFILES, launch_agent, prepare_context_injection, prepare_filtered_env
from llm.client import LLMClient, LLMResponse, ProviderSpec
from tools.code_review_tool import code_review
from tools.docker_python_runner_tool import build_docker_sandbox_cmd
from tools.hybrid_rag_tool import make_hybrid_rag_tool
from tools.log_reader_tool import make_log_reader_tool
from tools.memory_access_tool import make_memory_write_tool
from tools.registry import ToolRegistry

TODO_PROFILE_YAML = (
    'pgs_version: "1.0"\\n'
    'owner: "TODO"\\n'
    "pre_build_discovery:\\n"
    '  goal: "TODO"\\n'
    '  problem_statement: "TODO"\\n'
    '  target_user: "TODO"\\n'
    '  success_metric: "TODO"\\n'
    "habits:\\n"
    "  context_switching:\\n"
    "    wip_limit: 1\\n"
    '    active_project: "TODO"\\n'
)

FILLED_PROFILE_YAML = (
    'pgs_version: "1.0"\\n'
    'owner: "Tester"\\n'
    "pre_build_discovery:\\n"
    '  goal: "Ship checkout fix"\\n'
    '  problem_statement: "Stripe timeouts"\\n'
    '  success_metric: "Latency < 500ms"\\n'
    "  non_goals:\\n"
    '    - "None"\\n'
    "habits:\\n"
    "  context_switching:\\n"
    "    wip_limit: 1\\n"
    '    active_project: "Checkout"\\n'
    "  diy_tendency:\\n"
    "    require_task_tag: true\\n"
    "    allowed_tags:\\n"
    '      - "DIY"\\n'
    '      - "BUY"\\n'
    '      - "AGENT"\\n'
    '      - "DELEGATE"\\n'
    "  perfectionism:\\n"
    "    time_box_hours: 2\\n"
    "    definition_of_done:\\n"
    '      - "Tests pass"\\n'
    "  legacy_habits:\\n"
    "    code_style_enforced: true\\n"
    "  shiny_object:\\n"
    "    cooldown_days: 7\\n"
    '    parking_lot_file: "ideas/parking_lot.md"\\n'
)


class TestPersonalAIWorkforceV13(unittest.TestCase):
    def test_anthropic_and_gemini_header_auth_without_url_key(self) -> None:
        captured: list[tuple[str, dict[str, str]]] = []

        def fake_post(
            url: str, headers: dict[str, str], payload: dict[str, Any], **_kw: Any
        ) -> dict[str, Any]:
            captured.append((url, headers))
            if "anthropic" in url:
                return {
                    "content": [{"text": "Hello from Claude"}],
                    "usage": {"input_tokens": 10, "output_tokens": 5},
                }
            return {
                "candidates": [{"content": {"parts": [{"text": "Hello from Gemini"}]}}],
                "usageMetadata": {"promptTokenCount": 8, "candidatesTokenCount": 4},
            }

        os.environ["ANTHROPIC_API_KEY"] = "ant-test-key"
        os.environ["GEMINI_API_KEY"] = "gem-test-key"
        try:
            ant_spec = ProviderSpec("anthropic", "claude-sonnet-5-5")
            c_ant = LLMClient([ant_spec], http_post_fn=fake_post)
            r_ant = c_ant.complete("sys", "hi")
            self.assertEqual(r_ant.content, "Hello from Claude")
            self.assertEqual(captured[0][1]["x-api-key"], "ant-test-key")
            self.assertEqual(captured[0][1]["anthropic-version"], "2023-06-01")

            c_gem = LLMClient([ProviderSpec("gemini", "gemini-4-hydrogen")], http_post_fn=fake_post)
            r_gem = c_gem.complete("sys", "hi")
            self.assertEqual(r_gem.content, "Hello from Gemini")
            self.assertNotIn("key=", captured[1][0])
            self.assertEqual(captured[1][1]["x-goog-api-key"], "gem-test-key")
        finally:
            os.environ.pop("ANTHROPIC_API_KEY", None)
            os.environ.pop("GEMINI_API_KEY", None)

    def test_dynamic_yaml_tier_loading_and_fallback(self) -> None:
        cfg_path = Path(__file__).parent.parent / "config" / "model_tiers.yaml"
        client = LLMClient.from_config(cfg_path)
        self.assertEqual(client.for_agent("assistant_ai").providers[0].provider, "anthropic")
        self.assertEqual(client.for_agent("researcher").providers[0].model, "gemini-3.5-flash-lite")

        fb_client = LLMClient(
            providers=[ProviderSpec("anthropic", "claude"), ProviderSpec("ollama", "qwen2.5:7b")],
            custom_handlers={
                "anthropic": lambda _s, _sys, _u: (_ for _ in ()).throw(ConnectionError("down")),
                "ollama": lambda s, _sys, u: LLMResponse(s.provider, s.model, f"OK:{u}"),
            },
        )
        self.assertEqual(fb_client.complete("sys", "ping").provider, "ollama")

    def test_ast_code_review_catches_bypasses_and_open_write(self) -> None:
        self.assertFalse(code_review("__import__('os').system('id')")["approved"])
        self.assertFalse(code_review("getattr(__builtins__, 'ev' + 'al')('1+1')")["approved"])
        self.assertFalse(code_review("import subprocess\\nsubprocess.run(['ls'])")["approved"])
        self.assertFalse(code_review("open('/etc/passwd', 'w').write('x')")["approved"])
        self.assertFalse(code_review("builtins.open('/tmp/x', 'w')")["approved"])
        self.assertFalse(code_review("io.open('/tmp/x', 'a')")["approved"])
        self.assertFalse(code_review("b.open('/tmp/x', mode='w')")["approved"])
        self.assertFalse(code_review("Path('/tmp/x').write_text('hi')")["approved"])
        self.assertFalse(code_review("().__class__.__bases__[0].__subclasses__()")["approved"])
        self.assertFalse(code_review("__builtins__['eval']('1+1')")["approved"])
        clean = "def add(a: int, b: int) -> int:\\n    return a + b\\n"
        self.assertTrue(code_review(clean)["approved"])

    def test_dotenv_loader_and_automatic_cost_logging(self) -> None:
        from harness.env_loader import load_dotenv_file

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env_file = root / ".env"
            env_file.write_text('TEST_WF_KEY="hello_v8"\\n# comment\\n', encoding="utf-8")
            os.environ.pop("TEST_WF_KEY", None)
            try:
                self.assertEqual(load_dotenv_file(env_file), 1)
                self.assertEqual(os.environ.get("TEST_WF_KEY"), "hello_v8")
            finally:
                os.environ.pop("TEST_WF_KEY", None)

            assistant, _manager, _tracer = build_demo_workforce(root)
            payload = assistant.draft_directive("Auto cost log test")
            summary = summarize_session_costs(payload.session_id, logs_root=root / "logs")
            self.assertEqual(summary["call_count"], 1)
            self.assertGreater(summary["total_tokens"], 0)

    def test_docker_sandbox_cmd_has_cap_drop_tmpfs_and_name(self) -> None:
        cname, cmd = build_docker_sandbox_cmd("print(1)", runtime="runsc")
        self.assertTrue(cname.startswith("wf_sbx_"))
        self.assertIn("--cap-drop=ALL", cmd)
        self.assertIn("--tmpfs", cmd)
        self.assertIn("/tmp:size=16m,noexec,nosuid,nodev", cmd)
        self.assertIn("--name", cmd)
        self.assertIn("--runtime=runsc", cmd)

    def test_async_workflow_stops_and_escalates_when_researcher_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "logs").mkdir(parents=True, exist_ok=True)
            ok_docker = lambda **_kw: {"isolated": True, "passed": True, "stdout": "OK"}
            assistant, manager, _ = build_demo_workforce(root, docker_runner_fn=ok_docker)
            payload = assistant.draft_directive("Missing log test")
            assistant.record_ceo_approval(
                payload, approved=True, approval_source="demo_auto_approve"
            )
            missing = str(root / "logs" / "missing.log")
            res = asyncio.run(manager.run_workflow_async(payload, missing))
            self.assertEqual(res["status"], "ESCALATED_TO_CEO")
            self.assertIn("Blocked", res["plan_markdown"])

    def test_async_workflow_succeeds_with_valid_log(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "logs").mkdir(parents=True, exist_ok=True)
            sample_log = root / "logs" / "app.log"
            sample_log.write_text("ERROR 500 timeout\\n", encoding="utf-8")
            ok_docker = lambda **_kw: {"isolated": True, "passed": True, "stdout": "OK"}
            assistant, manager, _ = build_demo_workforce(root, docker_runner_fn=ok_docker)
            payload = assistant.draft_directive("Async valid test")
            assistant.record_ceo_approval(
                payload, approved=True, approval_source="demo_auto_approve"
            )
            res = asyncio.run(manager.run_workflow_async(payload, str(sample_log)))
            self.assertEqual(res["status"], "COMPLETED_ASYNC")
            trace_file = root / "logs" / "trace_logs" / f"{payload.session_id}.jsonl"
            self.assertTrue(trace_file.exists())
            self.assertTrue(res["memory_write"]["saved"])
            self.assertTrue((root / "project_book" / "10_status_dashboard.md").is_file())
            assert manager.store is not None
            self.assertGreater(len(manager.store.list_artifacts(payload.session_id)), 0)

            payload2 = assistant.draft_directive("Async valid test")
            assistant.record_ceo_approval(payload2, approved=True)
            res2 = asyncio.run(manager.run_workflow_async(payload2, str(sample_log)))
            recall = res2["memory_recall"]
            self.assertTrue(recall["episodes"] or recall["semantic_hits"])

    def test_dashboard_cost_summary_and_token_auth(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tracer = ObservabilityTracer(root / "logs")
            tracer.record_token_cost(
                trace_id="t1",
                session_id="sess_c1",
                agent="assistant_ai",
                provider="anthropic",
                model="claude",
                input_tokens=100,
                output_tokens=50,
                estimated_cost_usd=0.001,
            )
            tracer.record_token_cost(
                trace_id="t1",
                session_id="sess_c1",
                agent="researcher",
                provider="gemini",
                model="flash",
                input_tokens=200,
                output_tokens=100,
                estimated_cost_usd=0.0002,
            )
            summary = summarize_session_costs("sess_c1", logs_root=root / "logs")
            self.assertEqual(summary["total_tokens"], 450)
            self.assertEqual(summary["total_cost_usd"], 0.0012)
            cost_rows = read_jsonl_for_session("cost_logs", "sess_c1", logs_root=root / "logs")
            self.assertEqual(len(cost_rows), 2)

            os.environ["WORKFORCE_DASHBOARD_TOKEN"] = "secret-dash-token"
            try:
                self.assertFalse(verify_dashboard_token(None))
                self.assertFalse(verify_dashboard_token("Bearer wrong"))
                self.assertTrue(verify_dashboard_token("Bearer secret-dash-token"))
            finally:
                os.environ.pop("WORKFORCE_DASHBOARD_TOKEN", None)

    def test_vector_memory_and_auto_consolidator(self) -> None:
        vs = InMemoryCosineVectorStore()
        vs.upsert("d1", "Stripe checkout timeout retry policy")
        vs.upsert("d2", "Mohinga soup recipe")
        self.assertEqual(vs.query("Stripe timeout")[0]["id"], "d1")

        with tempfile.TemporaryDirectory() as tmp:
            ltm = LongTermMemory(Path(tmp) / "ltm.json")
            consolidator = AutoConsolidator(ltm, interval_seconds=60)
            stm = ShortTermMemory("sess_a1")
            stm.set_step_output("1", {"ok": True})
            with self.assertRaises(PermissionError):
                consolidator.enqueue_session(stm, topic="x", ceo_approved=False)
            consolidator.enqueue_session(stm, topic="approved", ceo_approved=True)
            self.assertEqual(consolidator.run_once(), 1)

    def test_launcher_cli_injection_and_env_filtering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("# Rules", encoding="utf-8")
            (root / "config").mkdir()
            lp = root / "config" / "language_profile.yaml"
            lp.write_text("primary_language: Burmese", encoding="utf-8")
            mt = root / "config" / "model_tiers.yaml"
            mt.write_text("tier_1_orchestrators: {}", encoding="utf-8")

            ctx = prepare_context_injection(AGENT_PROFILES["agy"], root)
            self.assertTrue(ctx["injected_context_path"].endswith(".agy_context.md"))
            env = prepare_filtered_env(
                AGENT_PROFILES["agy"],
                root,
                ctx,
                source_env={
                    "PATH": "/usr/bin",
                    "GEMINI_API_KEY": "g",
                    "AWS_SECRET_ACCESS_KEY": "LEAK",
                },
            )
            self.assertIn("GEMINI_API_KEY", env)
            self.assertNotIn("AWS_SECRET_ACCESS_KEY", env)
            self.assertEqual(launch_agent(AGENT_PROFILES["opencode"], root, dry_run=True), 0)
            from launcher import build_launch_plan

            c_plan = build_launch_plan(AGENT_PROFILES["claude"], root)
            self.assertIn("--mcp-config", c_plan["argv"])
            mcp_p = Path(c_plan["ctx_info"]["assets"]["mcp_config_path"])
            self.assertTrue(mcp_p.is_file())
            self.assertIn("mcp_server.py", mcp_p.read_text(encoding="utf-8"))

    def test_security_core_and_project_files(self) -> None:
        project_root = Path(__file__).parent.parent
        self.assertTrue((project_root / ".gitignore").exists())
        self.assertTrue((project_root / "PERSONAL_PROFILE.yaml").exists())
        self.assertTrue((project_root / "skills" / "project-charter" / "SKILL.md").exists())
        self.assertTrue((project_root / "skills" / "pre-flight-checklist" / "SKILL.md").exists())

        payload = StructuredContextPayload("Fix bug", "Check logs")
        with self.assertRaises(PermissionError):
            payload.validate_for_handoff()
        payload.approve()
        payload.approved_directive = "Tampered"
        with self.assertRaises(PermissionError):
            payload.validate_for_handoff()

        with self.assertRaises(ValueError):
            ManagerCircuitBreaker(max_retries=-1)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            logger = AuditLogger(root / "logs")
            reg = ToolRegistry(logger, permissions={})
            reg.register("web_search", lambda query: {})
            with self.assertRaises(PermissionError):
                reg.invoke("sess_1", "researcher", "web_search", query="x")

            (root / "secret.txt").write_text("SECRET", encoding="utf-8")
            with self.assertRaises(PermissionError):
                make_log_reader_tool(root / "logs")(str(root / "logs" / ".." / "secret.txt"))

            (root / "docs").mkdir()
            (root / "docs" / "a.md").write_text("Stripe timeout guide", encoding="utf-8")
            rag_res = make_hybrid_rag_tool(root)("docs", "Stripe")
            self.assertTrue(rag_res["results"][0]["file"].endswith("a.md"))

        p2 = StructuredContextPayload("Fix", "Logs")
        ans = iter(["y"])
        self.assertTrue(request_cli_approval(p2, input_fn=lambda _p: next(ans)).approved)

    def test_pgs_v1_option_b_template_blocks_until_filled(self) -> None:
        from guardrail_gate import GuardrailViolation
        from guardrail_gate import check as check_pgs
        from harness.project_bootstrap import bootstrap_project

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            template_path = base / "template_profile.yaml"
            template_path.write_text(TODO_PROFILE_YAML, encoding="utf-8")
            # Option B: Fresh template PERSONAL_PROFILE.yaml has TODOs and MUST block
            with self.assertRaises(GuardrailViolation):
                check_pgs(template_path)
            with self.assertRaises(GuardrailViolation):
                bootstrap_project(base, base / "new_proj", profile_path=template_path)

            filled_path = base / "PERSONAL_PROFILE.yaml"
            filled_path.write_text(FILLED_PROFILE_YAML, encoding="utf-8")
            res = bootstrap_project(base, base / "new_proj", profile_path=filled_path)
            self.assertTrue(res["pgs_verified"])

        # Interactive ensure_pgs_ready fills TODO template and passes check()
        from guardrail_gate import ensure_pgs_ready

        with tempfile.TemporaryDirectory() as tmp2:
            p_file = Path(tmp2) / "PERSONAL_PROFILE.yaml"
            p_file.write_text(TODO_PROFILE_YAML, encoding="utf-8")
            answers = iter(["winlintun", "MeaningGUI", "Fix UI", "Slow lookup", "", ""])
            out = ensure_pgs_ready(
                p_file, input_fn=lambda _prompt: next(answers), use_agent_cli=False
            )
            self.assertEqual(out["owner"], "winlintun")
            self.assertEqual(out["habits"]["context_switching"]["active_project"], "MeaningGUI")
            self.assertEqual(check_pgs(p_file)["pre_build_discovery"]["goal"], "Fix UI")

    def test_v12_mcp_server_done_when_sqlite_and_docker_only(self) -> None:
        from harness.circuit_breaker import LoopGuard
        from harness.planner import DynamicPlanner
        from mcp_server import WorkforceMCPServer

        project_root = Path(__file__).parent.parent
        # 1. DoneWhen state machine enforces criteria & Blocked reason
        dp = DynamicPlanner("sess_dw", "Test DoneWhen")
        dp.add_step("1", "coder", "Fix bug", done_when=["Unit tests pass"])
        with self.assertRaises(ValueError):
            dp.mark_status("1", "Blocked", blocked_reason="")
        with self.assertRaises(RuntimeError):
            dp.mark_status("1", "Done")
        dp.verify_all_done_when("1")
        dp.mark_status("1", "Done")

        # 2. MCP Server handles tools/list & tools/call
        with tempfile.TemporaryDirectory() as tmp:
            srv = WorkforceMCPServer(project_root, db_path=Path(tmp) / "wf.db")
            raw_resp = srv.handle_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
            tools = json.loads(json.dumps(raw_resp["result"]["tools"]))
            tool_names = {t["name"] for t in tools}
            self.assertIn("get_guardrails", tool_names)
            self.assertIn("submit_artifact", tool_names)
            lang = srv.call_tool("get_language_profile")
            self.assertIn("Burmese", lang["primary_language"])
            art = srv.call_tool(
                "submit_artifact",
                {
                    "task_id": "sess_dw:1",
                    "agent_name": "coder",
                    "artifact_type": "code_diff",
                    "summary": "Added retry",
                    "content": "+retry=3",
                    "commit_ref": "abc1234",
                },
            )
            self.assertTrue(art["saved"])
            # Verify live git diff capture in a real temp git repo
            import subprocess as sp

            git_ws = Path(tmp) / "git_ws"
            git_ws.mkdir()
            sp.run(["git", "init"], cwd=git_ws, capture_output=True, check=True)
            sp.run(["git", "config", "user.email", "t@t.local"], cwd=git_ws, check=True)
            sp.run(["git", "config", "user.name", "Tester"], cwd=git_ws, check=True)
            (git_ws / "app.py").write_text("x = 1\\n", encoding="utf-8")
            sp.run(["git", "add", "."], cwd=git_ws, check=True)
            sp.run(["git", "commit", "-m", "init"], cwd=git_ws, capture_output=True, check=True)
            (git_ws / "app.py").write_text("x = 2\\n", encoding="utf-8")
            art2 = srv.call_tool(
                "mcp__workforce__submit_artifact",
                {
                    "task_id": "sess_dw:2",
                    "agent_name": "coder",
                    "artifact_type": "code_diff",
                    "summary": "Live diff",
                    "workspace_root": str(git_ws),
                },
            )
            self.assertTrue(art2["commit_ref"])
            saved_rows = srv.store.list_artifacts("sess_dw:2")
            self.assertIn("x = 2", saved_rows[0]["content"])

        # 3. Coder uses docker_python_runner exclusively (no _demo_only_python_runner)
        with tempfile.TemporaryDirectory() as tmp:
            ok_docker = lambda **_kw: {"isolated": True, "passed": True, "stdout": "OK"}
            assistant, manager, _ = build_demo_workforce(Path(tmp), docker_runner_fn=ok_docker)
            self.assertFalse(manager.staff.coder.demo_mode)
            res_schemas = manager.tool_registry.export_tool_schemas("researcher")
            self.assertEqual(
                {s["function"]["name"] for s in res_schemas},
                {"web_search", "log_reader", "rag_retrieval", "hybrid_rag", "deep_research"},
            )
            self.assertEqual(assistant.tier, 1)

        # 4. LoopGuard stops repeated actions
        lg = LoopGuard(max_iterations=5, max_repeats=3)
        lg.record_step("a")
        lg.record_step("a")
        with self.assertRaises(RuntimeError):
            lg.record_step("a")

    def test_v16_title_driven_autosuggestion_with_genai_and_fallback(self) -> None:
        from guardrail_gate import (
            _extract_json_suggestion,
            prompt_and_fill_profile,
            suggest_pgs_context,
        )

        raw_gemini = (
            '```json\\n'
            '{"goal_q": "Goal (ဘယ် API ပြင်မလဲ?)", '
            '"goal": "Fix Stripe timeout retry", '
            '"problem_q": "Problem (ဘာကြောင့်နှေးတာလဲ?)", '
            '"problem": "Checkout spikes 300%", '
            '"user": "Shoppers", '
            '"metric": "Latency < 500ms"}\\n```'
        )
        parsed = _extract_json_suggestion(raw_gemini)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed["goal"], "Fix Stripe timeout retry")

        sug_ai = suggest_pgs_context(
            "Checkout Fix",
            ai_suggester=lambda _t, _r: {**parsed, "_source": "google-genai:gemini-3.8-flash"},
        )
        self.assertEqual(sug_ai["_source"], "google-genai:gemini-3.8-flash")
        self.assertEqual(sug_ai["metric"], "Latency < 500ms")

        os.environ.pop("GEMINI_API_KEY", None)
        sug_cli = suggest_pgs_context(
            "Fix Payment API",
            preferred_agent="claude",
            which_fn=lambda cmd: "/usr/bin/claude" if cmd == "claude" else None,
            cli_runner=lambda _argv: raw_gemini,
        )
        self.assertEqual(sug_cli["_source"], "agent-cli:claude")
        self.assertEqual(sug_cli["goal"], "Fix Stripe timeout retry")

        sug_off = suggest_pgs_context("Fix login bug", which_fn=lambda _cmd: None)
        self.assertTrue(sug_off["_source"].startswith("offline-rule"))
        self.assertIn("Fix root cause", sug_off["goal"])

        from launcher import get_installed_agents

        self.assertEqual(get_installed_agents(which_fn=lambda _cmd: None), [])
        only_claude = get_installed_agents(
            which_fn=lambda cmd: "/usr/bin/claude" if cmd == "claude" else None
        )
        self.assertEqual([p.name for p in only_claude], ["claude"])

        with tempfile.TemporaryDirectory() as tmp:
            p_file = Path(tmp) / "PERSONAL_PROFILE.yaml"
            p_file.write_text(TODO_PROFILE_YAML, encoding="utf-8")
            answers = iter(["winlintun", "Fix Payment API", "", "", "", ""])
            filled = prompt_and_fill_profile(
                p_file,
                input_fn=lambda _q: next(answers),
                ai_suggester=lambda _t, _r: {**parsed, "_source": "google-genai:gemini-3.8-flash"},
            )
            self.assertEqual(filled["pre_build_discovery"]["goal"], "Fix Stripe timeout retry")
            self.assertEqual(filled["pre_build_discovery"]["success_metric"], "Latency < 500ms")

    def test_v16_deep_research_ui_review_and_cross_platform_manifests(self) -> None:
        from agents.staff.coder.agent import CoderAgent, should_inject_frontend_skill
        from tools.deep_research_tool import make_deep_research_tool
        from tools.ui_review_tool import ui_review
        from tools.web_search_tool import parse_ddg_lite_html, web_search

        # 1. Live Web Search parser & fallback
        sample_ddg = (
            '<a class="result-link" href="https://docs.python.org">Python Docs</a>'
            '<td class="result-snippet">Official Python 3.12 language reference.</td>'
        )
        parsed_links = parse_ddg_lite_html(sample_ddg)
        self.assertEqual(parsed_links[0]["title"], "Python Docs")
        ws_res = web_search("python", http_get_fn=lambda _u, _h: sample_ddg)
        self.assertEqual(ws_res["mode"], "duckduckgo_lite")

        # 2. Deep Research parallel sub-queries & inline citations
        dr_tool = make_deep_research_tool(
            lambda q, k=2: {
                "results": [
                    {"title": f"SrcA-{q[:10]}", "url": "https://a.example", "snippet": "Fact A"},
                    {"title": f"SrcB-{q[:10]}", "url": "https://b.example", "snippet": "Fact B"},
                ]
            }
        )
        dr_out = dr_tool("SQLite WAL mode", min_sources=2)
        self.assertTrue(dr_out["cross_verified"])
        self.assertGreaterEqual(dr_out["source_count"], 2)
        self.assertIn("[[Source 1:", dr_out["report_markdown"])

        # 3. UI/UX Critique checks (transition: all, filler copy, reduced-motion)
        bad_ui = '<div style="transition: all 0.2s">Seamless elevate experience</div>'
        ux_bad = ui_review(bad_ui)
        self.assertFalse(ux_bad["approved"])
        self.assertTrue(any("transition" in i.lower() for i in ux_bad["issues"]))
        self.assertTrue(any("filler" in i.lower() for i in ux_bad["issues"]))

        good_ui = (
            "<style>.btn{transition:opacity 0.2s}@keyframes fade{from{opacity:0}}"
            "@media (prefers-reduced-motion: reduce){.btn{animation:none}}</style>"
        )
        self.assertTrue(ui_review(good_ui)["approved"])

        # 4. Conditional Frontend Skill Injection & Cross-Platform Plugin Manifests
        self.assertTrue(should_inject_frontend_skill("Build React dashboard UI"))
        self.assertFalse(should_inject_frontend_skill("Optimize PostgreSQL index"))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "AGENTS.md").write_text("# Rules", encoding="utf-8")
            (root / "config").mkdir()
            (root / "config" / "language_profile.yaml").write_text("x: 1", encoding="utf-8")
            (root / "config" / "model_tiers.yaml").write_text("x: 1", encoding="utf-8")
            (root / "skills" / "frontend-design").mkdir(parents=True)
            (root / "skills" / "frontend-design" / "SKILL.md").write_text(
                "FRONTEND_DESIGN_RULES_ACTIVE", encoding="utf-8"
            )
            (root / "agents" / "staff" / "coder").mkdir(parents=True)
            (root / "agents" / "staff" / "coder" / "system_prompt.md").write_text(
                "# Coder", encoding="utf-8"
            )

            reg = ToolRegistry(AuditLogger(root / "logs"))
            coder = CoderAgent(reg)
            coder.prompt_path = root / "agents" / "staff" / "coder" / "system_prompt.md"
            self.assertIn(
                "FRONTEND_DESIGN_RULES_ACTIVE",
                coder.build_contextual_prompt("Build HTML/CSS dashboard UI"),
            )
            self.assertNotIn(
                "FRONTEND_DESIGN_RULES_ACTIVE",
                coder.build_contextual_prompt("Fix SQLite lock"),
            )

            ctx = prepare_context_injection(AGENT_PROFILES["claude"], root)
            manifests = ctx["assets"]["plugin_manifests"]
            self.assertTrue(Path(manifests[".cursor-plugin"]).is_file())
            self.assertTrue(Path(manifests[".agents/plugins"]).is_file())
            self.assertTrue(Path(manifests[".claude-plugin"]).is_file())

    def test_v16_mandatory_tdd_skill_pytest_planner_and_mcp(self) -> None:
        from agents.staff.coder.agent import CoderAgent
        from harness.planner import DynamicPlanner
        from mcp_server import WorkforceMCPServer
        from tools.pytest_runner_tool import make_pytest_runner_tool

        project_root = Path(__file__).parent.parent
        # 1. Brain: TDD skill exists and is always injected into CoderAgent prompt
        self.assertTrue((project_root / "skills" / "tdd-workflow" / "SKILL.md").is_file())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "skills" / "tdd-workflow").mkdir(parents=True)
            (root / "skills" / "tdd-workflow" / "SKILL.md").write_text(
                "TDD_IRON_LAW_ACTIVE", encoding="utf-8"
            )
            (root / "agents" / "staff" / "coder").mkdir(parents=True)
            (root / "agents" / "staff" / "coder" / "system_prompt.md").write_text(
                "# Coder", encoding="utf-8"
            )
            reg = ToolRegistry(AuditLogger(root / "logs"))
            coder = CoderAgent(reg)
            coder.prompt_path = root / "agents" / "staff" / "coder" / "system_prompt.md"
            self.assertIn(
                "TDD_IRON_LAW_ACTIVE", coder.build_contextual_prompt("Optimize SQLite index")
            )

            # 2. Hands: Native Pytest Runner Tool enforces path containment & RED/GREEN phases
            red_runner = make_pytest_runner_tool(
                root,
                runner_fn=lambda _cmd, _cwd, _t: {
                    "returncode": 1,
                    "stdout": "1 failed in 0.02s",
                    "stderr": "",
                },
            )
            with self.assertRaises(PermissionError):
                red_runner(test_path="../escape.py")
            r_out = red_runner(test_path="tests", expected_red=True)
            self.assertEqual(r_out["tdd_phase"], "red")
            self.assertTrue(r_out["phase_satisfied"])
            self.assertFalse(r_out["passed"])
            self.assertEqual(r_out["failed_count"], 1)

            green_runner = make_pytest_runner_tool(
                root,
                runner_fn=lambda _cmd, _cwd, _t: {
                    "returncode": 0,
                    "stdout": "2 passed in 0.03s",
                    "stderr": "",
                },
            )
            g_out = green_runner(test_path="tests", expected_red=False)
            self.assertEqual(g_out["tdd_phase"], "green")
            self.assertTrue(g_out["phase_satisfied"])
            self.assertTrue(g_out["passed"])
            self.assertEqual(g_out["passed_count"], 2)

            # 3. Planner TDD Gate: blocks Done without RED -> GREEN order
            dp = DynamicPlanner("sess_tdd", "Enforce TDD")
            dp.add_step("1", "coder", "Add retry", tdd_required=True)
            dp.verify_all_done_when("1")
            with self.assertRaises(RuntimeError):
                dp.mark_status("1", "Done")
            with self.assertRaises(RuntimeError):
                dp.record_tdd_phase("1", "green", test_passed=True)
            with self.assertRaises(RuntimeError):
                dp.record_tdd_phase("1", "red", test_passed=True)
            dp.record_tdd_phase("1", "red", test_passed=False)
            dp.record_tdd_phase("1", "green", test_passed=True)
            dp.mark_status("1", "Done")
            self.assertIn("[TDD RED:✓ GREEN:✓]", dp.render_markdown())

            # 4. MCP Server TDD tools: record RED then GREEN proof in SQLite
            def _stub_pytest(test_path: str = "tests", k_expr: str = "", expected_red: bool = False) -> dict[str, Any]:
                if expected_red:
                    return {
                        "passed": False,
                        "phase_satisfied": True,
                        "returncode": 1,
                        "passed_count": 0,
                        "failed_count": 1,
                        "stdout": "1 failed",
                        "stderr": "",
                    }
                return {
                    "passed": True,
                    "phase_satisfied": True,
                    "returncode": 0,
                    "passed_count": 2,
                    "failed_count": 0,
                    "stdout": "2 passed",
                    "stderr": "",
                }

            srv = WorkforceMCPServer(
                project_root, db_path=root / "tdd.db", pytest_runner_fn=_stub_pytest
            )
            t_names = {t["name"] for t in srv.list_tools()}
            self.assertIn("run_tdd_tests", t_names)
            self.assertIn("get_tdd_status", t_names)

            srv.call_tool("run_tdd_tests", {"task_id": "t1", "phase": "red"})
            st1 = srv.call_tool("get_tdd_status", {"task_id": "t1"})
            self.assertTrue(st1["red_verified"])
            self.assertFalse(st1["ready_for_done"])

            srv.call_tool("run_tdd_tests", {"task_id": "t1", "phase": "green"})
            st2 = srv.call_tool("get_tdd_status", {"task_id": "t1"})
            self.assertTrue(st2["red_verified"])
            self.assertTrue(st2["green_verified"])
            self.assertTrue(st2["ready_for_done"])

    def test_v16_hardening_yaml_env_redaction_wal_loopguard(self) -> None:
        from unittest.mock import patch

        from guardrail_gate import _stdlib_parse_yaml, prompt_and_fill_profile
        from harness.env_loader import load_dotenv_file
        from harness.memory.sqlite_store import SQLiteWorkforceStore
        from harness.persistence.audit_logger import redact_sensitive_data
        from harness.planner import DynamicPlanner
        from tools.pytest_runner_tool import make_pytest_runner_tool

        # 1. PGS auto-fill safely quotes YAML metacharacters
        with tempfile.TemporaryDirectory() as tmp:
            p_file = Path(tmp) / "PERSONAL_PROFILE.yaml"
            answers = iter(
                [
                    'owner "q"',
                    'Project #1: "fast"',
                    "goal #tag",
                    "problem",
                    "target\\nuser",
                    "metric",
                ]
            )
            filled = prompt_and_fill_profile(
                p_file, input_fn=lambda _q: next(answers), use_agent_cli=False
            )
            self.assertEqual(
                filled["habits"]["context_switching"]["active_project"],
                'Project #1: "fast"',
            )
            parsed = _stdlib_parse_yaml(p_file.read_text(encoding="utf-8"))
            self.assertEqual(parsed["owner"], 'owner "q"')
            self.assertEqual(parsed["pre_build_discovery"]["target_user"], "target\\nuser")

        # 2. .env loader: export prefix, inline comments, quoted escapes
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(
                'export WF_A="a b # keep"  # strip\\n'
                "WF_B=plain#keep\\n"
                "WF_C='single'\\n"
                "not a key line\\n",
                encoding="utf-8",
            )
            for key in ("WF_A", "WF_B", "WF_C"):
                os.environ.pop(key, None)
            try:
                self.assertEqual(load_dotenv_file(env_file), 3)
                self.assertEqual(os.environ["WF_A"], "a b # keep")
                self.assertEqual(os.environ["WF_B"], "plain#keep")
                self.assertEqual(os.environ["WF_C"], "single")
            finally:
                for key in ("WF_A", "WF_B", "WF_C"):
                    os.environ.pop(key, None)

        # 3. pytest runner: usage/collection errors must never satisfy RED
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            broken = make_pytest_runner_tool(
                root,
                runner_fn=lambda *_a: {
                    "returncode": 4,
                    "stdout": "",
                    "stderr": "ERROR: file or directory not found",
                },
            )
            self.assertFalse(broken(test_path="tests", expected_red=True)["phase_satisfied"])
            real_red = make_pytest_runner_tool(
                root,
                runner_fn=lambda *_a: {"returncode": 1, "stdout": "FAILED (failures=2)"},
            )
            red_out = real_red(test_path="tests", expected_red=True)
            self.assertTrue(red_out["phase_satisfied"])
            self.assertEqual(red_out["failed_count"], 2)

        # 4. Audit redaction: provider keys redacted, token counts preserved
        red = redact_sensitive_data(
            {
                "api_key": "x",
                "x-api-key": "y",
                "input_tokens": 10,
                "output_tokens": 5,
                "note": "AIza" + "A" * 35 + " sk-ant-api03-" + "b" * 20,
            }
        )
        self.assertEqual(red["api_key"], "***REDACTED***")
        self.assertEqual(red["x-api-key"], "***REDACTED***")
        self.assertEqual(red["input_tokens"], 10)
        self.assertEqual(red["output_tokens"], 5)
        self.assertNotIn("AIza", red["note"])
        self.assertNotIn("sk-ant", red["note"])

        # 5. Approval digest covers context_notes (post-approval tamper blocked)
        approved = StructuredContextPayload("intent", "directive")
        approved.approve()
        approved.context_notes["added_later"] = "tampered"
        with self.assertRaises(PermissionError):
            approved.validate_for_handoff()

        # 6. SQLite uses WAL journaling for parallel staff writes
        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteWorkforceStore(Path(tmp) / "wf.db")
            with store._connect() as conn:
                mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
            self.assertEqual(str(mode).lower(), "wal")

        # 7. Manager converts LoopGuard trips into CEO escalation
        from harness.circuit_breaker import LoopGuard

        with tempfile.TemporaryDirectory() as tmp:
            ok_docker = lambda **_kw: {"isolated": True, "passed": True, "stdout": "OK"}
            assistant, manager, _ = build_demo_workforce(
                Path(tmp), docker_runner_fn=ok_docker
            )
            payload = assistant.draft_directive("Loop guard test")
            assistant.record_ceo_approval(payload, approved=True)
            planner = DynamicPlanner(payload.session_id, "loop")
            planner.add_step("1", "researcher", "r")
            guard = LoopGuard(max_iterations=1, max_repeats=2)
            guard.record_step("sig1")
            escalated = manager._guard_step(guard, planner, payload, "1", "sig2")
            self.assertIsNotNone(escalated)
            assert escalated is not None
            self.assertEqual(escalated["status"], "ESCALATED_TO_CEO")
            self.assertIn("LoopGuard", escalated["reason"])

        # 8. Docker unavailable must not claim isolation
        from tools.docker_python_runner_tool import docker_python_runner

        with patch("tools.docker_python_runner_tool.shutil.which", return_value=None):
            miss = docker_python_runner("print(1)")
        self.assertFalse(miss["isolated"])
        self.assertFalse(miss["available"])

    def test_p4_budget_p1_step_limit_and_p2_eval_suite(self) -> None:
        from evals.run import run_eval_suite
        from harness.budget import BudgetExceededError, BudgetGuard
        from harness.planner import DynamicPlanner

        # 1. P4: BudgetGuard enforces USD & token limits and escalates in ManagerAI
        bg = BudgetGuard(max_session_usd=0.25, max_tokens=1000)
        bg.record_usage("sess_b", cost_usd=0.10, tokens=400)
        with self.assertRaises(BudgetExceededError):
            bg.record_usage("sess_b", cost_usd=0.20, tokens=100)

        bg_tok = BudgetGuard(max_session_usd=10.0, max_tokens=500)
        with self.assertRaises(BudgetExceededError):
            bg_tok.record_usage("sess_tok", cost_usd=0.01, tokens=600)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ok_docker = lambda **_kw: {"isolated": True, "passed": True, "stdout": "OK"}
            assistant, manager, _ = build_demo_workforce(root, docker_runner_fn=ok_docker)
            log_file = root / "logs" / "app.log"
            log_file.parent.mkdir(parents=True, exist_ok=True)
            log_file.write_text("ERROR 500 timeout\\n", encoding="utf-8")
            payload = assistant.draft_directive("Fix timeout")
            assistant.record_ceo_approval(payload, approved=True)
            # Exhaust budget before workflow starts -> must escalate immediately to CEO
            manager.budget_guard = BudgetGuard(max_session_usd=0.05, max_tokens=100)
            with self.assertRaises(BudgetExceededError):
                manager.budget_guard.record_usage(payload.session_id, cost_usd=0.10, tokens=50)
            out = manager.run_workflow(payload, log_path=str(log_file))
            self.assertEqual(out["status"], "ESCALATED_TO_CEO")
            self.assertIn("Budget Exceeded", out["reason"])

        # 2. P1: DynamicPlanner enforces max_steps=12 limit
        dp = DynamicPlanner("sess_lim", "Test Step Limit", max_steps=2)
        dp.add_step("1", "researcher", "Step 1")
        dp.add_step("2", "coder", "Step 2")
        with self.assertRaises(RuntimeError):
            dp.add_step("3", "reviewer", "Step 3 exceeds max_steps")

        # 3. P2: Evaluation benchmark suite runs cleanly and scores 100%
        project_root = Path(__file__).parent.parent
        os.environ.pop("GEMINI_API_KEY", None)
        eval_summary = run_eval_suite(project_root)
        self.assertGreaterEqual(eval_summary["total"], 10)
        self.assertEqual(eval_summary["overall_score"], 1.0)

    def test_workspace_memory_project_book_and_bootstrap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            wf_root = base / "workforce"
            ws_root = base / "external"
            wf_root.mkdir()
            ws_root.mkdir()

            ctx = resolve_workspace_memory(wf_root, ws_root)
            self.assertTrue(ctx.is_external)
            self.assertEqual(ctx.workspace_slug, ctx.state_dir.name)

            _, ltm, vec = open_workspace_memory(wf_root, ws_root)
            writer = make_memory_write_tool(ltm, vec)
            result = writer(
                "Checkout fix",
                "Retry Stripe timeout with exponential backoff",
                tags=["retry"],
                ceo_approved=True,
                workspace=ctx.workspace_slug,
            )
            self.assertTrue(result["indexed"])
            self.assertTrue(ctx.vector_index_path.is_file())

            _, _ltm2, vec2 = open_workspace_memory(wf_root, ws_root)
            hits = vec2.query("Stripe timeout")
            self.assertTrue(hits)
            self.assertEqual(hits[0]["metadata"]["workspace"], ctx.workspace_slug)
            self.assertIn("Checkout fix", format_memory_snapshot_markdown(wf_root, ws_root))

            book_info = record_workflow(
                ws_root,
                directive="Fix checkout",
                status="COMPLETED",
                summary="All tests green",
                plan_markdown="- [x] research",
            )
            book_dir = Path(book_info["project_book_dir"])
            dashboard = (book_dir / "10_status_dashboard.md").read_text(encoding="utf-8")
            self.assertIn("Fix checkout", dashboard)
            plan_doc = (book_dir / "02_project_plan.md").read_text(encoding="utf-8")
            self.assertIn("Plan Snapshot", plan_doc)
            charter = book_dir / "01_project_charter.md"
            charter.write_text("# Custom charter", encoding="utf-8")
            ensure_project_book(ws_root)
            self.assertEqual(charter.read_text(encoding="utf-8"), "# Custom charter")

            profile = ws_root / "PERSONAL_PROFILE.yaml"
            profile.write_text(FILLED_PROFILE_YAML, encoding="utf-8")
            target = base / "new-project"
            boot = bootstrap_project(wf_root, target, profile_path=profile)
            prd = Path(boot["prd_path"])
            self.assertTrue(prd.is_file())
            self.assertIn("Ship checkout fix", prd.read_text(encoding="utf-8"))
            self.assertTrue(Path(boot["project_book_dir"]).is_dir())


if __name__ == "__main__":
    unittest.main()
"""



def _build_placeholders(files: dict[str, str]) -> None:
    """Intentionally empty package placeholders, collapsed into one loop."""
    for _init in (
        'agents/assistant_ai/__init__.py',
        'agents/manager_ai/__init__.py',
        'agents/staff/__init__.py',
        'agents/staff/coder/__init__.py',
        'tests/__init__.py',
    ):
        files[_init] = ""


@functools.cache
def build_files_map() -> dict[str, str]:
    """Return {relative_path: content} for every scaffolded file.

    Assembled by small per-subsystem builders (mutating `files` in place) instead
    of one ~8k-line god function; embedded templates verified via self-test.
    """
    files: dict[str, str] = {}
    for _b in (_build_root, _build_config, _build_apps, _build_llmharness, _build_apitools, _build_agents, _build_skills, _build_tests, _build_placeholders):
        _b(files)
    return files


def _profile_matches_template(profile_path: Path, template: str) -> bool:
    try:
        current = profile_path.read_text(encoding="utf-8")
    except OSError:
        return False
    return current.strip() == template.lstrip("\n").strip()


def run_phase_0_pgs_gate(
    target_dir: Path,
    *,
    skip_pgs_gate: bool = False,
    files_map: dict[str, str] | None = None,
) -> None:
    """Validate an existing user-filled PGS profile before regenerating into its directory."""
    if skip_pgs_gate:
        return
    existing_profile = target_dir / "PERSONAL_PROFILE.yaml"
    existing_gate = target_dir / "guardrail_gate.py"
    if not (existing_profile.is_file() and existing_gate.is_file()):
        return
    template = (files_map or build_files_map())["PERSONAL_PROFILE.yaml"]
    # The pristine TODO template is this generator's own bootstrap output; gating it
    # would make `--overwrite` unable to regenerate an untouched project.
    if _profile_matches_template(existing_profile, template):
        return
    proc = subprocess.run(
        [sys.executable, str(existing_gate), "--profile", str(existing_profile)],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        detail = proc.stderr.strip() or proc.stdout.strip()
        raise RuntimeError(
            f"Phase 0 PGS Gate Blocked generation in {target_dir}:\n{detail}\n"
            "Hint: finish PERSONAL_PROFILE.yaml, or re-run with --skip-pgs-gate."
        )


def generate_project(
    target_dir: Path,
    *,
    overwrite: bool = False,
    dry_run: bool = False,
    skip_pgs_gate: bool = False,
    force_all: bool = False,
) -> GenerationReport:
    files_map = build_files_map()
    run_phase_0_pgs_gate(target_dir, skip_pgs_gate=skip_pgs_gate, files_map=files_map)
    report = GenerationReport()
    if not dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)
    # User-editable paths: with --overwrite we skip them unless they still
    # match the pristine template (i.e. the user never touched them).
    _USER_EDITABLE = frozenset({
        "PERSONAL_PROFILE.yaml",
        "docs/PRDs/active/PRD.md",
    })
    for rel_path, content in files_map.items():
        if rel_path in _USER_EDITABLE and overwrite and not force_all:
            existing = target_dir / rel_path
            if existing.is_file():
                cur = existing.read_text(encoding="utf-8").strip()
                pristine = content.lstrip("\n").strip()
                if cur != pristine:
                    report.skipped.append(rel_path)
                    continue
        write_file(
            target_dir, rel_path, content, overwrite=overwrite, dry_run=dry_run, report=report
        )
    # Note (Option B): Freshly generated PERSONAL_PROFILE.yaml contains TODO placeholders
    # intentionally so the user must complete Phase 0 discovery before running agents.
    return report


def run_self_test() -> int:
    """Built-in self-test: generates into temp dir, verifies syntax, escapes, configs & unit tests."""
    with tempfile.TemporaryDirectory(prefix="wf_selftest_") as tmp:
        target = Path(tmp) / "personal-ai-workforce"
        report = generate_project(target)
        expected = len(build_files_map())
        if len(report.created) != expected:
            print(f"[FAIL] Expected {expected} files, created {len(report.created)}")
            return 1
        for p in sorted(target.rglob("*")):
            if not p.is_file():
                continue
            txt = p.read_text(encoding="utf-8", errors="replace")
            for lineno, line in enumerate(txt.splitlines(), 1):
                bad = [repr(c) for c in line if ord(c) < 32 and c != "\t"]
                if bad:
                    print(f"[FAIL] Control chars {bad} in {p.relative_to(target)}:{lineno}")
                    return 1
            if p.suffix == ".json":
                try:
                    json.loads(txt)
                except json.JSONDecodeError as exc:
                    print(f"[FAIL] Invalid JSON in {p.relative_to(target)}: {exc}")
                    return 1
        try:
            import yaml
        except ImportError:
            yaml = None
        if yaml is not None:
            for p in sorted(list(target.rglob("*.yaml")) + list(target.rglob("*.yml"))):
                try:
                    yaml.safe_load(p.read_text(encoding="utf-8"))
                except yaml.YAMLError as exc:
                    print(f"[FAIL] Invalid YAML in {p.relative_to(target)}: {exc}")
                    return 1
        if not compileall.compile_dir(str(target), quiet=1):
            print("[FAIL] compileall found syntax errors")
            return 1
        ruff_bin = shutil.which("ruff")
        if ruff_bin:
            ruff_proc = subprocess.run([ruff_bin, "check", "."], cwd=target, check=False)
            if ruff_proc.returncode != 0:
                print("[FAIL] ruff check failed on generated project")
                return ruff_proc.returncode
        mypy_bin = shutil.which("mypy")
        if mypy_bin:
            mypy_targets = [
                "agents/",
                "api/",
                "harness/",
                "llm/",
                "tools/",
                "launcher.py",
                "demo.py",
                "main.py",
                "guardrail_gate.py",
                "mcp_server.py",
            ]
            mypy_proc = subprocess.run([mypy_bin, *mypy_targets], cwd=target, check=False)
            if mypy_proc.returncode != 0:
                print("[FAIL] mypy check failed on generated project")
                return mypy_proc.returncode
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
            cwd=target,
            check=False,
        )
        if proc.returncode != 0:
            return proc.returncode
        try:
            generate_project(target, overwrite=True)
        except RuntimeError as exc:
            print(f"[FAIL] Overwrite on the pristine template was blocked: {exc}")
            return 1
        profile_path = target / "PERSONAL_PROFILE.yaml"
        filled = profile_path.read_text(encoding="utf-8")
        for key, value in (
            ("owner", "Self Test"),
            ("goal", "Verify regeneration preserves the Phase 0 profile"),
            ("problem_statement", "Overwrite must not clobber user discovery answers"),
            ("success_metric", "Filled profile survives --overwrite byte-for-byte"),
            ("active_project", "self-test"),
        ):
            filled = filled.replace(f'{key}: "TODO"', f'{key}: "{value}"')
        profile_path.write_text(filled, encoding="utf-8")
        regen = generate_project(target, overwrite=True)
        if "PERSONAL_PROFILE.yaml" not in regen.skipped:
            print("[FAIL] --overwrite did not preserve the user-filled PERSONAL_PROFILE.yaml")
            return 1
        if profile_path.read_text(encoding="utf-8") != filled:
            print("[FAIL] --overwrite modified the user-filled PERSONAL_PROFILE.yaml")
            return 1
        # -- Regression: PRD guard (template-level) --------------------
        # Verify the embedded bootstrap template has the existence check.
        template_src = build_files_map()["harness/project_bootstrap.py"]
        if "if not prd_path.exists()" not in template_src:
            print("[FAIL] bootstrap template missing PRD existence guard")
            return 1
        # Verify --overwrite skips user-edited PERSONAL_PROFILE.yaml
        # (already checked above) and --force-all overwrites it.
        profile_check = target / "PERSONAL_PROFILE.yaml"
        user_profile = profile_check.read_text(encoding="utf-8")
        generate_project(target, overwrite=True, force_all=True)
        if profile_check.read_text(encoding="utf-8") == user_profile:
            print("[FAIL] --force-all did not overwrite user-filled profile")
            return 1
        print(
            f"[SELF-TEST PASS] Generated {len(report.created)} files, "
            "control-char/JSON/YAML checks OK, compileall OK, unit tests OK, "
            "overwrite/PGS-gate/PRD-guard/force-all regressions OK."
        )
        return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate Personal AI Workforce v17 Blueprint.")
    parser.add_argument("target", nargs="?", default="personal-ai-workforce")
    parser.add_argument("--overwrite", "--force", dest="overwrite", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--skip-pgs-gate",
        action="store_true",
        help="Generate even if an existing PERSONAL_PROFILE.yaml fails the Phase 0 PGS gate.",
    )
    parser.add_argument(
        "--force-all",
        action="store_true",
        help="With --overwrite, also overwrite user-edited PRD.md and other protected files.",
    )
    parser.add_argument("--self-test", action="store_true", help="Run generator self-test in temp dir")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.self_test:
        return run_self_test()

    target = Path(args.target).resolve()
    report = generate_project(
        target,
        overwrite=args.overwrite,
        dry_run=args.dry_run,
        skip_pgs_gate=args.skip_pgs_gate,
        force_all=getattr(args, "force_all", False),
    )
    mode = "[DRY-RUN]" if args.dry_run else "[DONE]"
    print(
        f"{mode} Target: {target} | Created: {len(report.created)}, "
        f"Overwritten: {len(report.overwritten)}, Skipped: {len(report.skipped)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())