# A2A Routing Protocol — GCW Implementation

> **Version**: 0.6.0 (RFC draft)
> **Status**: Draft — pending RFC-0001 review
> **Owner**: GCW Agent Architect + GCW SRE/DevOps (joint)
> **Last updated**: 2026-06-15

## Что это

**A2A (Agent-to-Agent) routing protocol** в GCW — это механизм, при котором senior-агенты
**сами** решают, кому передать управление, и делают это **без полной передачи контекста**.
Вместо «ping-pong с копией всего чата» используется **короткая метка** (target + reason),
которую парсит наш MCP-сервер `gcw-orchestrator` и инициирует переключение.

## Зачем

| Проблема | Решение |
|---|---|
| Полная передача чата между агентами = 5-15к токенов overhead на шаг | Метка + reason = 200-400 токенов |
| Пользователь должен нажимать кнопку на каждом шаге | Агент сам решает и дёргает MCP-тулзу |
| Senior A не может позвать senior B в одном ответе | Через MCP-тулзу `send_a2a` это делается за один round-trip |
| Цепочки >2 шагов ведут к зацикливанию | Loop-контроллер в MCP (depth ≤ 3) |
| Нет трассировки «кто кого вызвал и зачем» | A2A-сообщения персистятся в Vesma |

## Содержимое этой директории

| Файл | Назначение |
|---|---|
| [README.md](README.md) | Этот файл — введение |
| [architecture.md](architecture.md) | 4-слойная архитектура (Mermaid), сценарии end-to-end |
| [protocol-spec.md](protocol-spec.md) | Формальная спека протокола: A2A-message, Agent Card, routing |
| [integration-guide.md](integration-guide.md) | Как подключить нового senior'а (3 шага) |
| [vesma-requirements.md](vesma-requirements.md) | Контракт на 5 endpoint'ов для Vesma |
| [TASKS.md](TASKS.md) | Список задач с привязкой к senior'ам |
| [schemas/agent-card.schema.json](schemas/agent-card.schema.json) | JSON Schema для Agent Card |
| [schemas/a2a-message.schema.json](schemas/a2a-message.schema.json) | JSON Schema для A2A-сообщения |

## Смежные документы

- [RFC-0001: A2A Routing Protocol](../rfcs/0001-a2a-routing.md) — основной RFC с обоснованием
- [routing-protocol.md (en)](../en/routing-protocol.md) — общий протокол маршрутизации (обновлён)
- [routing-protocol.md (ru)](../ru/routing-protocol.md) — общий протокол маршрутизации (обновлён)
- [model-tiers.md (en)](../en/model-tiers.md) — какие ярусы моделей используются

## Что НЕ входит в scope A2A v0.6.0

- ❌ **MCP-сервер `gcw-orchestrator`** — это код, отдаётся в реализацию SRE/DevOps
- ❌ **Universal A2A repo** (отдельный репозиторий) — это решение уровня владельца проекта
- ❌ **Vesma как сервис** — это отдельный проект, тут только требования к нему
- ❌ **Замена `runSubagent`** в оркестраторах — это внутренний механизм, не трогаем

## TL;DR

```text
senior A решает "не моё" → ставит в ответе <a2a:target>X</a2a:target>
                        → вызывает mcp__gcw-orchestrator__send_a2a(target, reason)
                        → MCP парсит, проверяет loop/budget
                        → пишет A2A-сообщение в Vesma
                        → VS Code переключает на senior X
                        → senior X получает ~200 токенов контекста (не 5-15к)
                        → senior X отвечает
                        → цепочка продолжается
```

**Стоимость 1 шага маршрутизации**: 200 токенов + 50-200 мс latency.
**Стоимость возврата к пользователю**: тот же ответ senior'а, что и без A2A.

## Лицензия и наследование

Эта спека — **наша реализация** universal A2A-схемы. Когда появится
`universal-a2a-protocol` репозиторий, наши схемы мигрируют туда как
`gcw/0.6.0` snapshot. До тех пор схемы живут в `docs/a2a/schemas/`.
