# Плагин GCW Docs

Один из plugin bundle в наборе GCW (`gcw-*`), отвечающий за документацию.
Плагин объединяет документационные скиллы и агентов для отдельной установки и обновления независимо от остальных
GCW-плагинов.

Установка (глобально):

```bash

python3 scripts/manage_customizations.py install-plugin gcw-docs --target global

```

Установка в репозиторий (workspace):

```bash

python3 scripts/manage_customizations.py install-plugin gcw-docs --target workspace --workspace-path /path/to/repo

```

Удаление:

```bash

python3 scripts/manage_customizations.py uninstall-plugin gcw-docs --target global

```

Примечания:

- Манифест плагина ссылается на `skills/`и`agents/` в этом репозитории.
- Вспомогательные файлы плагина копируются в `~/.copilot/plugins/gcw-docs/`(глобально) или`.github/plugins/gcw-docs/` (в workspace).
- Prompt-файлы плагина копируются в `~/.copilot/prompts/`(глобально) или`.github/prompts/` (в workspace) и удаляются при uninstall, если принадлежат плагину.
- VS Code автоматически обнаруживает персональные скиллы в `~/.copilot/skills/<name>/`и агентов в`~/.copilot/agents/.agent.md`. Менять`settings.json` для глобальной установки не требуется.
