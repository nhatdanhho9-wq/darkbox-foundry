"""Three-way file merge shared by SSH round downloads and Docker OAuth promotion."""
from __future__ import annotations

import os
import pathlib
import shutil
import stat
import tempfile
from typing import Callable, List, Mapping, Set, Tuple


class MergeConflict(ValueError):
    def __init__(self, name: str, reason: str = "Merge blocked by concurrent local changes"):
        self.name = name
        super().__init__(f"{reason}: {name}")


def _atomic_copy(source: pathlib.Path, target: pathlib.Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as output:
        temp = pathlib.Path(output.name)
    try:
        # SSH normalizes modes and a root-launched container uses a writable
        # scratch copy. Never publish those wider permissions over a private file.
        shutil.copyfile(source, temp)
        mode = source.stat().st_mode & 0o777
        if os.name == "posix" and target.is_file():
            prior = target.lstat().st_mode
            mode = (prior & 0o666) | (mode & 0o111)
        temp.chmod(mode)
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


def _same_round_file(before: tuple | str, after: tuple) -> bool:
    # The SSH tar transport normalizes non-executable permissions. Ignore those
    # changes so a 0600 host file does not look like an edit on every download.
    if not before and not after:
        return True
    if not before or not after:
        return False
    if isinstance(before, str):  # Legacy OAuth callers supplied only the digest.
        return isinstance(after[0], int) and before == after[1]
    if before[0] in ("symlink", "external_hardlink") or after[0] in ("symlink", "external_hardlink"):
        return before == after
    if before[:2] != after[:2]:
        return False
    return len(before) < 3 or len(after) < 3 or bool(before[2] & 0o111) == bool(after[2] & 0o111)


def _dir_only_contains_deletes(workspace: pathlib.Path, target: pathlib.Path, delete_set: Set[str]) -> bool:
    """Return True only when `target` is a non-empty directory whose descendants are all scheduled deletes."""
    found_file = False
    for dp, dirs, files in os.walk(target, followlinks=False):
        dp_path = pathlib.Path(dp)
        if dp_path.is_symlink():
            return False
        if not dirs and not files:
            return False
        for d in dirs:
            if (dp_path / d).is_symlink():
                return False
        for fname in files:
            fp = dp_path / fname
            if fp.is_symlink():
                return False
            try:
                if not stat.S_ISREG(fp.lstat().st_mode):
                    return False
            except OSError:
                return False
            rel = fp.relative_to(workspace).as_posix()
            if rel not in delete_set:
                return False
            found_file = True
    return found_file


def _prune_empty_dir_tree(target: pathlib.Path) -> None:
    """Remove a directory tree bottom-up using only `rmdir`, failing if anything unexpected remains."""
    for dp, _dirs, _files in os.walk(target, topdown=False, followlinks=False):
        pathlib.Path(dp).rmdir()


def _preflight_workspace_merge(
    workspace: pathlib.Path,
    baseline: Mapping[str, tuple | str],
    current: Mapping[str, tuple],
    remote_snap: Mapping[str, tuple],
    *, skip_parts: Callable = lambda parts: False, normalized_modes: bool = False,
) -> Tuple[List[str], List[str], List[str]]:
    """Compute `(to_write, to_delete, dirs_to_prune)` via 3-way merge before mutating any local path."""
    ws_root = workspace.resolve()
    to_write: List[str] = []
    to_delete: List[str] = []
    dirs_to_prune: List[str] = []

    all_names = sorted(set(baseline) | set(current) | set(remote_snap))
    for name in all_names:
        rel = pathlib.PurePosixPath(name)
        if not rel.parts or rel.is_absolute() or ".." in rel.parts or skip_parts(rel.parts):
            continue
        original = baseline.get(name, ())
        local = current.get(name, ())
        guest = remote_snap.get(name, ())

        # `upload_round` never transfers symlinks or uncontained hard links; absence on guest is not a deletion.
        if original and original[0] in ("symlink", "external_hardlink"):
            if not guest:
                continue
            reason = "Refusing to follow a local symlink" if original[0] == "symlink" else "Refusing to overwrite an external hard link"
            raise MergeConflict(name, reason)

        # Guest left this path unchanged -> keep whatever host currently has (edits, deletes, new files).
        if _same_round_file(original, guest):
            continue
        # Both host and guest converged on identical content & exec bit (or both deleted) -> no-op.
        if _same_round_file(local, guest):
            continue
        # Guest changed this path AND host also diverged from baseline (including concurrent creation).
        if local != original and not (
            (normalized_modes or isinstance(original, str) or len(original) == 2)
            and _same_round_file(original, local)
        ):
            raise MergeConflict(name)

        if guest:
            to_write.append(name)
        else:
            to_delete.append(name)

    delete_set = set(to_delete)
    # Validate every destination, ancestor, and symlink boundary BEFORE the first local write/unlink.
    for name in to_write:
        rel = pathlib.PurePosixPath(name)
        cur_path = workspace
        ancestor_deleted = False
        for idx in range(len(rel.parts) - 1):
            cur_path = cur_path / rel.parts[idx]
            anc_rel = pathlib.PurePosixPath(*rel.parts[:idx + 1]).as_posix()
            if cur_path.is_symlink():
                raise MergeConflict(name, "Refusing to follow a local symlink")
            if os.path.lexists(cur_path) and not cur_path.is_dir():
                if anc_rel not in delete_set:
                    raise MergeConflict(anc_rel)
                ancestor_deleted = True
                break
        if ancestor_deleted:
            continue
        target = workspace / name
        if target.is_symlink():
            raise MergeConflict(name, "Refusing to follow a local symlink")
        if target.is_dir():
            if _dir_only_contains_deletes(workspace, target, delete_set):
                dirs_to_prune.append(name)
            else:
                raise MergeConflict(name)
        elif os.path.lexists(target) and not target.is_file():
            raise MergeConflict(name)
        try:
            if target.resolve() != ws_root / name:
                raise MergeConflict(name, "Refusing to follow a local symlink")
        except (OSError, RuntimeError) as exc:
            raise MergeConflict(name, "Refusing to follow a local symlink") from exc

    for name in to_delete:
        rel = pathlib.PurePosixPath(name)
        cur_path = workspace
        for part in rel.parts[:-1]:
            cur_path = cur_path / part
            if cur_path.is_symlink():
                raise MergeConflict(name, "Refusing to follow a local symlink")
        target = workspace / name
        if target.is_symlink():
            raise MergeConflict(name, "Refusing to follow a local symlink")
        if os.path.lexists(target) and not target.is_file():
            raise MergeConflict(name)
        if os.path.lexists(target):
            try:
                if target.resolve() != ws_root / name:
                    raise MergeConflict(name, "Refusing to follow a local symlink")
            except (OSError, RuntimeError) as exc:
                raise MergeConflict(name, "Refusing to follow a local symlink") from exc

    return to_write, to_delete, dirs_to_prune


def apply_workspace_merge(root: pathlib.Path, workspace: pathlib.Path,
                          plan: Tuple[List[str], List[str], List[str]]) -> None:
    to_write, to_delete, dirs_to_prune = plan
    for name in to_delete:
        (workspace / name).unlink(missing_ok=True)
    for name in dirs_to_prune:
        _prune_empty_dir_tree(workspace / name)
    for name in to_write:
        _atomic_copy(root / name, workspace / name)
