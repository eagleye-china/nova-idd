"""变更集：本次提交 / 这个 PR 到底动了哪些文件。

两种入口：

* :meth:`Changeset.from_git` —— 真仓库（``--staged`` 或 ``--range a...b``）
* :meth:`Changeset.from_pairs` —— 测试与外部工具直接喂 ``[(状态, 路径), ...]``

git 输出统一用 ``-z``（NUL 分隔）解析。默认的 ``--name-status`` 会对非 ASCII
路径加引号并做八进制转义（``core.quotepath``），中文文件名会被解成
``"docs/\\346\\204\\217..."`` 这种鬼东西，然后所有 covers 都匹配不上。
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .errors import NovaIddConfigError, NovaIddGitError


@dataclass(frozen=True)
class Change:
    """一次文件变更。``status`` 为 git 的 A/M/D/R/C 前缀（R100 之类保留原样）。"""

    status: str
    path: str
    old_path: str | None = None

    @property
    def is_new(self) -> bool:
        return self.status.startswith("A") or self.status.startswith("C")

    @property
    def is_deleted(self) -> bool:
        return self.status.startswith("D")

    @property
    def kind(self) -> str:
        return self.status[:1]


@dataclass
class Changeset:
    """一次判定的输入。"""

    changes: list[Change] = field(default_factory=list)

    @property
    def paths(self) -> list[str]:
        return [c.path for c in self.changes if not c.is_deleted]

    def code(self, exempt_prefixes: tuple[str, ...] = ()) -> list[Change]:
        """筛出「代码文件」：后缀在白名单内，且不在豁免目录下。"""
        from .astscan import CODE_SUFFIXES

        out = []
        for c in self.changes:
            if c.is_deleted:
                continue
            if Path(c.path).suffix.lower() not in CODE_SUFFIXES:
                continue
            if any(c.path.startswith(p) for p in exempt_prefixes):
                continue
            out.append(c)
        return out

    def intents(self, intents_dir: str = "docs/intent") -> list[Change]:
        """筛出意图文档变更（``docs/intent/INT-*.md``）。"""
        prefix = intents_dir.rstrip("/") + "/"
        return [
            c
            for c in self.changes
            if c.path.startswith(prefix)
            and Path(c.path).name.startswith("INT-")
            and c.path.endswith(".md")
            and not c.is_deleted
        ]

    @classmethod
    def from_pairs(cls, pairs: list[tuple[str, str]]) -> Changeset:
        return cls([Change(status=s, path=p) for s, p in pairs])

    @classmethod
    def from_git(
        cls,
        git: Git,
        *,
        staged: bool = False,
        range_: str | None = None,
    ) -> Changeset:
        if staged and range_:
            raise NovaIddConfigError("--staged 与 --range 不能同时使用")
        if staged:
            args = ["diff", "--cached", "--name-status", "-z", "--find-renames"]
        elif range_:
            args = ["diff", "--name-status", "-z", "--find-renames", range_]
        else:
            args = ["diff", "--name-status", "-z", "--find-renames", "HEAD"]
        return cls(_parse_name_status(git.run_raw(*args)))


def _parse_name_status(raw: bytes) -> list[Change]:
    fields = raw.decode("utf-8", errors="replace").split("\0")
    changes: list[Change] = []
    i = 0
    while i < len(fields):
        status = fields[i].strip()
        if not status:
            i += 1
            continue
        if status[0] in ("R", "C"):
            if i + 2 >= len(fields):
                break
            changes.append(Change(status=status, path=fields[i + 2], old_path=fields[i + 1]))
            i += 3
            continue
        if i + 1 >= len(fields):
            break
        changes.append(Change(status=status, path=fields[i + 1]))
        i += 2
    return changes


class Git:
    """对 git 的最小封装。所有失败都翻译成 :class:`NovaIddGitError`（退出码 2）。"""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self._available: bool | None = None

    # -- 底层 -------------------------------------------------------------
    def run_raw(self, *args: str) -> bytes:
        cmd = ["git", "-C", str(self.root), *args]
        try:
            proc = subprocess.run(cmd, capture_output=True, check=False)
        except OSError as exc:  # pragma: no cover - git 未安装
            raise NovaIddGitError(f"无法执行 git：{exc}") from exc
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()
            raise NovaIddGitError(f"git {' '.join(args)} 失败：{err}")
        return proc.stdout

    def run(self, *args: str) -> str:
        return self.run_raw(*args).decode("utf-8", errors="replace")

    # -- 能力探测 ---------------------------------------------------------
    @property
    def available(self) -> bool:
        if self._available is None:
            try:
                self.run("rev-parse", "--git-dir")
                self._available = True
            except NovaIddGitError:
                self._available = False
        return self._available

    def has_head(self) -> bool:
        """仓库是否有任何提交（``git init`` 后未 commit 时为 False）。"""
        try:
            self.run("rev-parse", "--verify", "HEAD")
        except NovaIddGitError:
            return False
        return True

    def user_email(self) -> str:
        try:
            return self.run("config", "user.email").strip()
        except NovaIddGitError:  # pragma: no cover
            return ""

    # -- 供门禁使用 -------------------------------------------------------
    def diff_u0(self, base: str, path: str) -> str:
        return self.run("diff", "-U0", "--no-color", base, "--", path)

    def show(self, ref: str, path: str) -> str:
        try:
            return self.run("show", f"{ref}:{path}")
        except NovaIddGitError:
            return ""

    def commit_exists(self, sha: str) -> bool:
        try:
            self.run("cat-file", "-e", f"{sha}^{{commit}}")
        except NovaIddGitError:
            return False
        return True

    def commit_touches(self, sha: str, path: str) -> bool:
        try:
            out = self.run("show", "--name-only", "--format=", sha, "--", path)
        except NovaIddGitError:
            return False
        return bool(out.strip())

    def commit_files(self, sha: str) -> list[str]:
        """该 commit 触及的全部文件（posix 相对路径）。"""
        try:
            out = self.run("show", "--name-only", "--format=", "--no-renames", sha)
        except NovaIddGitError:
            return []
        return [line.strip() for line in out.splitlines() if line.strip()]

    def ls_files(self) -> list[str]:
        out = self.run("ls-files", "-z")
        return [p for p in out.split("\0") if p]


__all__ = ["Change", "Changeset", "Git"]
