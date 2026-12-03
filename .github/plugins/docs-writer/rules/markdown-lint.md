# Rule: markdown-lint

## Purpose

Ensure all Markdown files follow consistent formatting and style.

## Applies to

- All `*.md` files in the repository

## Requirements

1. **Frontmatter**: SKILL.md and .agent.md files must have YAML frontmatter delimited by `---`.
2. **Headings**: Use ATX style (`#`), no Setext (`===`,`---`).
3. **Lists**: Use `-`for unordered lists,`1.` for ordered.
4. **Code blocks**: Use fenced blocks with language tags:

   ````markdown

   ```bash

   echo hello

   ```

   ````

1. **Links**: Use relative paths for internal links, absolute URLs for external.
2. **Line length**: Soft wrap at 100 characters (not enforced, but preferred).
3. **Trailing whitespace**: Remove trailing spaces at end of lines.
4. **EOF**: Files must end with a single newline.

## Prohibited

- HTML align attributes (use Markdown links with bold for language toggle instead)
- Mixed languages in the same navigation block
- Duplicate section names

## Validation

Run `python3 scripts/manage_customizations.py verify` to check compliance.
