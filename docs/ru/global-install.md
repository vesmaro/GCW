# Глобальная установка (GCW)

> **GCW**=**G**ithub **C**opilot **W**orkflow

Установка кастомизаций GCW в глобальный профиль VS Code Copilot (`~/.copilot/`).

## Рекомендуемая установка

```bash

cd /path/to/GCW
make install-all
make install-instructions

```

Ставятся skills, agents и глобальные инструкции.

## Гранулярная установка

| Команда | Что ставит | | --- | --- | | `make install-skills`| Все skills | |`make install-agents`| Всех agents | |`make install-instructions`| Глобальные инструкции | |`make install-plugin PLUGIN=gcw-docs`| Один плагин | |`make install-skill SKILL=name`| Один skill | |`make install-agent AGENT=name` | Один agent |

## Куда устанавливается

- Skills: `~/.copilot/skills/`
- Agents: `~/.copilot/agents/`
- Instructions: `~/.copilot/instructions/`
- Prompts: `~/.copilot/prompts/` (из plugin prompts)
- Вспомогательные файлы плагинов: `~/.copilot/plugins/<plugin>/`
- Реестр плагинов: `~/.copilot/installed-plugins/_local/`

## Проверка и просмотр

```bash

make verify
python3 scripts/manage_customizations.py list-installed

```

## Обновление и очистка

```bash

make update
make uninstall-all

```

Полный ручной reset профиля:

```bash

rm -rf ~/.copilot/skills ~/.copilot/agents ~/.copilot/instructions ~/.copilot/prompts ~/.copilot/plugins
~/.copilot/installed-plugins

```
