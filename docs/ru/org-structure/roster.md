# Ростер исполнителей

[English](../../en/org-structure/roster.md) | **Русский**

Раздел: [Организация агентов](../org-structure.md) · [Группы](groups.md) ·
[Ответственность за качество](quality.md) · [Триггеры роста](triggers.md)

Отдел engineering укомплектован десятью языковыми исполнителями и одним
общим кросс-стековым интегратором. Это исполнительские места под
существующими ролями групп (CR-088), а не новые роли ростера — ростер
user-invocable сеньоров не изменился и перечислен в [индексе
агентов](../agents/README.md) и скилле
[`gcw-team-directory`](../../../skills/gcw-team-directory/SKILL.md).

## Единый контракт воркера

Каждый языковой исполнитель-лист несёт один и тот же контракт frontmatter;
различается только языковой блок тела:

| Свойство | Значение | Смысл |
|---|---|---|
| `user-invocable` | `false` | Не точка входа пользователя; брифы приходят от руководителя группы |
| `tier` | `2` | Уровень воркера |
| `model_tier` | `strong-coding` | Кодинг-цепочка моделей |
| `tool_profile` | `implementer-backend` | Нет гранта `agent` — листья не делегируют (механический анти-релей) |
| Сессионные уровни | только L3 | Внутрипроцессный субагент; не носитель, без мандата подписанта |
| Обязанности | verify, freshness, memory | Каждая обязанность разрешается в гранты профиля (тест исполнимости) |

Диспетчеризация — `runSubagent` от руководителя группы или board-claim
(CR-064) для межсессионного назначения — никогда A2A, и a2a-карт у листьев
нет. Маршрут наверх идёт только к руководителю группы, никогда напрямую к
Tech Lead. Перед передачей каждый лист выполняет процедуру
[`dev-self-check`](../../../skills/dev-self-check/SKILL.md) и выпускает
пакет `self-check: v1` ([цепочка качества](quality.md)).

## Десять языковых листьев

| Агент | Язык / стек | Группа | Руководитель группы |
|---|---|---|---|
| `python-developer` | Python | backend | Senior System Engineer |
| `go-developer` | Go | backend | Senior System Engineer |
| `rust-developer` | Rust (embedded-ветка в теле) | backend | Senior System Engineer |
| `java-developer` | Java (Android-legacy; тег заимствования `android`) | backend | Senior System Engineer |
| `csharp-developer` | C# / .NET | backend | Senior System Engineer |
| `c-developer` | C | systems | Senior System Engineer |
| `cpp-developer` | C++ | systems | Senior System Engineer |
| `ts-developer` | TypeScript (тег заимствования `backend-non-UI`) | frontend | Senior Frontend Developer |
| `kotlin-developer` | Kotlin / Android | mobile | Senior Frontend Developer (interim) |
| `swift-developer` | Swift / iOS | mobile | Senior Frontend Developer (interim) |

Тела живут в `agents/<lang>-developer.agent.md` с зеркалами-носителями в
плагины владеющих департаментов (`gcw-engineering`, `gcw-frontend`). Каждое
тело — EXTRA-эксперт целевого языка: экосистема, идиомы, инструментарий,
актуальные релизы; плюс кросс-языковая грамотность на стыках стеков и
владение вспомогательными языками (json/yaml/xml/toml/html/css/sql/markdown),
единым источником живущее в `dev-self-check`. Владение фреймворками — в
границах карты ([группы — обязанность по фреймворкам](groups.md)).

## Общий fullstack-integrator

Один общий кросс-стековый интегратор — не по одному на группу (три
почти идентичных тела всё равно схлопнулись бы под `roster_collapse`):

- **Пост:** общее место уровня отдела, `group_label: shared (inter-group
  seams)`, плагин `gcw-engineering`; лист на `implementer-backend`.
- **Работа:** склейка стыков между группами. Задачи приходят ТОЛЬКО от
  руководителя группы стыка — чужие поверхности идут через руководителя
  той группы или board-claim.
- **Никогда не подписант:** `signer: false` в машиноисточнике; join-проверка
  пакета механически отказывает подписи от этого id. Он сдаёт собственный
  пакет доказательств без строки `leader-sign:`; стык подписывается по
  поверхности ([качество — формула склейки](quality.md)).
- **Без диспетчеризации:** канон анти-релея действует без изменений.
- **Без `browser`:** визуальная приёмка остаётся личным гейтом
  руководителя Frontend; потребность в браузере открывает триггер нового
  профиля в форме `implementer-lead`.

## Рост ростера — ADDITION TEMPLATE

Ростер ограничен спросом, а не модой; спекулятивный ростер на 20 агентов
отклонён и зафиксирован. Новый языковой исполнитель появляется только при
реальном спросе в ратифицированном charter/roadmap, через ADDITION TEMPLATE
(один PR, merge-lock CR-026):

1. Имя `gcw-<lang>-developer`; скопировать существующее тело исполнителя и
   заменить ТОЛЬКО языковой блок (проверяемые утверждения о toolchain).
2. Зарегистрировать роль в `org-structure.yaml`; запустить
   `scripts/gen_org_mapping.py`.
3. Добавить тело в плагин владеющего департамента (`agents/` +
   `plugin.json`).
4. Выполнить `make sync-shared-skills` / `docs-regen` / installer lock;
   поднять счётчики-ратчеты; добавить строку в team-directory.

За шаблоном ждут: **php** (первый кандидат — возвращение в топ-10 TIOBE
при большой установленной базе), **ruby**, **dart** (при заказе на
Flutter), **scala** (ниша). **Zig** остаётся в списке наблюдения — список
наблюдения не есть ростер. Обратное движение тоже механическое: язык
ростера с нулём принятых срезов за две последовательные волны уходит в
спящие (`dormant_language_collapse`, [триггеры](triggers.md)).