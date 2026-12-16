"""config_shield rule set. Every module exposes ``run(ctx) -> list[Finding]``;
the engine applies them in registration order. Order matters only for
readability — rules never depend on each other's findings."""
from . import structure, profiles, frontmatter, mcp, injection, directives, secrets

RULES = [
    structure.run,
    profiles.run,
    frontmatter.run,
    mcp.run,
    injection.run,
    directives.run,
    secrets.run,
]
