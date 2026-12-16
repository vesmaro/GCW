# Тиры моделей

Каждый агент GCW в своём frontmatter указывает `model_tier:` вместо сырого значения `model:`. При установке резолвер
(`_resolve_model_tier_in_text` в `scripts/manage_customizations.py`) читает `models.yaml` в корне репозитория и
подставляет вместо тира конкретную **скалярную** строку `model:` — **primary** тира.

Цепочка fallback, записанная в `models.yaml`, потребляется инструментарием GCW (swap/promote в model-manager,
аудиты) — см. раздел «Семантика failover — что VS Code делает на самом деле» о том, что VS Code делает с
ней, а что нет.

Так каталог моделей живёт в одном месте, и смена провайдера — это правка одного файла.

## Текущая политика — GLM-5.3 cloud rebase (models.yaml v4, 2026-10-03)

Вердикт владельца (2026-10-03, дословно): *«старшая модель — glm-5.3, все остальные — glm-5.3-flash (провайдеры —
ollama-cloud, z.ai. Использовать тот провайдер, где квоты есть, если упирается в квоты — переключаться на
второго.. и так по кругу)»*.

Конкретно:

- `flagship` и `flagship-reasoning` → **GLM 5.3** (primary `ollama-cloud`, fallback `z`).
- Все остальные тиры → **GLM 5.3 Flash** (primary `ollama-cloud`, fallback `z`).
- Цепочки fallback кодируют цикл провайдеров владельца `ollama-cloud ↔ z`; глубокие стопы флагмана деградируют во
  flash (та же семья моделей), а не в чужую семью.

Строки моделей — это **qualified-имена** VS Code формата `Name (vendor)`, и они обязаны совпадать с display-name
живого пикера дословно. Источник истины: снимок пикера 2026-10-02 (`chat.cachedLanguageModels.v2`, 116 моделей):

| Провайдер (vendor) | Живой id | Display name | Заметки |
| --- | --- | --- | --- |
| ollama-cloud (private provider) | `ollama-cloud/ollama-cloud/glm-5.3` | `GLM 5.3` | primary старших |
| ollama-cloud | `ollama-cloud/ollama-cloud/glm-5.3-flash` | `GLM 5.3 Flash` | primary всех остальных |
| z (selfagency.z-models-vscode) | `z/glm-5.3` | `Glm 5.3` | fallback старших (регистр «Glm»!) |
| z | `z/glm-5.3-flash` | `Glm 5.3 Flash` | fallback всех остальных |
| z | `z/glm-5.3-flashx` | `Glm 5.3 Flashx` | **отдельная модель, не алиас** flash; в каталоге не используется |

Удалены как мёртвые (в живом снимке таких vendor/моделей нет): все шесть записей `(copilot)` (Auto, Claude Opus 4.7,
Claude Sonnet 4.6, Claude Haiku 4.5, GPT-5, GPT-5 mini) и все локальные стопы `(ollama)` (minimax-m3, kimi-k2.6,
kimi-k2-thinking, qwen3-vl:235b-instruct, devstral-2:123b, gemma4:31b, ministral-3:14b). Часть этих имён живёт на
vendor'е **ollama-cloud** (например `MiniMax M3`, `Kimi K2.6` — см. `scripts/model_manager_known_models.json`) и при
необходимости возвращается как живой fallback.

## Почему семь тиров

Имя тира кодирует **две оси** одновременно:

- **Сила модели** — flagship → strong → fast → cheap.
- **Специализация** — generalist (по умолчанию) / reasoning / coding / writing.

После GLM-5.3 rebase специализация больше не меняет МОДЕЛЬ (везде GLM 5.3 или GLM 5.3 Flash); она остаётся осью
назначения — какой класс агентов получает старшую модель, и как каталог проведёт будущие смены моделей.

## Каталог тиров

| Тир | Модель | Сила | Специализация | Когда применять |
| --- | --- | --- | --- | --- |
| `flagship` | GLM 5.3 | топ | универсал | Мета-решения, дизайн системы агентов |
| `flagship-reasoning` | GLM 5.3 | топ | глубокое мышление | Threat-model безопасности, генерация гипотез, root cause |
| `strong` | GLM 5.3 Flash | высокая | универсал | Сеньоры продукта / ресёрча / аналитики |
| `strong-coding` | GLM 5.3 Flash | высокая | код-aware | Инженерные сеньоры, пишущие или читающие код |
| `strong-writing` | GLM 5.3 Flash | высокая | качество текста | Документ-сеньоры, выпускающие длинный контент |
| `fast` | GLM 5.3 Flash | средняя | ограниченные | Субагенты, воркеры, простые роутеры |
| `cheap` | GLM 5.3 Flash | низкая | пакетная | Чистая пропускная способность — резюме, форматирование |

## Семантика failover — что VS Code делает на самом деле

Честный учёт (проверено по docs VS Code, 2026-10; не обещаем больше, чем есть):

1. Docs VS Code допускают `model:` как скаляр **или** «prioritized list of models (array)»; для массива обещано:
   *«the system tries each model in order until an available one is found»*. Это failover по доступности в момент
   выбора. Про переключение при квотной ошибке в середине запроса docs **не** говорят.
2. Инсталлер GCW намеренно кладёт **только primary скаляром** — ранняя сборка VS Code отвергала массивы с ошибкой
   `Expected string, received array` (причина зафиксирована в `_resolve_model_tier_in_text`). Со скаляром
   **автопереключения при исчерпании квоты нет**.
3. Поэтому «упёрся в квоты — переключись на второго и так по кругу» сегодня достигается:
   - ручным выбором модели в пикере VS Code, или
   - `python3 scripts/model_manager.py swap --tier <тир> --model "<Name> (<vendor>)"` + переустановка — цикл на
     стороне каталога уже закодирован (`GLM 5.3 (ollama-cloud)` → `Glm 5.3 (z)` → `GLM 5.3 Flash (ollama-cloud)` →
     `Glm 5.3 Flash (z)` для старших; пара провайдеров для остальных тиров).
4. Если свежий поведенческий тест подтвердит поддержку массива, переключение инсталлера на массив превратит
   записанные цепочки в живой failover. Это правка одной строки в `_resolve_model_tier_in_text`, под решением ТЛ —
   до тех пор цепочки авторитетны только для инструментария и аудитов.

### Правило глубины fallback (ревизия)

Старое правило «каждому тиру ≥ 1 primary + 3 fallback» предполагало широкий ландшафт cloud-пиров, которого больше
нет. Новая планка: **у каждого тира минимум один fallback на втором провайдере (`z`)** — исчерпание квоты на
primary-провайдере всегда должно иметь межпровайдерский запасной путь. `flagship`/`flagship-reasoning` дополнительно
деградируют во flash (избыточность на уровне модели). Новые стопы добавлять только из живых моделей — никаких
мёртвых строк.

## Контракт frontmatter

Предпочтительная форма:

```yaml
---
name: "GCW: Senior System Engineer"
model_tier: strong-coding
---
```

После установки резолвер пишет (скаляр — ровно так):

```yaml
model: GLM 5.3 Flash (ollama-cloud)
```

Escape hatch — явный пин всегда побеждает:

```yaml
---
name: <агент>
model: "<модель>" # явный пин: <причина>
---
```

Escape hatch — только когда агенту действительно нужна не-дефолтная модель; причина фиксируется однострочным
комментарием (аудит флагает пины без обоснования). Историческая заметка: vision-analyst носил такой сырой пин
до 2026-12; теперь объявляет `model_tier: fast` — fast-тир резолвится в тот же мультимодальный Flash, а
требование vision-способности живёт в теле агента как MODEL-DRIFT контракт аудита (`@GCW: Model Manager`),
не во frontmatter.

## Агент → тир

| Агенты | Тир |
| --- | --- |
| Agent Architect, Design Studio | `flagship` |
| Senior Security Engineer, Code Reviewer, Troubleshooter, ts-hypothesis-generator | `flagship-reasoning` |
| Analytics Lead, Data Analyst, Product Architect, Product Manager, Researcher, Target User Group, Task Manager, UI/UX Designer, User Advocate | `strong` |
| Git Workflow Specialist, Senior DBA, Senior Frontend Developer, Senior QA Engineer, Senior System Engineer, SRE/DevOps, Tech Lead | `strong-coding` |
| Docs Writer, Tech Writer | `strong-writing` |
| Concierge, cr-refactorer, cr-specialist-reviewer, executor, Model Manager, vesma-curator, vesma-processor, research-analyzer, research-fact-checker, research-web-scout, Session Operator, ts-hypothesis-verifier, ts-observability-correlator, ts-repro-tester, vision-analyst | `fast` |
| research-summarizer | `cheap` |

## Выбор тира — дерево решений

1. **Проектирует других агентов / мета-архитектура?** → `flagship`.
2. **Ошибочный ответ = ущерб безопасности/данным или нужна генерация гипотез?** → `flagship-reasoning`.
3. **Пишет или ревьюит код, IaC, SQL, тесты?** → `strong-coding`.
4. **Основной продукт — длинный текст?** → `strong-writing`.
5. **Сеньор-универсал (продукт, ресёрч, аналитика)?** → `strong`.
6. **Ограниченный субагент / воркер?** → `fast`.
7. **Чистая пропускная способность (резюме, форматирование, классификация)?** → `cheap`.

## Правка каталога

`models.yaml` в корне репо — источник истины. Меняешь тир:

1. Правь `models.yaml` (подними `version:`).
2. `make verify` — парсинг YAML + проверки дрейфа сгенерированных доков.
3. Регенераты: `make docs-regen` (реестр, матрица профилей, доки агентов EN+RU).
4. Dry-run диффа деплоя, затем переустановка: `make install-all OVERWRITE=1` (сам деплой — команда ТЛ).

## См. также

- [Tool Profiles](tool-profiles.md) — как симметрично работает `tool_profile:`.
- `models.yaml` — сам каталог (в шапке — честный учёт failover).
- Скилл `model-tier-resolver` — система 7 тиров и правила резолва.
- Скилл `model-routing` — внутриагентская маршрутизация по тирам на этапе авторинга.
- Скилл `agent-authoring` — однострочное правило: агенты объявляют `model_tier:`, а не сырые `model:`.
