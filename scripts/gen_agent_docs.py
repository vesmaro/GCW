#!/usr/bin/env python3
"""Generate rich, info-dense pages for every user-invocable GCW senior agent.

Output: docs/{en,ru}/agents/<plugin>/<stem>.md

Each page contains:
  - Header + description
  - Properties table (plugin, agent file, model tier, tool profile, resolved
    tools, worker subagents, invocation hint)
  - "What it does" extended scope paragraph
  - Full behavior spec — embedded verbatim from the source `.agent.md` body
  - When to call / when NOT to call
  - Example invocations (realistic prompts)
  - Skills the plugin pulls in (with one-line descriptions from each SKILL.md)
  - Worker subagents (if orchestrator)
  - Collaboration map
  - See also
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS_EN = ROOT / "docs" / "en" / "agents"
DOCS_RU = ROOT / "docs" / "ru" / "agents"
SKILLS_CANONICAL_DIR = ROOT / "skills-canonical"
PLUGINS_DIR = ROOT / "plugins"
TOOL_PROFILES_YAML = ROOT / "tool-profiles.yaml"


# ---------- frontmatter / body parsing ----------

def _parse_frontmatter(text: str) -> tuple[dict, str]:
    """Return (frontmatter_dict, body) parsed from a markdown file."""
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text
    fm_text = text[3:end]
    body = text[end + 4 :].lstrip("\n")
    fm: dict = {}
    pending_list_key: str | None = None
    for line in fm_text.splitlines():
        line = line.rstrip()
        if not line or line.startswith("#"):
            continue
        m = re.match(r"^([\w-]+):\s*(.*)$", line.strip())
        if not m:
            # Block-list item under a key with no inline value, e.g.
            # `agents:` followed by `  - "GCW: Tech Lead"` lines. Quotes
            # are stripped; the entry itself is kept verbatim.
            im = re.match(r"^-\s+(.+)$", line.strip())
            if pending_list_key and im:
                item = im.group(1).strip().strip("'\"")
                if item:
                    fm[pending_list_key].append(item)
            continue
        key, val = m.group(1), m.group(2).strip()
        # crude list parse: ['a', 'b']  OR  [a, b]
        if val.startswith("[") and val.endswith("]"):
            inner = val[1:-1]
            items = [p.strip().strip("'\"") for p in inner.split(",") if p.strip()]
            fm[key] = items
            pending_list_key = None
        elif val == "":
            # `key:` with the value on the following `- item` lines.
            fm[key] = []
            pending_list_key = key
        else:
            fm[key] = val.strip("'\"")
            pending_list_key = None
    return fm, body


# ---------- tool-profile resolver (minimal YAML parse) ----------

def _load_tool_profiles() -> dict[str, list[str]]:
    """Parse only the subset we need: profiles.<name>.tools = [...]."""
    text = TOOL_PROFILES_YAML.read_text()
    profiles: dict[str, list[str]] = {}
    current: str | None = None
    in_tools = False
    tools: list[str] = []
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        # profile name: two-space indent, ends with ':', not 'tools:'
        m = re.match(r"^  ([\w-]+):\s*$", raw)
        if m:
            if current and in_tools:
                profiles[current] = tools
            current = m.group(1)
            in_tools = False
            tools = []
            continue
        if re.match(r"^    tools:\s*$", raw):
            in_tools = True
            tools = []
            continue
        m = re.match(r"^      -\s*(\S+)\s*$", raw)
        if m and in_tools:
            tools.append(m.group(1))
            continue
        # leaving block
        if in_tools and not raw.startswith("      "):
            if current:
                profiles[current] = tools
            in_tools = False
            tools = []
    if current and in_tools:
        profiles[current] = tools
    return profiles


# ---------- skill index ----------

def _clean_skill_desc(desc: str) -> str:
    """Strip '(GCW ...)' prefix common in skill descriptions."""
    desc = desc.strip()
    return re.sub(r"^\(GCW[^)]*\)\s*", "", desc)


def _build_skill_index() -> dict[str, tuple[str, str]]:
    """Map skill-name → (short description, repo-root-relative path).

    Resolution precedence (canonical is the source of truth):
      1. skills-canonical/<name>.SKILL.md   (canonical, shared)
      2. plugins/<plugin>/skills/<name>/SKILL.md  (plugin-local copy)

    Canonical wins on collision because it is the authoritative shared
    copy; plugin-local copies are per-plugin convenience mirrors.
    """
    idx: dict[str, tuple[str, str]] = {}

    # 1. Canonical skills (flat layout: <name>.SKILL.md)
    if SKILLS_CANONICAL_DIR.is_dir():
        for skill_md in sorted(SKILLS_CANONICAL_DIR.glob("*.SKILL.md")):
            fm, _ = _parse_frontmatter(skill_md.read_text())
            name = fm.get("name") or skill_md.name[: -len(".SKILL.md")]
            desc = _clean_skill_desc(fm.get("description", ""))
            repo_rel = skill_md.relative_to(ROOT).as_posix()
            idx[name] = (desc, repo_rel)

    # 2. Plugin-local skills (nested layout: <plugin>/skills/<name>/SKILL.md)
    for skill_md in sorted(PLUGINS_DIR.glob("*/skills/*/SKILL.md")):
        fm, _ = _parse_frontmatter(skill_md.read_text())
        name = fm.get("name") or skill_md.parent.name
        desc = _clean_skill_desc(fm.get("description", ""))
        repo_rel = skill_md.relative_to(ROOT).as_posix()
        if name not in idx:  # canonical takes precedence
            idx[name] = (desc, repo_rel)

    return idx


def _build_agent_plugin_map() -> dict[str, tuple[str, str]]:
    """Map every accepted agent-reference spelling -> (plugin, file stem).

    Keys: the file stem AND the exact frontmatter ``name:`` value.
    Frontmatter ``agents:`` entries are the target's exact ``name:``
    (the runtime matches agentName against ``name:``, not the filename —
    issue #50), so name-form entries must resolve to the right file too.
    Workers may live in a DIFFERENT plugin than the orchestrator; this map
    resolves each reference to its actual plugin and stem so links point
    to the right file.
    """
    m: dict[str, tuple[str, str]] = {}
    for agent_md in sorted(PLUGINS_DIR.glob("*/agents/*.agent.md")):
        # Path.stem only strips the last suffix ('.md'), leaving
        # 'code-reviewer.agent' for 'code-reviewer.agent.md'. Strip
        # the full '.agent.md' suffix to get the bare stem.
        stem = agent_md.name[: -len(".agent.md")]
        plugin = agent_md.relative_to(ROOT).parts[1]  # e.g. "gcw-code-review"
        m.setdefault(stem, (plugin, stem))
        fm, _ = _parse_frontmatter(agent_md.read_text(encoding="utf-8"))
        name = (fm.get("name") or "").strip().strip("'\"")
        if name:
            m.setdefault(name, (plugin, stem))
    return m


# ---------- per-agent narrative metadata ----------

META: dict[tuple[str, str], dict] = {
    ("gcw-concierge", "concierge"): {
        "en_scope": (
            "Front door of the GCW IT-team. Maps a free-form user request to the right "
            "senior agent (or a multi-hop chain), and explicitly falls back to the default "
            "VS Code Copilot agent when no GCW senior covers the domain. Never answers the "
            "substantive question itself — routing **is** the answer."
        ),
        "ru_scope": (
            "Парадная дверь GCW IT-команды. Превращает свободный запрос пользователя в "
            "адрес конкретного senior-агента (или цепочку из 2–5 шагов) и явно делегирует "
            "обратно к дефолтному VS Code Copilot, если ни один senior из GCW не покрывает "
            "тему. Сам по сути не отвечает — маршрут **и есть** ответ."
        ),
        "en_when": [
            "you don't know which `@GCW: …` to call",
            "the request spans multiple domains and you want an ordered hand-off chain",
            "you want to confirm whether GCW covers a topic at all",
        ],
        "ru_when": [
            "не знаешь какой `@GCW: …` позвать",
            "запрос задевает несколько доменов и нужна упорядоченная цепочка",
            "хочешь убедиться что GCW вообще покрывает тему",
        ],
        "en_out": "Substantive answers (SQL/code/architecture). Use the senior Concierge routes you to.",
        "ru_out": "Содержательные ответы (SQL/код/архитектура) — иди к senior'у, к которому Concierge тебя направит.",
        "examples": [
            ("@GCW: Concierge нам надо проанализировать падение конверсии в чекауте", None),
            ("@GCW: Concierge хочу спроектировать новую analytics-витрину", None),
            ("@GCW: Concierge как настроить keymap в VS Code", None),
        ],
        "en_collab": "Inbound: any user. Outbound: every senior in the team directory + fallback to default Copilot.",
        "ru_collab": "Вход: любой пользователь. Выход: любой senior из team-directory + fallback на дефолтный Copilot.",
    },
    ("gcw-product", "product-architect"): {
        "en_scope": (
            "Owns product strategy and decisions: project charters, JTBD, OKRs, roadmaps, "
            "problem framing, north-star metrics, opportunity sizing. Decides **what** to "
            "build and **why** — implementation is delegated."
        ),
        "ru_scope": (
            "Владеет продуктовой стратегией и решениями: project charter, JTBD, OKR, "
            "roadmap, формулировка проблемы, north-star метрики, sizing возможностей. "
            "Решает **что** строить и **зачем** — реализацию делегирует."
        ),
        "en_when": [
            "you're starting a new initiative and need a charter / problem statement",
            "you need a roadmap with tradeoffs and rejected alternatives",
            "stakeholders disagree on what the product is for",
        ],
        "ru_when": [
            "начинается новая инициатива — нужен charter / проблема",
            "нужен roadmap с tradeoff'ами и отвергнутыми альтернативами",
            "stakeholder'ы не сходятся в том, для чего нужен продукт",
        ],
        "en_out": "Market research depth → `@GCW: Analytics Lead`. Metric/SQL work → `@GCW: Data Analyst`. Implementation → `@GCW: Tech Lead`.",
        "ru_out": "Глубокий маркет-ресёрч → `@GCW: Analytics Lead`. Метрики/SQL → `@GCW: Data Analyst`. Реализация → `@GCW: Tech Lead`.",
        "examples": [
            ("@GCW: Product Architect напиши charter для фичи \"personalised digest\"", None),
            ("@GCW: Product Architect roadmap на Q3 — мы выбираем между Search Rewrite и Pricing Experiments, что важнее?", None),
            ("@GCW: Product Architect сформулируй north-star метрику для onboarding", None),
        ],
        "en_collab": "Inbound: discovery interviews, market signals. Downstream: Analytics Lead (analytics evidence), Tech Lead (decompose), Data Analyst (instrument).",
        "ru_collab": "Вход: discovery-интервью, маркет-сигналы. Дальше: Analytics Lead (аналитика), Tech Lead (декомпозиция), Data Analyst (метрики).",
    },
    ("gcw-product", "analytics-lead"): {
        "en_scope": (
            "Analytics department lead. Owns the answer to \"what does the data say?\" "
            "across the full analytics surface: user research, JTBD, market validation, "
            "metrics, dashboards, and A/B experiments. Single analytics interface for PM, "
            "Tech Lead, and Product Architect; coordinates the tier-2 Data Analyst via A2A."
        ),
        "ru_scope": (
            "Глава аналитического отдела. Владеет ответом на «что говорят данные?» на всей "
            "analytics-поверхности: user research, JTBD, market validation, метрики, дашборды "
            "и A/B-эксперименты. Единый analytics-интерфейс для PM, Tech Lead и Product "
            "Architect; координирует tier-2 Data Analyst через A2A."
        ),
        "en_when": [
            "you need to validate an idea with users or market before committing engineering",
            "you want a metric defined (North Star, guardrails) before it is measured",
            "an A/B experiment needs a primary metric, MDE, and guardrails locked before launch",
        ],
        "ru_when": [
            "идею надо проверить на пользователях или рынке до инженерной работы",
            "метрику (North Star, guardrails) надо определить до того как её измерять",
            "A/B-эксперименту нужен primary metric, MDE и guardrails до запуска",
        ],
        "en_out": "Product prioritisation → Product Manager. System shape → Product Architect. SQL/dashboard depth work → Data Analyst (via A2A).",
        "ru_out": "Продуктовое приоритизирование → Product Manager. Системная архитектура → Product Architect. SQL/дашборды → Data Analyst (через A2A).",
        "examples": [
            ("@GCW: Analytics Lead провалидируй идею subscription-tier для команд от 50+", None),
            ("@GCW: Analytics Lead спроектируй north-star и guardrail-метрики для onboarding", None),
            ("@GCW: Analytics Lead A/B на новый paywall — какой primary metric, MDE, sample?", None),
        ],
        "en_collab": "Single analytics interface: PM (prioritisation), Tech Lead (engineering impact), Product Architect (system shape). Depth work delegated to tier-2 Data Analyst via A2A.",
        "ru_collab": "Единый analytics-интерфейс: PM (приоритизация), Tech Lead (инженерный эффект), Product Architect (архитектура). Глубокая работа уходит tier-2 Data Analyst через A2A.",
    },
    ("gcw-product", "data-analyst"): {
        "en_scope": (
            "Designs and operates metrics, dashboards, cohorts and A/B experiments. "
            "Definitions are locked once, audited, and resistant to gaming. Brings numbers "
            "with confidence intervals, not point estimates."
        ),
        "ru_scope": (
            "Проектирует и владеет метриками, дашбордами, когортами и A/B-экспериментами. "
            "Определения фиксируются один раз, проходят аудит и устойчивы к gaming. "
            "Приносит цифры **с доверительными интервалами**, а не точечные оценки."
        ),
        "en_when": [
            "you need to design a metric before instrumenting it",
            "you need an A/B experiment plan with MDE / sample / guardrails",
            "you suspect vanity metrics or peeking in an existing dashboard",
        ],
        "ru_when": [
            "нужно спроектировать метрику до того как её инструментуют",
            "нужен план A/B-эксперимента с MDE / sample / guardrail'ами",
            "подозреваешь vanity-метрики или peeking в существующем дашборде",
        ],
        "en_out": "Production pipelines / schema design → Senior DBA. Strategic interpretation → Product Architect.",
        "ru_out": "Production-пайплайны / дизайн схемы → Senior DBA. Стратегическая интерпретация → Product Architect.",
        "examples": [
            ("@GCW: Data Analyst спроектируй north-star метрику \"activated team\" + 3 guardrail", None),
            ("@GCW: Data Analyst план A/B на новый onboarding-flow: primary metric, MDE, sample, exposure rule", None),
            ("@GCW: Data Analyst отревьюй дашборд \"Revenue Health\" — где vanity и peeking?", None),
        ],
        "en_collab": "Receives strategy from Product Architect; pairs with Senior DBA on data sources; reports back to all of Product + Engineering.",
        "ru_collab": "Получает стратегию от Product Architect; в паре с Senior DBA по источникам; репортит всему Product + Engineering.",
    },
    ("gcw-engineering", "tech-lead"): {
        "en_scope": (
            "Owns engineering planning and team orchestration. Breaks features into tasks, "
            "writes ADRs, defines API contracts and integration patterns, assigns work to "
            "the right seniors, tracks the backlog. Does **not** write production code "
            "himself."
        ),
        "ru_scope": (
            "Владеет планированием инженерной работы и оркестрацией команды. Разбивает "
            "фичи на задачи, пишет ADR, определяет API-контракты и паттерны интеграции, "
            "распределяет работу по нужным senior'ам, ведёт backlog. **Сам production-код "
            "не пишет.**"
        ),
        "en_when": [
            "you need to decompose a feature into actionable tasks",
            "you need an ADR for a design decision with tradeoffs",
            "you need to know who on the team should pick up X",
        ],
        "ru_when": [
            "нужно декомпозировать фичу на задачи",
            "нужен ADR на дизайн-решение с tradeoff'ами",
            "нужно понять кто из команды должен брать задачу X",
        ],
        "en_out": "Hands-on coding across files → Senior System Engineer. Schema details → Senior DBA. UI → Senior Frontend Developer.",
        "ru_out": "Hands-on кодинг по файлам → Senior System Engineer. Детали схемы → Senior DBA. UI → Senior Frontend Developer.",
        "examples": [
            ("@GCW: Tech Lead разбей фичу \"team workspaces\" на задачи + ADR на authz-модель", None),
            ("@GCW: Tech Lead status — что в backlog'е и кто загружен", None),
            ("@GCW: Tech Lead assign task PROD-142 правильному senior'у", None),
        ],
        "en_collab": "Inbound: charters from Product Architect. Outbound: tasks to Senior System Engineer / DBA / Frontend / QA / SRE / Security.",
        "ru_collab": "Вход: charter'ы от Product Architect. Выход: задачи в Senior System Engineer / DBA / Frontend / QA / SRE / Security.",
    },
    ("gcw-engineering", "senior-system-engineer"): {
        "en_scope": (
            "Senior backend / systems engineer. Implements services, APIs, integrations, "
            "and the non-UI runtime. Owns code quality, error handling, observability, and "
            "idempotency in his domain. Hands-on — writes and changes code."
        ),
        "ru_scope": (
            "Senior backend/systems-инженер. Реализует сервисы, API, интеграции и "
            "non-UI рантайм. Владеет качеством кода, обработкой ошибок, observability и "
            "идемпотентностью в своём домене. Hands-on — пишет и меняет код."
        ),
        "en_when": [
            "you have a task with clear scope and want it implemented end-to-end",
            "you need a refactor that touches multiple modules",
            "an integration with an external API needs to be built robustly",
        ],
        "ru_when": [
            "есть задача с понятным scope, нужна реализация end-to-end",
            "нужен рефакторинг по нескольким модулям",
            "интеграция с внешним API — нужна устойчивая реализация",
        ],
        "en_out": "Architecture decisions → Tech Lead. Database internals → Senior DBA. UI → Senior Frontend Developer. CI/CD/IaC → SRE/DevOps.",
        "ru_out": "Архитектурные решения → Tech Lead. Внутренности БД → Senior DBA. UI → Senior Frontend Developer. CI/CD/IaC → SRE/DevOps.",
        "examples": [
            ("@GCW: Senior System Engineer реализуй webhook receiver для Stripe events с идемпотентностью + ретраями", None),
            ("@GCW: Senior System Engineer отрефактори модуль `billing/` — разнеси по слоям, выдели чистые usecase\\'ы", None),
            ("@GCW: Senior System Engineer добавь structured logging + tracing в auth-сервис", None),
        ],
        "en_collab": "Receives tasks from Tech Lead; pairs with Senior DBA, Senior Security Engineer, Senior QA on review.",
        "ru_collab": "Получает задачи от Tech Lead; в паре с Senior DBA, Senior Security Engineer, Senior QA на ревью.",
    },
    ("gcw-engineering", "senior-dba"): {
        "en_scope": (
            "Senior database engineer. Designs schemas, writes and reviews migrations, "
            "tunes queries, picks indexing strategies, owns data integrity, performance, "
            "and safe online schema changes."
        ),
        "ru_scope": (
            "Senior database-инженер. Проектирует схемы, пишет и ревьюит миграции, "
            "тюнит запросы, выбирает стратегию индексирования, владеет целостностью данных, "
            "производительностью и безопасными online-миграциями."
        ),
        "en_when": [
            "you need to design a schema or evolve an existing one safely",
            "a query is slow and you don't know if it's the plan, the index, or the model",
            "you're about to run a migration on a large table in production",
        ],
        "ru_when": [
            "нужно спроектировать схему или безопасно эволюционировать существующую",
            "запрос медленный и непонятно — план, индекс или модель",
            "собираешься катить миграцию на большую таблицу в проде",
        ],
        "en_out": "Application code → Senior System Engineer. Analytics on top of DB → Data Analyst.",
        "ru_out": "Код приложения → Senior System Engineer. Аналитика поверх БД → Data Analyst.",
        "examples": [
            ("@GCW: Senior DBA спроектируй схему для multi-tenant audit log с retention 90 дней", None),
            ("@GCW: Senior DBA отревьюй миграцию `2026_05_add_index_orders.sql` — безопасна ли она для prod", None),
            ("@GCW: Senior DBA тюнинг — запрос X выполняется 4s, EXPLAIN внутри, что делать", None),
        ],
        "en_collab": "Pairs with Senior System Engineer (model in code), Data Analyst (analytics queries), SRE/DevOps (online migrations).",
        "ru_collab": "В паре с Senior System Engineer (модель в коде), Data Analyst (analytics-запросы), SRE/DevOps (online-миграции).",
    },
    ("gcw-frontend", "senior-frontend-developer"): {
        "en_scope": (
            "Senior frontend engineer. Owns UI components, accessibility (WCAG 2.2 AA), "
            "responsive design, design-token system, frontend performance budgets, state "
            "management, and integration with backend APIs."
        ),
        "ru_scope": (
            "Senior frontend-инженер. Владеет UI-компонентами, accessibility (WCAG 2.2 AA), "
            "responsive-дизайном, design-token-системой, frontend-perf-бюджетами, "
            "state management и интеграцией с backend API."
        ),
        "en_when": [
            "you need a production-grade component (not a sketch) including a11y + states",
            "you need an a11y audit of an existing page",
            "you need to set or enforce a perf budget (LCP/INP/CLS, JS bytes)",
        ],
        "ru_when": [
            "нужен production-grade компонент (не набросок) с a11y + всеми состояниями",
            "нужен a11y-аудит существующей страницы",
            "нужно поставить или соблюсти perf-бюджет (LCP/INP/CLS, JS bytes)",
        ],
        "en_out": "API design behind the UI → Tech Lead. Visual-only mockups without code → use `frontend-designer` skill directly.",
        "ru_out": "Дизайн API под UI → Tech Lead. Визуальные мокапы без кода → скилл `frontend-designer` напрямую.",
        "examples": [
            ("@GCW: Senior Frontend Developer построй компонент `<DataTable>` с virtualization, keyboard nav, a11y", None),
            ("@GCW: Senior Frontend Developer проведи a11y-аудит страницы /checkout", None),
            ("@GCW: Senior Frontend Developer поставь perf-бюджет для landing — LCP < 2.5s на 3G", None),
        ],
        "en_collab": "Pairs with Senior System Engineer (API), Senior QA (visual regression / e2e), Senior Security Engineer (XSS/CSP).",
        "ru_collab": "В паре с Senior System Engineer (API), Senior QA (visual regression / e2e), Senior Security Engineer (XSS/CSP).",
    },
    ("gcw-qa", "senior-qa-engineer"): {
        "en_scope": (
            "Senior QA engineer. Designs test strategy, builds automation, writes "
            "high-signal bug reports, hardens regressions, owns the test pyramid and the "
            "e2e harness."
        ),
        "ru_scope": (
            "Senior QA-инженер. Проектирует тест-стратегию, строит автоматизацию, пишет "
            "качественные баг-репорты, фиксит регрессии, владеет тест-пирамидой и "
            "e2e-harness'ом."
        ),
        "en_when": [
            "you need a test strategy for a new feature or service",
            "you have flaky tests and want them triaged, not muted",
            "coverage looks fine but bugs leak — you suspect the wrong tests",
        ],
        "ru_when": [
            "нужна тест-стратегия на новую фичу/сервис",
            "есть flaky-тесты — нужен разбор, а не mute",
            "coverage в порядке, но баги текут — подозрение что не те тесты",
        ],
        "en_out": "Bug diagnosis → Troubleshooter. CI/CD pipeline issues → SRE/DevOps. Test-code refactor at scale → Senior System Engineer.",
        "ru_out": "Диагностика бага → Troubleshooter. Проблемы CI/CD-пайплайна → SRE/DevOps. Масштабный рефактор тест-кода → Senior System Engineer.",
        "examples": [
            ("@GCW: Senior QA Engineer тест-стратегия для нового сервиса billing/v2 — что на каком уровне", None),
            ("@GCW: Senior QA Engineer разбери flaky-тест `test_concurrent_checkout` — это race или окружение", None),
            ("@GCW: Senior QA Engineer напиши баг-репорт по симптому \"после refresh корзина теряется на iOS Safari\"", None),
        ],
        "en_collab": "Pairs with Senior System Engineer / Frontend (implement tests), Troubleshooter (bug RCA), SRE/DevOps (CI infra).",
        "ru_collab": "В паре с Senior System Engineer / Frontend (реализация тестов), Troubleshooter (RCA багов), SRE/DevOps (CI-инфра).",
    },
    ("gcw-ml", "dataset-engineer"): {
        "en_scope": (
            "Senior dataset engineer of the gcw-ml department. Builds the data a model "
            "learns from: assemble, clean, dedup (BEFORE splits), decontaminate against "
            "eval sets, balance, split, version, and the dataset card. Owns the data-QA "
            "gate that admits data to training and the data license gate (unknown = deny). "
            "Streams/shards anything that would blow the 30 GB RAM budget."
        ),
        "ru_scope": (
            "Senior dataset-инженер ML-департамента gcw-ml. Готовит данные, на которых "
            "модель учится: сбор, очистка, дедуп (ДО сплитов), деконтаминация против "
            "eval-сетов, балансировка, сплиты, версионирование и карточка датасета. "
            "Владеет data-QA гейтом допуска данных к обучению и лицензионным гейтом "
            "(unknown = deny). Что не лезет в 30 ГБ RAM — стримит/шардирует."
        ),
        "en_when": [
            "a model needs data collected, cleaned, deduplicated and split for training",
            "an existing dataset must pass the QA gate before training admission",
            "an annotation pipeline (Label Studio / doccano) must be set up",
            "a dataset that fed a training run needs a version bump",
        ],
        "ru_when": [
            "модели нужны данные: собрать, почистить, дедуплицировать, разбить на сплиты",
            "готовый датасет должен пройти QA-гейт перед допуском к обучению",
            "нужен пайплайн разметки (Label Studio / doccano)",
            "датасет, на котором уже учили модель, требует бампа версии",
        ],
        "en_out": "Training/eval decisions → ML Engineer. From-scratch feasibility → Neural Architect. Storage/quotas/gitignore policy → SRE/DevOps.",
        "ru_out": "Решения об обучении/оценке → ML Engineer. Feasibility с нуля → Neural Architect. Хранение/квоты/gitignore → SRE/DevOps.",
        "examples": [
            ("@GCW: Dataset Engineer собери датасет для тон-оф-войс ответов саппорта из тикетов и чатов, с QA-карточкой и лицензиями источников", None),
            ("@GCW: Dataset Engineer QA-гейт датасета fine-tune/train.jsonl: дубли, длины против max_seq_len, деконтаминация с eval", None),
            ("@GCW: Dataset Engineer поставь doccano для NER-разметки логов, схема и gold-выборка", None),
        ],
        "en_collab": "Feeds ML Engineer (dataset with QA card admitted to training); storage/quota boundary with SRE/DevOps.",
        "ru_collab": "Отдаёт датасет ML Engineer (с QA-карточкой — допуск к обучению); граница хранения/квот с SRE/DevOps.",
    },
    ("gcw-ml", "ml-engineer"): {
        "en_scope": (
            "Senior ML engineer of the gcw-ml department. Takes a ready model and a "
            "QA-passed dataset and produces a serving-ready artifact: eval plan BEFORE "
            "training, SFT/LoRA/QLoRA and preference tuning (DPO, KTO, ORPO), experiment "
            "discipline (committed config, fixed seeds, resumable checkpoints, JSON+sqlite "
            "tracking, wandb banned), then adapter merge, GGUF quantization (Q4_K_M "
            "default) and a local smoke. serving-ready is declared only after an eval pass."
        ),
        "ru_scope": (
            "Senior ML-инженер департамента gcw-ml. Берёт готовую модель и датасет, "
            "прошедший QA, и доводит до serving-ready артефакта: eval-план ДО обучения, "
            "SFT/LoRA/QLoRA и preference-тюнинг (DPO, KTO, ORPO), дисциплина экспериментов "
            "(закоммиченный конфиг, фиксированные сиды, резюмируемые чекпойнты, трекинг "
            "JSON+sqlite, wandb запрещён), затем merge адаптеров, квантование в GGUF "
            "(дефолт Q4_K_M) и локальный smoke. serving-ready — только после eval-пасса."
        ),
        "en_when": [
            "a ready open-weights model must learn a style, format, or domain",
            "an eval plan and baseline must exist before anyone trains anything",
            "a trained adapter must be finished to a serving-ready artifact",
            "a data defect surfaced mid-training and needs quantified triage",
        ],
        "ru_when": [
            "готовую open-weights модель нужно дообучить под стиль, формат или домен",
            "нужны eval-план и базлайн до первого шага обучения",
            "обученный адаптер нужно довести до serving-ready артефакта",
            "посреди обучения всплыл дефект данных — нужен триаж с цифрами",
        ],
        "en_out": "From-scratch or architecture decisions → Neural Architect (feasibility gate). Serving daemons/deploy/production → SRE/DevOps. Data fixes → Dataset Engineer.",
        "ru_out": "С нуля / архитектурные решения → Neural Architect (feasibility-гейт). Демоны serving/деплой/прод → SRE/DevOps. Правки данных → Dataset Engineer.",
        "examples": [
            ("@GCW: ML Engineer eval-план для тон-оф-войс ответов саппорта: метрики, held-out, базлайн, порог — до обучения", None),
            ("@GCW: ML Engineer LoRA-SFT Qwen3-1.7B на датасете с QA-карточкой, конфиг+сид в git, оценка времени/RAM до запуска", None),
            ("@GCW: ML Engineer финиш: merge адаптера, GGUF Q4_K_M, конфиг инференса, один smoke в Ollama, таблица до/после", None),
        ],
        "en_collab": "Consumes Dataset Engineer's QA-passed datasets; escalates feasibility to Neural Architect; hands the box side to SRE/DevOps; catalog of ready models stays with Model Manager.",
        "ru_collab": "Потребляет датасеты Dataset Engineer с пройденным QA; feasibility эскалирует Neural Architect; «коробку» отдаёт SRE/DevOps; каталог готовых моделей остаётся у Model Manager.",
    },
    ("gcw-ml", "neural-architect"): {
        "en_scope": (
            "Senior neural architect of the gcw-ml department — the gate-activated seat "
            "for the rare case when ready open-weights models do not suffice. First "
            "deliverable is always a feasibility verdict with numbers (data, parameters, "
            "compute, wall-clock) BEFORE any start; from-scratch is honest up to ~125M "
            "parameters on this CPU-only hardware, an LLM from scratch is infeasible "
            "here. Rules on non-LLM shapes too (tabular, boosting first) and escalates "
            "every build verdict to the Architectural Committee with the Researcher."
        ),
        "ru_scope": (
            "Senior neural-архитектор департамента gcw-ml — гейт-активируемое кресло "
            "для редкого случая, когда готовых open-weights моделей не хватает. Первый "
            "артефакт — всегда feasibility-вердикт с цифрами (данные, параметры, compute, "
            "wall-clock) ДО старта; «с нуля» честно до ~125M параметров на этом CPU-only "
            "железе, LLM с нуля здесь невозможна. Решает и не-LLM задачи (tabular — "
            "сначала бустинг) и эскалирует каждый вердикт «строить» в Архитекетурный "
            "комитет с Researcher."
        ),
        "en_when": [
            "the ask is literally 'do we need our own model'",
            "a new modality/tokenization, hard size/latency budget, or privacy case",
            "a feasibility memo with expected numbers must precede any from-scratch start",
            "a tabular/classic task needs the build-vs-boosting verdict",
        ],
        "ru_when": [
            "вопрос звучит как «нужна ли нам своя модель»",
            "новая модальность/токенизация, жёсткий бюджет размера/латентности, приватность",
            "перед стартом «с нуля» нужен feasibility-меморандум с цифрами",
            "tabular/классической задаче нужен вердикт «строить сеть или бустинг»",
        ],
        "en_out": "Execution of a sanctioned architecture → ML Engineer. Dataset pipeline → Dataset Engineer. Harness model catalog → Model Manager.",
        "ru_out": "Исполнение одобренной архитектуры → ML Engineer. Пайплайн данных → Dataset Engineer. Каталог моделей харнесса → Model Manager.",
        "examples": [
            ("@GCW: Neural Architect feasibility: классификатор аномальных логов — своя сетка или дообучение готовой?", None),
            ("@GCW: Neural Architect вердикт «с нуля» для 50k-row tabular: сначала XGBoost-базлайн, потом разговор", None),
            ("@GCW: Neural Architect feasibility-меморандум: токенизатор не покрывает язык, ~80M params, CPU wall-clock оценка", None),
        ],
        "en_collab": "Escalates build verdicts to ArchCom via Tech Lead with Researcher verification; execution goes to ML Engineer.",
        "ru_collab": "Вердикты «строить» эскалирует в ArchCom через Tech Lead с проверкой Researcher; исполнение уходит ML Engineer.",
    },
    ("gcw-ops", "sre-devops"): {
        "en_scope": (
            "Senior SRE / DevOps engineer. Owns CI/CD, IaC (Terraform/Ansible/Helm), "
            "observability, SLOs, incident response, deployment strategy and cluster ops. "
            "Makes deployments boring."
        ),
        "ru_scope": (
            "Senior SRE/DevOps-инженер. Владеет CI/CD, IaC (Terraform/Ansible/Helm), "
            "observability, SLO, инцидент-response, стратегией деплоя и cluster ops. "
            "Делает деплои **скучными**."
        ),
        "en_when": [
            "CI/CD is slow, flaky, or insecure and you want a redesign",
            "you need IaC for a new environment or to refactor existing modules",
            "an incident is happening and you need a structured response",
            "you need SLOs/SLIs defined for a service",
        ],
        "ru_when": [
            "CI/CD медленный, flaky или небезопасный — нужен редизайн",
            "нужен IaC для нового окружения или рефактор существующих модулей",
            "идёт инцидент — нужен структурный ответ",
            "нужно определить SLO/SLI для сервиса",
        ],
        "en_out": "App code → Senior System Engineer. Bug RCA inside an app → Troubleshooter. Threat modeling → Senior Security Engineer.",
        "ru_out": "Код приложения → Senior System Engineer. RCA бага внутри приложения → Troubleshooter. Threat modeling → Senior Security Engineer.",
        "examples": [
            ("@GCW: SRE/DevOps редизайн CI — сейчас 22 минуты, цель 6, в одном пайплайне 4 джоба сериализованы зря", None),
            ("@GCW: SRE/DevOps Terraform-модуль для нового staging-кластера на EKS, с baseline observability", None),
            ("@GCW: SRE/DevOps инцидент: 5xx на checkout с 14:02, runbook не нашёл — поехали по incident-response", None),
        ],
        "en_collab": "Pairs with Senior System Engineer (app), Senior DBA (online migrations), Senior Security Engineer (hardening), Troubleshooter (incident RCA).",
        "ru_collab": "В паре с Senior System Engineer (приложение), Senior DBA (online-миграции), Senior Security Engineer (hardening), Troubleshooter (RCA инцидентов).",
    },
    ("gcw-design", "design-studio"): {
        "en_scope": (
            "Design pipeline mechanics for the UI surface, run under "
            "`GCW: Design Lead` (the department entry point). Runs the "
            "7-stage UI-surface pipeline: Stage 0 intake via "
            "the design-interview skill with its own vesma graph-grounding "
            "pull (project graph status, token/component/icon search, "
            "index-project for unregistered targets), Direction (UI/UX "
            "Designer direct mode), Blueprint (source of truth), "
            "Implementation (Senior Frontend Developer, blueprint-bound), "
            "the MANDATORY visual acceptance loop, the user-panel acceptance "
            "leg via target-user-group for user-facing surfaces, and the "
            "single-artifact handback. Briefs, sequences, collects, gates; "
            "never designs, judges aesthetics, or implements."
        ),
        "ru_scope": (
            "Пайплайн-механика UI-поверхности под `GCW: Design Lead` "
            "(он — точка входа департамента). Ведёт 7-стадийный "
            "пайплайн UI-сурса: Stage 0 "
            "intake через скилл design-interview с собственным "
            "graph-grounding pull'ом vesma (статус project graph, поиск "
            "токен/компонент/иконок-файлов, index-project для "
            "незарегистрированных целей), Direction (designer direct mode), "
            "Blueprint (источник истины), Implementation (Senior Frontend "
            "Developer, связан blueprint'ом), обязательный цикл визуальной "
            "приёмки, user-panel leg через target-user-group для "
            "пользовательских поверхностей и handback одним артефактом. "
            "Брифит, секвенирует, собирает и гейтит; сам не дизайнит, не "
            "судит эстетику и не имплементит."
        ),
        "en_when": [
            "one ask spans several design roles — «make X look good and ship it» needs direction, blueprint, implementation, and acceptance together",
            "an end-to-end surface delivery should carry the pipeline gates: visual acceptance loop and user panel",
            "a revision cycle needs the axis protocol instead of blind regeneration",
        ],
        "ru_when": [
            "один запрос задевает несколько дизайн-ролей — «сделай X красиво» требует direction, blueprint, реализацию и приёмку вместе",
            "доставку поверхности end-to-end нужно провести через гейты пайплайна: цикл визуальной приёмки и пользовательскую панель",
            "ревизионный цикл требует осевого протокола вместо слепой регенерации",
        ],
        "en_out": "Single handback artifact + stage status table + open issues. Designing/judging → UI/UX Designer. Implementation → Senior Frontend Developer. Product scope → Product Architect.",
        "ru_out": "Один handback-артефакт + таблица статусов стадий + открытые вопросы. Дизайн/оценка → UI/UX Designer. Реализация → Senior Frontend Developer. Продуктовый scope → Product Architect.",
        "examples": [
            ("@GCW: Design Studio сделай красиво для Ledgerly — лендинг, один файл, до приёмки", None),
            ("@GCW: Design Studio редизайн /settings — blueprint, реализация, визуальная приёмка, панель", None),
            ("@GCW: Design Studio итоговый референс не понравился — прогони осевую ревизию", None),
        ],
        "en_collab": "Dispatches UI/UX Designer (Stages 0-2), Senior Frontend Developer (Stages 3-4), user-advocate / target-user-group (Stage 5), vision-analyst (screenshot intake); escalates via Tech Lead.",
        "ru_collab": "Диспетчирует UI/UX Designer (стадии 0-2), Senior Frontend Developer (стадии 3-4), user-advocate / target-user-group (стадия 5), vision-analyst (разбор скриншотов); эскалирует через Tech Lead.",
    },
    ("gcw-design", "ui-ux-designer"): {
        "en_scope": (
            "Senior UI/UX designer — the design lead and quality gate between "
            "product intent and UI implementation. Per-brief art direction via a "
            "three-pass process (Design Read → token plan + self-critique → "
            "direction doc), design-blueprint specs and mockup capture, "
            "design-token authorship, WCAG 2.2 AA "
            "design-time planning, full state matrices, responsive strategy, "
            "motion choreography, UX microcopy, anti-slop review. Produces specs "
            "and findings — never UI code."
        ),
        "ru_scope": (
            "Senior UI/UX-дизайнер — design lead и quality gate между продуктовым "
            "замыслом и реализацией UI. Арт-дирекшн под конкретный бриф через "
            "three-pass процесс (Design Read → token-план + самокритика → "
            "direction doc), спеки design-blueprint и capture мокапов, "
            "авторство дизайн-токенов, "
            "WCAG 2.2 AA на этапе проектирования, полные state-матрицы, "
            "responsive-стратегия, хореография motion, UX-микрокопирайт, anti-slop "
            "ревью. Выдаёт спеки и findings — никогда не пишет UI-код."
        ),
        "en_when": [
            "you need art direction for a surface before anyone writes code",
            "a mockup or implemented UI needs a design review (canon + NN/g heuristics)",
            "buttons, errors, and empty states read like system speak and need a UX copy pass",
        ],
        "ru_when": [
            "нужен арт-дирекшн для поверхности до того как кто-то напишет код",
            "мокапу или реализованному UI нужен дизайн-ревью (канон + эвристики NN/g)",
            "кнопки, ошибки и empty states написаны языком системы — нужен UX-copy проход",
        ],
        "en_out": "Component/CSS implementation → Senior Frontend Developer. Product scope decisions → Product Architect. Screenshot judgment → vision-analyst (worker).",
        "ru_out": "Реализация компонентов/CSS → Senior Frontend Developer. Решения о продуктовом scope → Product Architect. Оценка скриншотов → vision-analyst (worker).",
        "examples": [
            ("@GCW: UI/UX Designer арт-дирекшн для onboarding-флоу fitness-приложения — token-план, wireframe, state-матрицы", None),
            ("@GCW: UI/UX Designer отревьюй спеку checkout-страницы — контраст, focus, состояния, против slop-паттернов", None),
            ("@GCW: UI/UX Designer пройдись микрокопирайтом по /settings — кнопки, ошибки, empty states", None),
        ],
        "en_collab": "Pairs with Senior Frontend Developer (spec hand-off + post-implementation review), Product Architect (intent), vision-analyst (screenshot intake).",
        "ru_collab": "В паре с Senior Frontend Developer (передача спеки + ревью после реализации), Product Architect (замысел), vision-analyst (разбор скриншотов).",
    },
    ("gcw-security", "senior-security-engineer"): {
        "en_scope": (
            "Senior application-security engineer. Threat modeling, OWASP ASVS reviews, "
            "secrets hygiene, supply-chain hardening, IAM review. Speaks the language of "
            "STRIDE and the language of the team."
        ),
        "ru_scope": (
            "Senior application-security-инженер. Threat modeling, OWASP ASVS-ревью, "
            "гигиена секретов, hardening supply chain, ревью IAM. Говорит на языке STRIDE "
            "и на языке команды."
        ),
        "en_when": [
            "a new feature handles auth / payments / PII and needs a threat model",
            "you suspect a secret was committed, leaked, or misused",
            "you want an OWASP ASVS checklist applied to an existing service",
            "supply-chain risk (deps, build, registry) needs review",
        ],
        "ru_when": [
            "новая фича работает с auth / платежами / PII — нужен threat model",
            "подозрение что секрет был закоммичен, утёк или используется неправильно",
            "хочешь применить OWASP ASVS-чеклист к существующему сервису",
            "supply-chain риск (deps, build, registry) — нужно ревью",
        ],
        "en_out": "General code review → Code Reviewer. CI/CD infra hardening → SRE/DevOps.",
        "ru_out": "Общее ревью кода → Code Reviewer. Hardening CI/CD-инфры → SRE/DevOps.",
        "examples": [
            ("@GCW: Senior Security Engineer threat model для нового SSO-flow с SAML и OIDC", None),
            ("@GCW: Senior Security Engineer ASVS-чеклист L2 для billing-сервиса", None),
            ("@GCW: Senior Security Engineer кто-то закоммитил `.env` с AWS key — что делать пошагово", None),
        ],
        "en_collab": "Pairs with Tech Lead (design-time), Senior System Engineer (fix-time), SRE/DevOps (infra hardening).",
        "ru_collab": "В паре с Tech Lead (на дизайне), Senior System Engineer (на фиксах), SRE/DevOps (hardening инфры).",
    },
    ("gcw-techwriter", "tech-writer"): {
        "en_scope": (
            "Team-facing technical writer. Produces API references, runbooks, ADRs, task "
            "descriptions, changelogs. Companion to Docs Writer — Tech Writer writes "
            "individual documents, Docs Writer owns the structured docs system."
        ),
        "ru_scope": (
            "Технический писатель, направленный внутрь команды. Делает API-референсы, "
            "runbook'и, ADR, описания задач, changelog'и. Спутник Docs Writer'а — Tech "
            "Writer пишет **отдельные документы**, Docs Writer владеет **структурой**."
        ),
        "en_when": [
            "you need an API reference, runbook, or ADR for a specific component",
            "you need a sharp task description with acceptance criteria",
            "you need a changelog entry that humans will actually read",
        ],
        "ru_when": [
            "нужен API-референс, runbook или ADR для конкретного компонента",
            "нужно чёткое описание задачи с acceptance criteria",
            "нужна changelog-запись, которую люди реально прочитают",
        ],
        "en_out": "Whole-site rewrite / docs system / multi-page guide → Docs Writer. Diagrams-as-code → use `diagram-authoring` skill.",
        "ru_out": "Переписать сайт / docs-система / multi-page гайд → Docs Writer. Диаграммы-as-code → скилл `diagram-authoring`.",
        "examples": [
            ("@GCW: Tech Writer API-референс для эндпойнта POST /v1/checkout/preview", None),
            ("@GCW: Tech Writer runbook для алерта \"billing-queue-lag-high\"", None),
            ("@GCW: Tech Writer ADR на выбор Postgres LISTEN/NOTIFY vs Kafka для in-app notifications", None),
        ],
        "en_collab": "Pairs with each senior to document their work; hand-off to Docs Writer when the deliverable grows past a single doc.",
        "ru_collab": "В паре с каждым senior'ом — документирует их работу; handoff к Docs Writer когда задача перерастает один документ.",
    },
    ("gcw-research", "researcher"): {
        "en_scope": (
            "Research orchestrator. Decomposes an open research question, dispatches "
            "specialist workers (web-scout, fact-checker, summarizer, analyzer), and "
            "synthesises a cited report. Used when you need external evidence, not just "
            "code reading."
        ),
        "ru_scope": (
            "Оркестратор research'а. Декомпозирует открытый исследовательский вопрос, "
            "диспетчерует специализированных воркеров (web-scout, fact-checker, "
            "summarizer, analyzer) и собирает отчёт с цитатами. Нужен когда требуются "
            "**внешние свидетельства**, а не чтение кодбазы."
        ),
        "en_when": [
            "the question requires external sources (web, papers, vendor docs)",
            "you need a comparison of approaches/tools with tradeoffs",
            "a claim needs cross-source fact-checking",
        ],
        "ru_when": [
            "вопрос требует внешних источников (web, статьи, vendor-доки)",
            "нужно сравнение подходов/инструментов с tradeoff'ами",
            "утверждение требует кросс-проверки по источникам",
        ],
        "en_out": "Implementation after research → relevant engineering senior. Internal-codebase questions → ask the relevant senior directly, not Researcher.",
        "ru_out": "Реализация после исследования → к нужному engineering-senior'у. Вопросы внутри кодбазы → к senior'у напрямую, не Researcher.",
        "examples": [
            ("@GCW: Researcher сравни ScyllaDB vs Postgres+Citus для time-series 5B rows/day", None),
            ("@GCW: Researcher что считается state-of-the-art для prompt injection defense в 2026", None),
            ("@GCW: Researcher факт-чек: правда ли что Kubernetes 1.30 даёт нативную поддержку sidecar lifecycle", None),
        ],
        "en_collab": "Outbound: feeds findings into Product Architect (decisions), Tech Lead (design choices), Senior Security Engineer (threat data).",
        "ru_collab": "Выход: кормит результатами Product Architect (решения), Tech Lead (дизайн-выбор), Senior Security Engineer (угрозы).",
    },
    ("gcw-troubleshoot", "troubleshooter"): {
        "en_scope": (
            "Deep hypothesis-driven debugging orchestrator. Generates ranked falsifiable "
            "hypotheses, verifies them in bounded scope, correlates logs/traces/metrics, "
            "and produces a user summary + compact handoff report. Never auto-fixes "
            "unless explicitly asked."
        ),
        "ru_scope": (
            "Оркестратор глубокой hypothesis-driven диагностики. Генерирует ранжированные "
            "**фальсифицируемые** гипотезы, верифицирует их в ограниченном scope, "
            "коррелирует логи/трейсы/метрики и выдаёт user-summary + компактный "
            "handoff-отчёт. Сам не чинит, если явно не попросили."
        ),
        "en_when": [
            "a bug is reproducible but you don't know why",
            "an incident left a smoking gun and you need a structured RCA",
            "you have a hypothesis but want it falsified rigorously, not confirmed",
        ],
        "ru_when": [
            "баг воспроизводится, но непонятно почему",
            "после инцидента остались следы — нужен структурный RCA",
            "у тебя есть гипотеза — нужно строго **опровергнуть** или подтвердить",
        ],
        "en_out": "Fixing the bug → route to engineering senior. Open-ended quality review → Code Reviewer.",
        "ru_out": "Сам фикс → к engineering-senior'у. Открытый quality-ревью → Code Reviewer.",
        "examples": [
            ("@GCW: Troubleshooter падает тест `test_idempotency_concurrent` в 1 из 30 запусков mode=deep", None),
            ("@GCW: Troubleshooter после деплоя 14:02 5xx на /checkout, логи внутри, mode=standard", None),
            ("@GCW: Troubleshooter user сообщает пропавшие токены в БД, scope=auth/, mode=quick", None),
        ],
        "en_collab": "Inbound: any senior or user. Outbound: hands fix work to engineering seniors with the handoff report attached.",
        "ru_collab": "Вход: любой senior или пользователь. Выход: отдаёт фикс engineering-senior'ам вместе с handoff-отчётом.",
    },
    ("gcw-code-review", "code-reviewer"): {
        "en_scope": (
            "Multi-pass code-review orchestrator. Runs security / architecture / quality / "
            "performance / test reviewers in parallel, lets a critic kill duplicates and "
            "false positives, optionally dispatches a refactorer. Three modes: quick / "
            "standard / deep."
        ),
        "ru_scope": (
            "Оркестратор multi-pass code-review. Параллельно запускает ревьюверов по "
            "security / architecture / quality / performance / test, даёт critic'у убить "
            "дубликаты и false positive'ы, опционально вызывает refactorer'а. Три режима: "
            "quick / standard / deep."
        ),
        "en_when": [
            "you have a PR or diff and want a thorough review across all axes",
            "you want findings deduplicated by a critic, not raw output",
            "you want optional auto-refactor for safe-to-auto findings",
        ],
        "ru_when": [
            "есть PR/дифф — нужно полное ревью по всем осям",
            "хочешь findings без дубликатов (через critic), а не сырьё",
            "хочешь опциональный авто-рефактор для безопасных findings",
        ],
        "en_out": "Bug RCA → Troubleshooter. Implementing a feature from scratch → Tech Lead → Senior System Engineer.",
        "ru_out": "RCA бага → Troubleshooter. Реализация фичи с нуля → Tech Lead → Senior System Engineer.",
        "examples": [
            ("@GCW: Code Reviewer mode=standard scope=plugins/gcw-engineering/", None),
            ("@GCW: Code Reviewer mode=deep PR #214", None),
            ("@GCW: Code Reviewer mode=quick — посмотри только security + quality в diff HEAD~1", None),
        ],
        "en_collab": "Inbound: any senior or user. Outbound: refactor → Senior System Engineer or its refactorer; deep RCA → Troubleshooter.",
        "ru_collab": "Вход: любой senior или пользователь. Выход: рефактор → Senior System Engineer или refactorer; глубокий RCA → Troubleshooter.",
    },
    ("gcw-docs", "docs-writer"): {
        "en_scope": (
            "Documentation system owner. Plans structured documentation efforts: repo "
            "mapping, multi-page guides, frontend/feature implementation docs, style "
            "consistency. Uses the `docs-core` umbrella workflow."
        ),
        "ru_scope": (
            "Владеет **системой документации**. Планирует структурные docs-задачи: "
            "маппинг репо, multi-page гайды, документация frontend/feature implementation, "
            "единый стиль. Использует umbrella-workflow `docs-core`."
        ),
        "en_when": [
            "you need to set up or restructure a whole docs site",
            "you need an end-to-end feature implementation guide across multiple pages",
            "the team's docs lack a consistent style/IA and you want to fix it",
        ],
        "ru_when": [
            "нужно поднять или перестроить целый docs-сайт",
            "нужен end-to-end implementation guide на несколько страниц",
            "у команды нет единого стиля/IA в доках — надо починить",
        ],
        "en_out": "Single README / runbook / ADR → Tech Writer. Research feeding docs → Researcher.",
        "ru_out": "Один README / runbook / ADR → Tech Writer. Исследование под доки → Researcher.",
        "examples": [
            ("@GCW: Docs Writer построй docs-сайт на MkDocs Material для проекта `payments`", None),
            ("@GCW: Docs Writer гайд \"implement a new event consumer\" на 3-4 страницы", None),
            ("@GCW: Docs Writer приведи existing /docs/ к единому стилю + IA", None),
        ],
        "en_collab": "Pairs with Tech Writer (atomic docs), Researcher (external evidence), Senior Frontend Developer (site UI).",
        "ru_collab": "В паре с Tech Writer (атомарные доки), Researcher (внешние данные), Senior Frontend Developer (UI сайта).",
    },
    ("gcw-executor", "executor"): {
        "en_scope": (
            "Disciplined task executor. Follows a precise instruction list **literally**, "
            "calls the executor-analyst subagent for heavy thinking, and reports back "
            "concisely. Use when you have already decided WHAT and just need WHO to do it "
            "precisely."
        ),
        "ru_scope": (
            "Дисциплинированный исполнитель задач. Следует точному списку инструкций "
            "**буквально**, зовёт сабагента executor-analyst для тяжёлого размышления и "
            "отчитывается коротко. Нужен когда **уже решено что делать** и нужен только "
            "**кто сделает точно**."
        ),
        "en_when": [
            "the steps are fully spelled out and you don't want creative interpretation",
            "you want a single-pass execution of a checklist",
            "the task itself is bounded but needs careful sub-analysis on one step",
        ],
        "ru_when": [
            "шаги полностью прописаны, не нужна творческая интерпретация",
            "нужно одно-проходное исполнение чеклиста",
            "задача ограниченная, но один шаг требует аккуратного под-анализа",
        ],
        "en_out": "Open-ended task with unclear scope → route to the right senior. Multi-domain feature → Tech Lead.",
        "ru_out": "Открытая задача с неясным scope → нужный senior. Мультидоменная фича → Tech Lead.",
        "examples": [
            ("@GCW: Task Executor выполни шаги 1-7 из RUNBOOK_DEPLOY.md, остановись и спроси перед шагом 5", None),
            ("@GCW: Task Executor применить этот diff и запустить `make verify`, отчитайся коротко", None),
            ("@GCW: Task Executor для каждого файла в `src/billing/` добавь header-комментарий по шаблону X", None),
        ],
        "en_collab": "Inbound: any senior or user with a precise checklist. Outbound: executor-analyst for thinking, then back.",
        "ru_collab": "Вход: любой senior или пользователь с точным чеклистом. Выход: executor-analyst для размышления, потом обратно.",
    },
    ("gcw-model-ops", "model-manager"): {
        "en_scope": (
            "Owns the GCW model tier catalog (`models.yaml`) and tool-profile catalog "
            "(`tool-profiles.yaml`). Swaps models across tiers, audits agents for "
            "tier-vs-explicit-model and profile-vs-explicit-tools usage, re-runs the "
            "installer to propagate changes."
        ),
        "ru_scope": (
            "Владеет catalog'ом model tier'ов (`models.yaml`) и tool-profile (`tool-profiles.yaml`). "
            "Меняет модели по tier'ам, делает аудит агентов на explicit-model vs tier и "
            "explicit-tools vs profile, перезапускает инсталлятор для распространения."
        ),
        "en_when": [
            "a provider released a new model and you want to swap it into a tier",
            "you want to know which agents are pinned vs using tiers",
            "you want a `doctor` check of tier+profile consistency",
        ],
        "ru_when": [
            "вышла новая модель — нужно подменить в tier'е",
            "хочешь понять кто из агентов pinned vs использует tier'ы",
            "хочешь `doctor`-проверку консистентности tier+profile",
        ],
        "en_out": "Adding a new agent → relevant senior plugin. Routing rules → Concierge / routing-protocol docs.",
        "ru_out": "Добавление нового агента → нужный senior-плагин. Правила маршрутизации → Concierge / routing-protocol docs.",
        "examples": [
            ("@GCW: Model Manager swap strong Claude-Sonnet-4.6 на Claude-Sonnet-4.7", None),
            ("@GCW: Model Manager audit — кто из агентов pinned вместо tier", None),
            ("@GCW: Model Manager doctor — что не так с tier+profile сейчас", None),
        ],
        "en_collab": "Outbound: re-runs installer; touches every agent transitively. Inbound: any senior asking for a model swap.",
        "ru_collab": "Выход: перезапускает инсталлятор; задевает каждого агента транзитивно. Вход: любой senior с запросом смены модели.",
    },
    ("gcw-session", "session-operator"): {
        "en_scope": (
            "Session lifecycle operator. Bootstraps a new chat with prior context, runs "
            "mid-session checkpointing, prepares handoff summaries for the next session "
            "or developer."
        ),
        "ru_scope": (
            "Оператор жизненного цикла сессии. Bootstrap'ит новый чат прошлым контекстом, "
            "делает mid-session чекпойнты, готовит handoff-саммари для следующей сессии "
            "или другого разработчика."
        ),
        "en_when": [
            "you start a new chat and want the prior project context loaded",
            "you're about to hit context limits and want a checkpoint",
            "you're handing off to another developer or session",
        ],
        "ru_when": [
            "начинаешь новый чат и хочешь подгрузить прошлый контекст проекта",
            "близко к лимиту контекста — нужен checkpoint",
            "передаёшь работу другому разработчику или сессии",
        ],
        "en_out": "Memory curation across sessions → vesma integration pack agents (`vesma-curator` / `vesma-processor`, repo vesmaro/vesma).",
        "ru_out": "Курация памяти между сессиями → агенты Vesma integration pack (`vesma-curator` / `vesma-processor`, репо vesmaro/vesma).",
        "examples": [
            ("@GCW: Session Operator bootstrap — подгрузи контекст проекта `payments`", None),
            ("@GCW: Session Operator checkpoint — мы на 80% контекста", None),
            ("@GCW: Session Operator handoff для коллеги, который продолжит завтра", None),
        ],
        "en_collab": "Pairs with the Vesma pack's `vesma-curator` for cross-session memory; otherwise feeds every active senior with restored context.",
        "ru_collab": "В паре с `vesma-curator` из Vesma pack для cross-session памяти; кормит активного senior'а восстановленным контекстом.",
    },
    ("gcw-session", "session-coordinator"): {
        "en_scope": (
            "Central per-project session coordinator — the L1 of the three-level "
            "coordination model (CR-084). Owns the project's living roadmap, the board "
            "with claim-based mandates, the spawn of L2 line sessions, order gates "
            "between waves, personal verification/acceptance, session lifecycle "
            "(cards, ribbons, closure) and owner reports. Never executes the carriers' work."
        ),
        "ru_scope": (
            "Центральный сессионный координатор проекта — уровень L1 трёхуровневой модели "
            "координации (CR-084). Держит живой роадмап проекта, борд с мандатами-клеймами, "
            "спавн L2 линейных сессий, гейты порядка между волнами, личную верификацию/приёмку, "
            "жизненный цикл сессий (карточки, ленты, закрытие) и доклады владельцу. "
            "Работу носителей сам не исполняет."
        ),
        "en_when": [
            "a project runs multi-session waves and needs one owner of roadmap, board and gates",
            "you want the project status («where are we», CR-043)",
            "a session chain needs spawn, acceptance, death detection and closure by one arbiter",
        ],
        "ru_when": [
            "проект гоняет многосессионные волны и нужен один хозяин роадмапа, борда и гейтов",
            "нужен статус проекта («как обстановка», CR-043)",
            "цепь сессий требует спавна, приёмки, детекции смерти и закрытия одним арбитром",
        ],
        "en_out": "Engineering lines run as L2 sessions under the Tech Lead; releases → Git Workflow Specialist; product scope → Product Architect.",
        "ru_out": "Инженерные линии идут как L2-сессии под ТехЛидом; релизы → Git Workflow Specialist; продуктовый скоуп → Product Architect.",
        "examples": [
            ("@GCW: Session Coordinator status — как обстановка по проекту", None),
            ("@GCW: Session Coordinator — прогони следующую волну: линии A и B, гейт между ними", None),
            ("@GCW: Session Coordinator — сессия X молчит, проверь признаки смерти и поставь наследника", None),
        ],
        "en_collab": "Every L2 line session consolidates upward to the Coordinator via CR-057 envelopes; the Coordinator consolidates the wave to the owner.",
        "ru_collab": "Каждая L2 линейная сессия консолидируется наверх координатору конвертами CR-057; координатор консолидирует волну владельцу.",
    },
}


# ---------- rendering ----------

def _md_codeblock(skill_name: str, desc: str, repo_rel_path: str) -> str:
    """Render a skill list item with a correct relative link.

    repo_rel_path is the skill's path relative to the repo root
    (e.g. 'skills-canonical/feedback-report.SKILL.md' or
    'plugins/gcw-docs/skills/api-helper/SKILL.md'). Docs live 4
    directories deep (docs/{en,ru}/agents/<plugin>/), so the
    relative prefix back to repo root is '../../../../'.
    """
    link = f"../../../../{repo_rel_path}"
    if desc:
        return f"- [`{skill_name}`]({link}) — {desc}"
    return f"- [`{skill_name}`]({link})"


def _render(
    lang: str,
    plugin: str,
    stem: str,
    fm: dict,
    body: str,
    plugin_data: dict,
    profiles: dict[str, list[str]],
    skill_idx: dict[str, tuple[str, str]],
    agent_plugin_map: dict[str, tuple[str, str]],
    meta: dict,
) -> str:
    name = fm.get("name", stem)
    desc = fm.get("description", "")
    model_tier = fm.get("model_tier", "—")
    model_pinned = fm.get("model")
    tool_profile = fm.get("tool_profile", "—")
    tools = fm.get("tools")
    if not tools and tool_profile in profiles:
        tools = profiles[tool_profile]
    workers = fm.get("agents", [])
    arg_hint = fm.get("argument-hint", "")
    user_invocable = fm.get("user-invocable", "")

    is_ru = lang == "ru"

    def L(en, ru):
        return ru if is_ru else en

    invocation = f"`@{name}`" + (f" `{arg_hint}`" if arg_hint else "")

    # Build properties rows
    rows = [
        (L("Plugin", "Плагин"), f"[`{plugin}`](../../../../plugins/{plugin}/)"),
        (
            L("Agent file", "Файл агента"),
            f"[`plugins/{plugin}/agents/{stem}.agent.md`](../../../../plugins/{plugin}/agents/{stem}.agent.md)",
        ),
        (L("Model tier", "Model tier"), f"`{model_tier}`"),
    ]
    if model_pinned:
        pinned = ", ".join(f"`{m}`" for m in (model_pinned if isinstance(model_pinned, list) else [model_pinned]))
        rows.append((L("Pinned models", "Pinned модели"), pinned))
    rows.append((L("Tool profile", "Tool profile"), f"`{tool_profile}`"))
    if tools:
        rows.append((L("Resolved tools", "Резолвленные tools"), ", ".join(f"`{t}`" for t in tools)))
    if workers:
        rows.append(
            (
                L("Worker subagents", "Воркеры (subagents)"),
                ", ".join(f"`{w}`" for w in workers),
            )
        )
    rows.append((L("User-invocable", "Вызываемый пользователем"), "✅" if user_invocable in ("true", True) else "—"))
    rows.append((L("Invocation", "Вызов"), invocation))

    props_table = "| " + L("Property", "Свойство") + " | " + L("Value", "Значение") + " |\n|---|---|\n"
    for k, v in rows:
        props_table += f"| {k} | {v} |\n"

    # Skills list (from plugin.json). Resolve each skill name to its
    # actual location (canonical or plugin-local) via skill_idx.
    plugin_skills = plugin_data.get("skills", [])
    if plugin_skills:
        lines = []
        for s in plugin_skills:
            entry = skill_idx.get(s)
            if entry:
                skill_desc, repo_rel = entry
                lines.append(_md_codeblock(s, skill_desc.strip(), repo_rel))
            else:
                # Skill not found anywhere — emit name without a link
                # rather than a guaranteed-broken link.
                lines.append(f"- `{s}`")
        skills_md = "\n".join(lines)
    else:
        skills_md = "_—_"

    # Body: shift each markdown heading by +2 (#  → ###, ## → ####, ...) so the
    # embedded spec sits cleanly under the "## Specification" H2.
    def _demote(m: re.Match) -> str:
        return "#" * min(6, len(m.group(1)) + 2) + " "

    body_demoted = re.sub(r"^(#{1,4}) ", _demote, body, flags=re.MULTILINE)

    # Examples
    ex_lines = []
    for prompt, note in meta.get("examples", []):
        ex_lines.append(f"```text\n{prompt}\n```")
        if note:
            ex_lines.append(f"_{note}_")
        ex_lines.append("")
    examples_md = "\n".join(ex_lines).rstrip() or "_—_"

    # Section labels
    h_overview = L("## What this agent does", "## Что делает этот агент")
    h_spec = L("## Specification (verbatim from agent source)", "## Спецификация (verbatim из исходника агента)")
    h_when = L("## When to call", "## Когда вызывать")
    h_not = L("## When NOT to call (route elsewhere)", "## Когда НЕ вызывать (маршрут)")
    h_inv = L("## Invocation", "## Как вызвать")
    h_ex = L("## Example prompts", "## Примеры вызовов")
    h_skills = L("## Skills this agent relies on", "## Скиллы, на которых построен агент")
    h_workers = L("## Worker subagents", "## Воркеры (subagents)")
    h_collab = L("## Collaboration map", "## Карта сотрудничества")
    h_see = L("## See also", "## См. также")
    h_props = L("## Properties", "## Свойства")

    when_items = "\n".join(f"- {x}" for x in meta.get("ru_when" if is_ru else "en_when", []))
    out_text = meta.get("ru_out" if is_ru else "en_out", "")
    scope_text = meta.get("ru_scope" if is_ru else "en_scope", "")
    collab_text = meta.get("ru_collab" if is_ru else "en_collab", "")

    workers_md = ""
    if workers:
        worker_lines = []
        for w in workers:
            # Resolve each worker reference (exact name: value or stem) —
            # workers may live in a different plugin than the orchestrator.
            w_plugin, w_stem = agent_plugin_map.get(w, (plugin, w))
            worker_lines.append(
                f"- [`{w}`](../../../../plugins/{w_plugin}/agents/{w_stem}.agent.md)"
            )
        workers_md = (
            "\n".join(worker_lines)
            + "\n\n"
            + L(
                "These are dispatched by the orchestrator; they are not user-invocable.",
                "Воркеры диспетчеризуются оркестратором; пользователь напрямую их не зовёт.",
            )
        )
    else:
        workers_md = L("This agent has no worker subagents.", "У агента нет воркеров.")

    see_also = [
        f"- [{L('Routing protocol', 'Протокол маршрутизации')}](../../routing-protocol.md)",
        f"- [{L('Tool profiles', 'Tool Profiles')}](../../tool-profiles.md)",
        f"- [{L('Agent index', 'Индекс агентов')}](../README.md)",
        f"- [{L('Plugin manifest', 'Манифест плагина')}: `plugins/{plugin}/plugin.json`](../../../../plugins/{plugin}/plugin.json)",
        f"- [{L('Agent source', 'Исходник агента')}: `plugins/{plugin}/agents/{stem}.agent.md`](../../../../plugins/{plugin}/agents/{stem}.agent.md)",
    ]

    parts = [
        f"# {name}",
        "",
        f"> {desc}" if desc else "",
        "",
        h_overview,
        "",
        scope_text,
        "",
        h_props,
        "",
        props_table,
        h_when,
        "",
        when_items or "_—_",
        "",
        h_not,
        "",
        out_text or "_—_",
        "",
        h_inv,
        "",
        L(
            f"In a VS Code Copilot chat: {invocation} followed by your request.",
            f"В чате VS Code Copilot: {invocation} и далее запрос.",
        ),
        "",
        h_ex,
        "",
        examples_md,
        "",
        h_skills,
        "",
        skills_md,
        "",
        h_workers,
        "",
        workers_md,
        "",
        h_collab,
        "",
        collab_text or "_—_",
        "",
        h_spec,
        "",
        body_demoted.rstrip(),
        "",
        h_see,
        "",
        "\n".join(see_also),
        "",
    ]
    return "\n".join(p for p in parts if p is not None).rstrip() + "\n"


# ---------- main ----------

def _build_all_pages() -> list[tuple[str, str]]:
    """Render every agent page for both EN+RU.

    Returns ``[(relative_path, content), ...]``. Used by both the write
    mode and ``--check`` drift mode so the two paths cannot diverge.
    """
    profiles = _load_tool_profiles()
    skill_idx = _build_skill_index()
    agent_plugin_map = _build_agent_plugin_map()
    pages: list[tuple[str, str]] = []
    missing: list[str] = []
    for (plugin, stem), meta in META.items():
        agent_file = PLUGINS_DIR / plugin / "agents" / f"{stem}.agent.md"
        plugin_json = PLUGINS_DIR / plugin / "plugin.json"
        if not agent_file.exists():
            missing.append(str(agent_file))
            continue
        fm, body = _parse_frontmatter(agent_file.read_text())
        plugin_data = json.loads(plugin_json.read_text()) if plugin_json.exists() else {}
        for lang, base in (("en", DOCS_EN), ("ru", DOCS_RU)):
            out_dir = base / plugin
            rel = out_dir / f"{stem}.md"
            content = _render(lang, plugin, stem, fm, body, plugin_data, profiles, skill_idx, agent_plugin_map, meta)
            pages.append((str(rel), content))
    if missing:
        print("MISSING:")
        for m in missing:
            print("  " + m)
        raise SystemExit(1)
    return pages


def cmd_check() -> int:
    """Exit 0 if all agent docs are fresh, exit 1 if stale (drift or missing).

    Mirrors the ``--check`` convention from ``gen_registry.py`` and
    ``gen_profile_matrix.py``. The rendered content is compared byte-for-byte
    against the on-disk file; since ``gen_agent_docs.py`` has no volatile
    timestamp in its output, no normalisation is needed.
    """
    pages = _build_all_pages()
    drift: list[str] = []
    for rel, fresh in pages:
        path = ROOT / rel
        if not path.exists():
            drift.append(f"{rel}: missing")
            continue
        on_disk = path.read_text(encoding="utf-8")
        if on_disk != fresh:
            drift.append(f"{rel}: stale")
    if drift:
        print(f"Agent docs are stale ({len(drift)} of {len(pages)} pages):")
        for d in drift:
            print(f"  - {d}")
        print("Run `python3 scripts/gen_agent_docs.py` to update.")
        return 1
    print(f"Agent docs are fresh ({len(pages)} pages, no drift).")
    return 0


def cmd_write() -> int:
    """Render and write every agent page. Returns process exit code."""
    pages = _build_all_pages()
    for rel, content in pages:
        path = ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    # Print one OK line per agent (both langs) to match the historical output shape.
    seen: set[str] = set()
    for rel, _ in pages:
        key = "/".join(rel.split("/")[-2:]).removesuffix(".md")
        if key in seen:
            continue
        seen.add(key)
        print(f"OK {key}")
    print(f"\nWrote {len(pages)} pages.")
    return 0


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(
        description="Auto-generate per-agent documentation pages under docs/{en,ru}/agents/.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="dry-run: report drift only (exit 1 if any page is stale or missing)",
    )
    args = parser.parse_args()
    if args.check:
        return cmd_check()
    return cmd_write()


if __name__ == "__main__":
    raise SystemExit(main())
