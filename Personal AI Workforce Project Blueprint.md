# Personal AI Workforce — Master Project Blueprint & Standard Template

> **Purpose:** A repeatable, production-hardened 4-tier AI Workforce architecture (`CEO → Assistant AI → Manager AI → Staff AI`) designed to take any software, research, or automation project from initial discovery to verified completion with zero data pollution.

---

## 1. Core Vision & Design Philosophy
* **Single-Source-of-Truth Rule:**
  * `PERSONAL_PROFILE.yaml` is invariant (stores your personal working style, guardrails, and habit limits once).
  * `projects/<slug>/project.yaml` is the **only** writable project intent file per project.
  * Derived documents (`charter.md`, `PRD.md`, `project_book/`) are auto-rendered and never hand-edited or overwritten without `--force-all`.
* **No Code Before Guardrail (PGS v1):** No project bootstrap, code generation, or CLI agent launch is permitted until `guardrail_gate.py` verifies `PERSONAL_PROFILE.yaml`.
* **Zero Data Pollution (Pattern B+):** External workspaces (`--workspace /path/to/repo`) are never polluted with agent config files; all runtime contexts, skills, subagent definitions, and deny rules are isolated under `workspaces/<slug>/`.
* **Communication Profile:**
  * **Primary Language:** Burmese (`မြန်မာစာ`) — clear, practical explanations.
  * **Academic / CS Terms:** Paired with Traditional Chinese (`繁體中文`, TOCFL B1).
  * **English Level:** Basic, concise technical terminology.

---

## 2. 4-Tier Hierarchical Workforce Architecture

```text
┌─────────────────────────────────────────────────────────────────┐
│ TIER 1: CEO (Human-in-the-Loop)                                 │
│ • Approves Project Charter & Directives (SHA-256 Tamper Digest) │
│ • Resolves async HITL Inbox & reviews final PR / Status Report  │
└───────────────────────────────┬─────────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────────┐
│ TIER 2: Assistant AI (Gatekeeper / Chief of Staff — Tier 1 LLM) │
│ • Runs Phase 0 Discovery Q&A & drafts StructuredContextPayload  │
│ • Enforces UI/UX vs. Data Workspace clarification before coding │
└───────────────────────────────┬─────────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────────┐
│ TIER 3: Manager AI (Orchestrator — Tier 1 LLM)                  │
│ • DynamicPlanner State Machine (max_steps=12, DoneWhen gates)   │
│ • Circuit Breaker (max 2 retries), LoopGuard & BudgetGuard      │
└───────────────────────────────┬─────────────────────────────────┘
                                │
┌───────────────────────────────▼─────────────────────────────────┐
│ TIER 4: Specialized Staff Agents (Tier 2 Budget LLMs)           │
│ • Researcher  : Multi-source Deep Research + Hybrid RAG + Logs  │
│ • Coder       : Mandatory TDD (Red→Green→Refactor) + Docker     │
│ • Reviewer    : Python AST Security Audit + Visual/UX Critique  │
│ • Writer/Tutor: Bilingual Docs, Project Book & Memory Recall    │
│ • DevOps      : Service logs & sandboxed runtime verification   │
│ • Sec Auditor : Static analysis, path containment & redaction   │
└─────────────────────────────────────────────────────────────────┘
```

---

## 3. Personal Guardrail Standard (PGS v1)
To prevent unfinished repositories and scope creep, five habit guardrails are enforced mechanically:
1. **Context Switching (`wip_limit: 1`):** Only one active project is allowed at a time.
2. **Task Classification:** Every task must be tagged `DIY`, `BUY`, `AGENT`, or `DELEGATE` before execution.
3. **Perfectionism Control (`time_box_hours: 2`):** Work is scoped into 2-hour milestones governed by explicit `definition_of_done` criteria.
4. **Code Style & Safety Enforcement:** Mandatory `ruff`, `mypy`, `bandit`, and `pytest` checks.
5. **Shiny Object Cooldown (`cooldown_days: 7`):** New distracting ideas are logged in `ideas/parking_lot.md` for a 7-day cooldown before evaluation.

---

## 4. Standard 6-Phase Completion Loop

Every project progresses through six gated phases until a binary verdict (`COMPLETED` or `FAILED`) is logged:

| Phase | Owner | Core Action | Entry Gate | Exit Gate & Output |
| :--- | :--- | :--- | :--- | :--- |
| **0. Discovery** | Assistant AI + CEO | Fill `PERSONAL_PROFILE.yaml` & `project.yaml` via 4-layer autosuggestion (`Agent CLI → Gemini → Ollama → Offline Rules`) | Profile template exists | All 5 required project fields non-empty (`goal`, `problem`, `user`, `success_metric`, `scope_in/out`) |
| **1. Charter** | Assistant AI + CEO | Render `charter.md` and lock intent with SHA-256 digest | Validated `project.yaml` | Explicit CEO approval (`charter.md`) |
| **2. Plan / PRD** | Manager AI | Generate `PRD.md` and break work into `DynamicPlanner` steps (`Triage → Aligning → Ready → In Progress → Blocked → In Review → Done`) | Approved Charter digest | Binary `DoneWhen` criteria defined (`PRD.md`, SQLite `tasks`) |
| **3. Scaffold** | Generator / CLI | Initialize directory layout, skills (`15`), and cross-platform manifests (`.claude-plugin`, `.cursor-plugin`, `.agents/plugins`) | Approved PRD | `compileall` and static checks pass |
| **4. Execute** | Staff Agents | Run mandatory TDD (`RED` failing test → `GREEN` minimal fix → `REFACTOR`) inside hardened Docker sandbox | Clean scaffold & active `BudgetGuard` | `pytest_runner` GREEN, AST & UI reviews approved (`src/`, `tests/`) |
| **5. Verify & Handoff** | Manager AI + CEO | Verify `success_metric`, capture live `git diff`, write long-term memory episode, and update `project_book/` | All tests & reviews GREEN | Verdict recorded in `project_book/10_status_dashboard.md` & `logs/` |

---

## 5. Production Security, Observability & Tooling

* **Hardened Execution Sandbox (`tools/docker_python_runner_tool.py`):**
  * Runs untrusted code with `--network=none`, `--read-only`, `--cap-drop=ALL`, `--tmpfs /tmp:size=16m,noexec,nosuid,nodev`, `--pids-limit=64`, `--user 65534:65534`, and active `docker kill` on timeout.
* **AST Security & Visual/UX Critique (`tools/code_review_tool.py`, `tools/ui_review_tool.py`):**
  * Blocks `eval`, `exec`, `compile`, `__import__`, `getattr`, `open(..., 'w')`, and dangerous imports (`os`, `subprocess`, `socket`, `pickle`).
  * Enforces UI discipline (`<= 2` fonts, `tabular-nums`, `prefers-reduced-motion`, no `transition: all`, no generic AI filler copy).
* **Multi-CLI & MCP Integration (`launcher.py`, `mcp_server.py`):**
  * Supports `opencode`, `claude`, `qwen`, and `agy` via filtered environment variables and native Stdio JSON-RPC 2.0 MCP tools (`get_guardrails`, `get_tasks`, `submit_artifact`, `resolve_hitl`, `run_tdd_tests`).
* **Observability & Cost Control (`harness/budget.py`, `api/dashboard.py`):**
  * Hard per-session USD (`WORKFORCE_MAX_SESSION_USD`) and token caps (`WORKFORCE_MAX_SESSION_TOKENS`).
  * Localhost-bound (`127.0.0.1:8080`) Kanban & HITL Inbox dashboard protected by `WORKFORCE_DASHBOARD_TOKEN` and secret-redacted JSONL audit logs (`0600`).

---

## 6. Standard Project Directory Skeleton

```text
personal-ai-workforce/
├── PERSONAL_PROFILE.yaml          # Invariant PGS v1 profile & habit guardrails
├── guardrail_gate.py              # Phase 0 validation & 4-layer autosuggestion gate
├── main.py                        # Multi-agent CLI launcher & bootstrap entrypoint
├── launcher.py                    # Pattern B+ zero-pollution asset & env wirer
├── mcp_server.py                  # Stdio MCP server for external AI CLIs
├── demo.py                        # End-to-end 4-tier workflow runner
├── config/
│   ├── hierarchy_config.yaml      # 4-tier roles, concurrency & retry limits
│   ├── language_profile.yaml      # Burmese + Traditional Chinese + Basic English rules
│   ├── model_tiers.yaml           # Tier 1 (Orchestrator) & Tier 2 (Staff) routing
│   ├── safety_policy.yaml         # Protected data path globs & git branch guards
│   └── tool_permissions.yaml      # Per-agent least-privilege toolbelt allowlist
├── agents/                        # Assistant AI, Manager AI & 6 Staff Agents
├── harness/                       # Planner, BudgetGuard, CircuitBreaker, Memory, Tracer
├── tools/                         # Docker sandbox, Pytest TDD, DeepResearch, AST/UI Review
├── skills/                        # 15 modular SKILL.md playbooks (TDD, PRD, Design, etc.)
├── project_book/                  # 10 living PM documents + 00_index.md
├── evals/                         # Benchmark evaluation cases & CI quality gate runner
├── api/dashboard.py               # FastAPI Kanban, HITL Inbox & Cost Summary UI
└── tests/                         # Comprehensive unit & sandbox integration tests
```

---

## 7. Quick Start Commands

```bash
# 1. Generate the workspace skeleton
python3 create_personal_agent_blueprint-v18.py ./personal-ai-workforce

# 2. Configure API keys and run diagnostics
cd personal-ai-workforce
cp .env.example .env
python3 main.py --doctor

# 3. Complete Phase 0 Guardrail Discovery & Launch your AI Agent CLI
python3 main.py --agent opencode
```