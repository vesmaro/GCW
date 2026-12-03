"""Marker-bounded block writes (design §4.2).

AGENTS.md cannot be rename-swapped wholesale — the owner zone around the
block belongs to the user (install_zcode.py:857-896 precedent: keep the
foreign content, replace ours; identical block = no-op without a write).

Mechanics: read the file -> reject a symlink target -> assemble the new
content (block replaced, owner zone preserved) -> write a temp file NEXT
to the target (same dir, O_EXCL|O_NOFOLLOW) -> fsync -> os.replace ->
fsync the dir. Not atomic against a parallel human editor, but atomic
against a crash: the file is either wholly old or wholly new afterwards.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from installer.atomic import fsync_dir
from installer.errors import TARGET_SYMLINK, RefusedError


def write_marked_block(
    target: Path,
    block: str,
    *,
    marker_begin: str,
    marker_end: str,
) -> bool:
    """Replace the marker-bounded block; preserve everything around it.

    Returns True when the file changed. An existing file without markers
    gets the block appended; an empty/absent file becomes just the block
    (no leading blank lines). Identical content = no-op (no churn).
    """
    if target.is_symlink():
        raise RefusedError(
            TARGET_SYMLINK, f"marked-block target {target} is a symlink — REFUSED"
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    old = target.read_text(encoding="utf-8") if target.exists() else None
    if old is not None and old.strip():
        if marker_begin in old and marker_end in old:
            new = re.sub(
                re.escape(marker_begin) + r".*?" + re.escape(marker_end),
                lambda _: block,
                old,
                flags=re.DOTALL,
            )
        else:
            new = old.rstrip() + "\n\n" + block + "\n"
    else:
        new = block.rstrip("\n") + "\n"
    if new == old:
        return False
    write_marked_block_bytes(target, new.encode("utf-8"))
    return True


def write_marked_block_bytes(target: Path, data: bytes) -> None:
    """Atomic single-file write with the §4.2 discipline."""
    tmp = target.parent / f".{target.name}.gcw-mb-{os.getpid()}-{os.urandom(3).hex()}"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, target)
    except BaseException:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise
    fsync_dir(target.parent)


def strip_marked_block(
    target: Path,
    *,
    marker_begin: str,
    marker_end: str,
) -> bool:
    """Remove only the marker-bounded block; keep the owner zone."""
    if not target.exists() or target.is_symlink():
        return False
    text = target.read_text(encoding="utf-8")
    if marker_begin not in text:
        return False
    new = re.sub(
        re.escape(marker_begin) + r".*?" + re.escape(marker_end) + r"\n*",
        "",
        text,
        flags=re.DOTALL,
    ).lstrip("\n")
    if new.strip():
        write_marked_block_bytes(target, new.encode("utf-8"))
    else:
        target.unlink()
    return True
