"""nova-idd 异常与错误码。

退出码是 CLI 的对外契约（见 docs/IDD_ENTERPRISE.md §6.3）：

* ``0`` 通过（可能带警告）
* ``1`` 存在拦截项
* ``2`` 配置 / 用法 / 解析错误

因此 ``NovaIddConfigError`` 单独成类：它意味着「门禁自己没法工作」，
而不是「代码不合规」。把两者混成同一个退出码，CI 会把配置写错当成
「代码有问题」，人就会去改代码 —— 这是最坏的一种误导。
"""

from __future__ import annotations


class NovaIddError(Exception):
    """本库所有异常的基类。"""


class NovaIddConfigError(NovaIddError, ValueError):
    """配置或用法错误 → 退出码 2。"""


class NovaIddSyntaxError(NovaIddError, ValueError):
    """意图文档 / 被扫描源码无法解析 → 退出码 2（fail-closed）。"""


class NovaIddGitError(NovaIddConfigError):
    """git 不可用或命令失败 → 退出码 2。"""


__all__ = [
    "NovaIddConfigError",
    "NovaIddError",
    "NovaIddGitError",
    "NovaIddSyntaxError",
]
