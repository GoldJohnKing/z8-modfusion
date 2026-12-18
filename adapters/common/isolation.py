"""Subprocess environment isolation, bytecode-free imports, and cleanliness checks."""

from __future__ import annotations

import contextlib
import os
import re
import subprocess
import sys
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

_PYTHON_EXE_RE = re.compile(r"python(?:\d+(?:\.\d+)*)?(?:\.exe)?")

_LLVM_BIN_RELPATHS: tuple[str, ...] = (
    "tools/llvm-19.1.7/bin",
    "tools/llvm-18.1.8-noble/usr/lib/llvm-18/bin",
    "tools/llvm-21.1.8-ubuntu/usr/lib/llvm-21/bin",
)

_LLVM_LIB_RELPATHS: tuple[str, ...] = (
    "tools/llvm-libs/usr/lib/x86_64-linux-gnu",
    "tools/llvm-21.1.8-ubuntu/usr/lib/llvm-21/lib",
    "tools/llvm-21.1.8-ubuntu/usr/lib/x86_64-linux-gnu",
    "tools/llvm-18.1.8-noble/usr/lib/llvm-18/lib",
    "tools/llvm-18.1.8-noble/usr/lib/x86_64-linux-gnu",
)


def _prepend_unique(entries: Sequence[str], existing: str) -> str:
    merged: list[str] = []
    seen: set[str] = set()
    for raw in (*entries, *existing.split(os.pathsep)):
        if not raw or raw in seen:
            continue
        seen.add(raw)
        merged.append(raw)
    return os.pathsep.join(merged)


def _is_python_executable(executable: str) -> bool:
    name = Path(executable).name.lower()
    if _PYTHON_EXE_RE.fullmatch(name):
        return True
    try:
        return Path(executable).resolve() == Path(sys.executable).resolve()
    except OSError:
        return False


def _has_dont_write_bytecode_flag(args: Sequence[str]) -> bool:
    """Return True if `-B` appears in Python interpreter options before script/`-c`/`-m`/`--`."""
    for token in args:
        if token in ("--", "-c", "-m") or not token.startswith("-") or token == "-":
            return False
        if token == "-B" or (not token.startswith("--") and "B" in token[1:]):
            return True
    return False


def controlled_env(
    repo_root: Path, extra_env: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Build a deterministic subprocess environment with local LLVM paths and no bytecode."""
    root = Path(repo_root).resolve()
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["LC_ALL"] = "C"
    env["TZ"] = "UTC"
    env["PYTHONHASHSEED"] = "0"

    llvm_bins = [
        str(root / rel) for rel in _LLVM_BIN_RELPATHS if (root / rel).is_dir()
    ]
    env["PATH"] = _prepend_unique(llvm_bins, env.get("PATH", ""))

    llvm_libs = [
        str(root / rel) for rel in _LLVM_LIB_RELPATHS if (root / rel).is_dir()
    ]
    if llvm_libs:
        env["LD_LIBRARY_PATH"] = _prepend_unique(
            llvm_libs, env.get("LD_LIBRARY_PATH", "")
        )

    if extra_env:
        env.update(extra_env)
    return env


def run_isolated_tool(
    cmd: Sequence[str],
    *,
    repo_root: Path,
    cwd: Path,
    work_dir: Path | None = None,
    extra_env: Mapping[str, str] | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """Run an external/upstream tool in a deterministic, bytecode-free environment."""
    if not cmd:
        raise ValueError("cmd must be non-empty")

    final_cmd = [str(part) for part in cmd]
    if _is_python_executable(final_cmd[0]) and not _has_dont_write_bytecode_flag(
        final_cmd[1:]
    ):
        final_cmd.insert(1, "-B")

    if work_dir is not None:
        Path(work_dir).mkdir(parents=True, exist_ok=True)

    env = controlled_env(repo_root, extra_env=extra_env)
    proc = subprocess.run(
        final_cmd,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    if check and proc.returncode != 0:
        raise subprocess.CalledProcessError(
            proc.returncode, final_cmd, output=proc.stdout, stderr=proc.stderr
        )
    return proc


@contextlib.contextmanager
def no_bytecode_import(path: Path) -> Iterator[Path]:
    """Temporarily add `path` to `sys.path` with `sys.dont_write_bytecode = True`."""
    target_path = Path(path).resolve()
    target = str(target_path)
    prev_dont_write = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    inserted = False
    if target not in sys.path:
        sys.path.insert(0, target)
        inserted = True
    try:
        yield target_path
    finally:
        sys.dont_write_bytecode = prev_dont_write
        if inserted:
            if sys.path and sys.path[0] == target:
                sys.path.pop(0)
            elif target in sys.path:
                sys.path.remove(target)


def assert_dir_unpolluted(repo_dir: Path) -> None:
    """Assert `repo_dir` has no `__pycache__`/`*.pyc` artifacts and clean `git status`."""
    target = Path(repo_dir).resolve()
    if not target.is_dir():
        raise FileNotFoundError(f"directory not found: {target}")

    violations: list[str] = []
    for dirpath, dirnames, filenames in os.walk(target):
        dirnames[:] = sorted(d for d in dirnames if d != ".git")
        rel_dir = Path(dirpath).relative_to(target)
        kept_dirs: list[str] = []
        for dirname in dirnames:
            if dirname == "__pycache__":
                rel = (rel_dir / dirname).as_posix() if str(rel_dir) != "." else dirname
                violations.append(f"bytecode directory: {rel}/")
            else:
                kept_dirs.append(dirname)
        dirnames[:] = kept_dirs
        for fname in sorted(filenames):
            if fname.endswith((".pyc", ".pyo")):
                rel = (rel_dir / fname).as_posix() if str(rel_dir) != "." else fname
                violations.append(f"bytecode file: {rel}")

    git_env = {
        key: os.environ[key]
        for key in ("PATH", "HOME", "USER", "LOGNAME", "TMPDIR")
        if key in os.environ
    }
    git_env.update({"LC_ALL": "C", "TZ": "UTC", "GIT_TERMINAL_PROMPT": "0"})

    top_proc = subprocess.run(
        ["git", "-C", str(target), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        env=git_env,
        check=False,
    )
    if top_proc.returncode != 0:
        err = top_proc.stderr.strip() or top_proc.stdout.strip() or "git rev-parse failed"
        violations.append(f"not a git repository: {err}")
    else:
        toplevel = Path(top_proc.stdout.strip()).resolve()
        if toplevel != target:
            violations.append(
                f"git toplevel mismatch: {toplevel} != {target}"
            )
        else:
            st_proc = subprocess.run(
                ["git", "-C", str(target), "status", "--porcelain", "--untracked-files=all"],
                capture_output=True,
                text=True,
                env=git_env,
                check=False,
            )
            if st_proc.returncode != 0:
                err = st_proc.stderr.strip() or st_proc.stdout.strip() or "git status failed"
                violations.append(f"git status failed: {err}")
            else:
                dirty = [line.rstrip() for line in st_proc.stdout.splitlines() if line.strip()]
                for entry in dirty:
                    violations.append(f"git dirty: {entry}")

    if violations:
        details = "; ".join(violations[:10])
        raise AssertionError(f"directory {target} is polluted: {details}")
