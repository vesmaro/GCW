# Тулсеты GCW

GCW поставляет workspace-файл тулсетов
[`.github/gcw.toolsets.jsonc`](../../.github/gcw.toolsets.jsonc), который
VS Code Chat автоматически подхватывает при открытии репозитория. В нём
объявлены семь именованных тулсетов — по одному на каждый `gcw-*` плагин —
чтобы агенты декларировали *какого рода работу* они выполняют, вместо
перечисления отдельных tool ID.

## Тулсеты

| Тулсет | Плагин | Назначение | | ------------------------ | ------------------- | ----------------------------------------------------------- | | `gcw-executor-tools`|`gcw-executor`| исследование + правки + запуск + наблюдение | |`gcw-research-tools`|`gcw-research`| read-only исследование: workspace + web | |`gcw-code-review-tools`|`gcw-code-review`| статический и динамический ревью, diff и тесты | |`gcw-vesma-tools`|`gcw-vesma`| курация памяти: чтение контекста, запись memory-файлов | |`gcw-docs-tools`|`gcw-docs`| написание документации со ссылками во внешний мир | |`gcw-troubleshoot-tools`|`gcw-troubleshoot`| диагностика: гипотезы, воспроизведение, observability | |`gcw-session-tools`|`gcw-session` | непрерывность сессий: чекпоинты, handoff-контекст, восстановление состояния |

## Легаси-алиасы во frontmatter

Существующие `.agent.md`используют во`tools:` абстрактные имена категорий.
Эти имена — не VS Code tool ID, но таблица ниже показывает, к каким встроенным
инструментам они концептуально соответствуют:

| Алиас | VS Code tool IDs | | ---------- | ---------------------------------------------------------------------- | | `search`|`codebase`,`usages`,`searchResults`,`findTestFiles`| |`file`|`editFiles`| |`terminal`|`runCommands`,`runTasks`,`terminalLastCommand`| |`web`|`fetch`,`openSimpleBrowser`,`githubRepo`| |`fetch`|`fetch`| |`git`|`changes`| |`agent` | (вызов sub-агентов — обрабатывается VS Code автоматически в agent mode) |

## Использование

В файле агента можно сослаться на тулсет напрямую:

```yaml

---
name: my-agent

## tools: ['gcw-executor-tools']

```

Или собрать набор из категорий и встроенных ID:

```yaml

tools: ['codebase', 'editFiles', 'runCommands']

```
