"""判定结果：Issue / Report / 退出码。

``Report.exit_code`` 是 CLI 的唯一出口口径，避免各子命令各算一遍：

* 有 ``fatal``（门禁自身无法工作：解析失败、git 不可用）→ 2
* 有 ``error``（合规拦截）→ 1
* 否则 0

``to_dict()`` 的字段是**对外契约**（CI 按字段名取值），只能增不能改。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

ERROR = "error"
WARNING = "warning"


@dataclass(frozen=True)
class Issue:
    """一条判定结果。

    ``rule`` 为规则编号（R1a / R2b / R4c …），``code`` 为稳定的机器码
    （``UNCOVERED`` / ``CONTRACT_ADDED`` …）。两者都进 JSON，都不许随手改。
    """

    rule: str
    severity: str
    code: str
    path: str
    message: str

    @property
    def is_error(self) -> bool:
        return self.severity == ERROR

    def to_dict(self) -> dict[str, str]:
        return {
            "rule": self.rule,
            "severity": self.severity,
            "code": self.code,
            "path": self.path,
            "message": self.message,
        }

    def __str__(self) -> str:
        return f"[{self.severity[0].upper()}] {self.rule} {self.code} {self.path}: {self.message}"


@dataclass
class Report:
    """一次判定的完整结果。"""

    issues: list[Issue] = field(default_factory=list)
    stats: dict[str, Any] = field(default_factory=dict)
    changed: dict[str, list[str]] = field(default_factory=dict)
    root: str = "."
    fatal: bool = False

    def add(self, issue: Issue) -> None:
        self.issues.append(issue)

    def error(self, rule: str, code: str, path: str, message: str) -> None:
        self.add(Issue(rule, ERROR, code, path, message))

    def warn(self, rule: str, code: str, path: str, message: str) -> None:
        self.add(Issue(rule, WARNING, code, path, message))

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.is_error]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if not i.is_error]

    @property
    def ok(self) -> bool:
        return not self.fatal and not self.errors

    @property
    def exit_code(self) -> int:
        if self.fatal:
            return 2
        return 0 if not self.errors else 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "root": self.root,
            "changed": self.changed,
            "violations": [i.to_dict() for i in self.issues],
            "stats": self.stats,
        }


__all__ = ["ERROR", "WARNING", "Issue", "Report"]
