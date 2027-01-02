"""Copy a hard-linked inode only when every name was collected by the caller.

Scratch, the Docker verifier stage, and enclave profile staging share this
decision. A name outside the walk, or inside a directory the walk skipped,
means the bytes stay off the copy. Groups that pass are independent files,
never the host inode.
"""
from __future__ import annotations

import os
import shutil
import stat
from pathlib import Path
from typing import Callable, Dict, Iterator, Optional, Sequence, Tuple

Item = Tuple[Path, Path, os.stat_result]


def raise_walk_error(error: OSError) -> None:
    """Stop staging instead of treating an unreadable subtree as empty."""
    raise error


def is_hardlink_group_contained(group: Sequence[Item]) -> bool:
    """Return True only when every link to this inode was collected in ``group``."""
    return bool(group) and all(st.st_nlink == len(group) for _, _, st in group)


def iter_contained_hardlink_items(
    groups: Dict[tuple, Sequence[Item]],
    *,
    strict: bool = False,
) -> Iterator[Item]:
    """Yield validated ``(src, dst, current_stat)`` entries for contained hard-link groups.

    When ``strict=False`` (default), groups with names outside the walk are omitted.
    When ``strict=True``, any uncontained group raises ``OSError`` fail-closed.
    Re-stats each entry before yielding so mid-staging hard-link mutations raise ``OSError``.
    """
    for group in groups.values():
        if not group:
            continue
        if not is_hardlink_group_contained(group):
            if strict:
                raise OSError("Workspace contains uncontained hard links")
            continue
        for src, dst, st in group:
            current = src.lstat()
            if (
                not os.path.samestat(st, current)
                or current.st_nlink != len(group)
                or not stat.S_ISREG(current.st_mode)
            ):
                raise OSError("Hard links changed during staging")
            yield src, dst, current


def copy_contained_hardlink_groups(
    groups: Dict[tuple, Sequence[Item]],
    *,
    after_copy: Optional[Callable[[Path, os.stat_result], None]] = None,
    strict: bool = False,
) -> None:
    """Copy each fully contained group. Omit (or reject if strict) a group whose link count is higher.

    Re-stat before each copy. A changed inode or link count raises ``OSError``
    and leaves the rest of that group uncopied.
    """
    for src, dst, current in iter_contained_hardlink_items(groups, strict=strict):
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst, follow_symlinks=False)
        if after_copy is not None:
            after_copy(dst, current)
