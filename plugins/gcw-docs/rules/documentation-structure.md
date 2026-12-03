# Rule: documentation-structure

## Purpose

Ensure all documentation files follow a consistent structure and navigation pattern.

## Applies to

- `README.md`,`README.ru.md`
- `docs/*.md`
- Plugin `README.md`,`README.ru.md`

## Requirements

1. **Header**: Every README must start with:
  - Title (H1)

- Language toggle: `**Current** | [Other](path-to-other.md)`

  - Navigation block between `<!-- NAVIGATION: START -->`and`<!-- NAVIGATION: END -->`

1. **Navigation block** must contain:
  - Current-language links only (no mixing EN/RU in the same nav)
  - Related projects if applicable
  - Consistent indentation (3 spaces)

1. **Content sections** (in order):
  - Description
  - Structure / Структура
  - Quick start / Быстрый старт
  - Files / Файлы (optional)
  - Features / Возможности
  - Examples / Примеры
  - Notes / Примечания

1. **Cross-references**:
  - All internal links must be relative
  - No broken links (use `verify` command to check)

## Validation

Run `python3 scripts/manage_customizations.py verify` to check compliance.
