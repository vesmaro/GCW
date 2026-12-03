# Integration Guide: Adding a Senior with A2A Support

> **Audience**: GCW Agent Architect, plugin authors
> **Goal**: 3-шаговый чеклист для подключения нового senior'а к A2A-маршрутизации

## Prerequisites

- Senior описан в `*.agent.md` с корректным frontmatter
- `make verify` зелёный
- Плагин установлен (`make install-all` или `make install-plugin PLUGIN=...`)

## 3 шага

### Шаг 1: добавить `*.agent.md` (если нового senior'а ещё нет)

Стандартный senior с поддержкой A2A. Минимум:

```yaml
---
name: "GCW: <Display Name>"
description: <one-line>
argument-hint: "[<args>]"
model_tier: strong
tool_profile: implementer
user-invocable: true
handoffs:
  - label: <кому>
    agent: "GCW: <Other Senior>"
    prompt: <контекст>
---

# GCW: <Display Name>

...
```

**Не нужно** добавлять отдельное `a2a:` поле в frontmatter — Agent Card
**генерируется отдельно** скриптом.

### Шаг 2: сгенерировать Agent Card

```bash
python3 scripts/generate_a2a_cards.py
# или для одного плагина:
python3 scripts/generate_a2a_cards.py --plugin gcw-engineering
```

Скрипт:

- Проходит по `plugins/*/agents/*.agent.md`
- Извлекает name, description, model_tier, tool_profile, handoffs
- Создаёт `a2a/agents/<senior-id>.json` с дефолтами

**Если файл уже есть** — ручные правки (routing_keywords, tags) **сохраняются**, остальное обновляется.

### Шаг 3: ручная правка Agent Card

Открой `a2a/agents/<senior-id>.json` и **допиши вручную**:

```json
{
  ...
  "capabilities": ["<thing-1>", "<thing-2>"],
  "routing": {
    "accepts_routes_from": ["gcw-..."],     // может быть уже заполнено из handoffs:
    "routing_keywords": ["<word1>", "<word2>", "<multi-word phrase>"]
  },
  "tags": ["<tag1>", "<tag2>"]
}
```

| Поле | Источник | Зачем ручная правка |
|---|---|---|
| `capabilities` | Из description keywords | Нужно решить, что senior реально умеет (не всё, что в description) |
| `routing.accepts_routes_from` | Из handoffs: (auto) | Можно добавить peers, которые не в handoffs: (например, всегда добавлять Chief of Staff) |
| `routing.routing_keywords` | **Только ручная** | Какие слова клиента должны триггерить роутинг к этому senior'у. Очень важно — определяет discoverability |
| `tags` | **Только ручная** | Для cross-conversation search |
| `max_chain_depth` | (опционально) | Override глобального лимита 3. Обычно не трогаем |

## 4. Проверка

```bash
# 1. JSON Schema валидна
python3 -c "
import json, jsonschema
schema = json.load(open('docs/a2a/schemas/agent-card.schema.json'))
card = json.load(open('a2a/agents/gcw-senior-dba.json'))
jsonschema.validate(card, schema)
print('OK')
"

# 2. make verify (включает проверку a2a)
make verify

# 3. Тесты
pytest tests/test_a2a_cards.py -v
```

## 5. Полный пример: добавляем Senior SRE/DevOps

```bash
# 1. *.agent.md уже есть в plugins/gcw-ops/agents/sre-devops.agent.md

# 2. Генерируем card
python3 scripts/generate_a2a_cards.py --plugin gcw-ops

# 3. Открываем и правим
cat a2a/agents/gcw-sre-devops.json
```

```json
{
  "id": "gcw-sre-devops",
  "name": "GCW: SRE/DevOps",
  "version": "0.6.0",
  "plugin": "gcw-ops",
  "agent_file": "agents/sre-devops.agent.md",
  "description": "Senior SRE / DevOps engineer — owns CI/CD, IaC, observability, SLOs, incident response.",
  "model_tier": "strong-coding",
  "tool_profile": "implementer",
  "capabilities": [
    "ci-cd-pipelines",
    "iac-terraform",
    "observability-setup",
    "incident-response",
    "deployment-rollout"
  ],
  "routing": {
    "accepts_routes_from": [
      "gcw-tech-lead",
      "gcw-senior-system-engineer",
      "gcw-senior-frontend-developer",
      "gcw-senior-dba",
      "gcw-senior-qa-engineer",
      "gcw-senior-security-engineer"
    ],
    "routing_keywords": [
      "deploy", "deployment", "rollout", "rollback",
      "ci/cd", "pipeline", "github actions", "jenkins",
      "terraform", "ansible", "helm", "kustomize",
      "kubernetes", "k8s", "docker", "container",
      "observability", "monitoring", "alert", "prometheus", "grafana",
      "slo", "sli", "error budget",
      "incident", "outage", "postmortem"
    ]
  },
  "tags": ["k8s", "terraform", "aws", "gcp", "ci-cd", "sre"]
}
```

```bash
# 4. Валидация
python3 -c "
import json, jsonschema
schema = json.load(open('docs/a2a/schemas/agent-card.schema.json'))
card = json.load(open('a2a/agents/gcw-sre-devops.json'))
jsonschema.validate(card, schema)
print('OK')
"
# → OK

make verify
pytest tests/test_a2a_cards.py -v
# → все зелёные
```

## 6. Anti-patterns

| ❌ Не делай | ✅ Делай |
|---|---|
| Копировать routing_keywords из чужого senior'а | Писать keywords под свой домен |
| Ставить 20+ capabilities | 3-7 capabilities, ровно те, что senior **реально** делает |
| Оставлять accepts_routes_from пустым | Заполнять всеми коллегами по домену |
| Использовать `accepts_routes_from: ["*"]` | Whitelist конкретных A2A ids |
| Переписывать `id`, `plugin`, `agent_file` | Эти поля генерируются автоматически, не трогай |

## 7. Когда перегенерировать

| Событие | Что делать |
|---|---|
| Перенёс senior'а в другой plugin | `mv`, потом `python3 scripts/generate_a2a_cards.py` (создаст card в новом месте) |
| Поменял `name:` в frontmatter | `python3 scripts/generate_a2a_cards.py` (name в card обновится, `id` — нет) |
| Добавил `handoffs:` запись | `python3 scripts/generate_a2a_cards.py` (`accepts_routes_from` обновится у **обратного** senior'а) |
| Поменял `routing_keywords` руками | НЕ запускай скрипт без `--preserve-manual` (иначе затَرёт) |
| Поменял `tags` руками | Аналогично |

Скрипт **по умолчанию preserve'ит** ручные правки `routing_keywords` и `tags`. Это safe.
