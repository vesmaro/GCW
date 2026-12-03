"""Source channels (design §2.1): git@<sha> default, release@<tag> = Ф3.

The resolved plan is pinned to a channel:

- ``git`` (default, the dev channel): bytes come from the local source
  tree; ``repo_sha`` records HEAD at resolve time. An explicit
  ``git@<sha>`` pin (used by rollback) fetches bytes from the repo
  history at that commit — the Ф2-interim byte source, now the FALLBACK
  for pre-manifest epochs (schemas/digest-manifest-v1.md §7).
- ``release@<tag>`` (Ф3): bytes come from the release object's zip,
  digest-verified against ``<tag>.digest-manifest.json`` (the frozen
  GWS proposal; spec §4). Parsing the channel here does NOT fetch —
  the fetch/verify/unpack/match contour lives in installer.release;
  resolve() refuses a release channel over an index whose
  ``source_epoch`` is not exactly that release's staging tree.

Unknown channel text is a hard error, never a silent fallback to git.
"""

from __future__ import annotations

from dataclasses import dataclass

from installer.errors import InstallerError

# Local code for malformed channel input (not a spec §6.4 code — channels
# are a design §2.1 concept); spelling follows the runtime-code style.
SPEC_FIELD_CHANNEL = "CHANNEL-FORMAT"


@dataclass(frozen=True)
class Channel:
    """A resolved source channel (design §2.1)."""

    kind: str  # "git" | "release"
    pin: str = ""  # commit sha for git@<sha>; tag for release@<tag>; "" = current tree

    @property
    def spec(self) -> str:
        if self.kind == "git":
            return "git" if not self.pin else f"git@{self.pin}"
        return f"release@{self.pin}"


GIT_CHANNEL = Channel(kind="git")


def parse_channel(spec: str | None) -> Channel:
    """Parse a channel argument; release@ parses (Ф3), unknown refuses.

    The release channel's REAL gates live in the fetch/verify contour
    (installer.release): a parsed release@ is a request, not a promise —
    the plan only ever rides digest-verified release bytes."""
    if spec is None or spec == "" or spec == "git":
        return GIT_CHANNEL
    if spec.startswith("git@"):
        pin = spec[len("git@"):]
        if not pin:
            raise InstallerError(SPEC_FIELD_CHANNEL, "empty git pin (want git@<sha>)")
        return Channel(kind="git", pin=pin)
    if spec.startswith("release@"):
        tag = spec[len("release@"):]
        if not tag:
            raise InstallerError(SPEC_FIELD_CHANNEL, "empty release tag (want release@<tag>)")
        return Channel(kind="release", pin=tag)
    raise InstallerError(
        SPEC_FIELD_CHANNEL,
        f"unknown channel {spec!r} (want git, git@<sha>, or release@<tag>)",
    )
