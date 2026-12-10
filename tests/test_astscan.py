"""公开面快照：Python AST 与 QML 行扫描。"""

from __future__ import annotations

from pathlib import Path

import pytest

from nova_idd.astscan import (
    _strip_qml_comments,
    surface_js,
    surface_of_file,
    surface_python,
    surface_qml,
)
from nova_idd.errors import NovaIddSyntaxError

PY_SRC = '''
"""模块文档。"""
from PySide6.QtCore import Property, QObject, Signal, Slot

__all__ = ["Facade"]


def helper(a, b=1, *args, **kwargs):
    return a


def _private():
    pass


class Facade(QObject):
    """门面。"""

    busyChanged = Signal()
    committed = Signal("QVariantMap")
    _hidden = Signal()

    def __init__(self):
        super().__init__()

    @Property(bool)
    def busy(self):
        return False

    @Property()
    def title(self) -> str:
        return "x"

    @Slot()
    def commit(self):
        pass

    @Slot(str, int)
    def select(self, key, index):
        pass

    def page(self, limit, offset):
        return []

    def _internal(self):
        pass


class _Hidden:
    pass
'''


def test_python_class_and_export() -> None:
    tokens = surface_python(PY_SRC, "facade")
    assert "class Facade(QObject)" in tokens
    assert "export Facade" in tokens
    assert "class _Hidden(object)" not in tokens


def test_python_signals() -> None:
    tokens = surface_python(PY_SRC, "facade")
    assert "signal Facade.busyChanged()" in tokens
    assert "signal Facade.committed(QVariantMap)" in tokens  # 字符串类型不留引号
    assert not any("_hidden" in t for t in tokens)


def test_python_properties() -> None:
    tokens = surface_python(PY_SRC, "facade")
    assert "property Facade.busy -> bool" in tokens
    assert "property Facade.title -> str" in tokens  # 无装饰器实参时退回返回注解


def test_python_slots_and_methods() -> None:
    tokens = surface_python(PY_SRC, "facade")
    assert "slot Facade.commit()" in tokens
    assert "slot Facade.select(key, index)" in tokens  # self 已剔除
    assert "method Facade.page(limit, offset)" in tokens
    assert not any("_internal" in t or "__init__" in t for t in tokens)


def test_python_module_functions() -> None:
    tokens = surface_python(PY_SRC, "facade")
    assert "func helper(a, b, *args, **kwargs)" in tokens
    assert not any("_private" in t for t in tokens)


def test_python_syntax_error_raises() -> None:
    with pytest.raises(NovaIddSyntaxError, match="语法错误"):
        surface_python("def broken(:\n", "bad.py")


def test_python_tokens_sorted_and_unique() -> None:
    tokens = surface_python(PY_SRC, "facade")
    assert tokens == sorted(set(tokens))


QML_SRC = """
import QtQuick

Item {
    id: root
    property string title: "x"
    property alias model: repeater.model
    signal activated(string key, int index)
    function reset() { console.log("// not a comment"); }

    Repeater {
        id: repeater
        delegate: Item {
            property bool hovered: false
            readonly property bool on: root.index === index
            signal innerClicked()
        }
    }
}
"""


def test_qml_props_and_signals() -> None:
    tokens = surface_qml(QML_SRC, "Widget")
    assert "qmlproperty Widget.title -> string" in tokens
    assert "qmlsignal Widget.activated(string key, int index)" in tokens
    assert "qmlfunction Widget.reset()" in tokens


def test_qml_delegate_members_excluded() -> None:
    """回归：orbit 冻结面把 delegate 里的 ``on`` 当成了组件公开属性（ro on:bool）。"""
    tokens = surface_qml(QML_SRC, "Widget")
    assert "qmlproperty Widget.on -> bool" not in tokens
    assert "qmlsignal Widget.innerClicked()" not in tokens
    assert "qmlproperty Widget.hovered -> bool" not in tokens


def test_qml_block_comment_stripped() -> None:
    src = "Item {\n  /* property bool fake: true */\n  property int real: 1\n}\n"
    tokens = surface_qml(src, "T")
    assert "qmlproperty T.real -> int" in tokens
    assert not any("fake" in t for t in tokens)


def test_multiline_block_comment_does_not_glue_lines() -> None:
    """回归：``re.sub(r"/\\*.*?\\*/", "", …, re.S)`` 会把跨行块注释两侧拼成一行。

    拼接行里后半段的声明既不在行首、也没有自己的缩进 —— 行级正则直接漏收。
    逐行状态机必须保留行数（行数变了，缩进定层与行号就全错位）。
    """
    text = "a /*\n*/ b\nc"
    stripped = _strip_qml_comments(text)
    assert len(stripped.splitlines()) == len(text.splitlines()) == 3
    assert stripped.splitlines()[0] == "a "
    assert stripped.splitlines()[1] == " b"


def test_multiline_block_comment_between_members() -> None:
    src = (
        "Item {\n"
        "    property int a: 1\n"
        "    /*\n"
        "    property int ghost: 1\n"
        "    signal ghostSig()\n"
        "    */\n"
        "    property int b: 2\n"
        "}\n"
    )
    assert surface_qml(src, "S") == ["qmlproperty S.a -> int", "qmlproperty S.b -> int"]


def test_qml_private_props_excluded() -> None:
    src = "Item {\n  property int _count: 0\n  property int shown: 1\n}\n"
    tokens = surface_qml(src, "T")
    assert not any("_count" in t for t in tokens)
    assert "qmlproperty T.shown -> int" in tokens


def test_js_surface() -> None:
    src = "export function run(a, b) {}\nclass Box {}\nexport const x = 1;\n"
    tokens = surface_js(src, "mod")
    assert "jsfunction mod.run(a, b)" in tokens
    assert "class Box()" in tokens
    assert "export x" in tokens


def test_surface_of_file_dispatch(tmp_path: Path) -> None:
    py = tmp_path / "m.py"
    py.write_text("def f():\n    pass\n", encoding="utf-8")
    assert surface_of_file(py) == ["func f()"]
    qml = tmp_path / "W.qml"
    qml.write_text("Item {\n  property int n: 1\n}\n", encoding="utf-8")
    assert surface_of_file(qml) == ["qmlproperty W.n -> int"]


def test_surface_of_file_missing() -> None:
    with pytest.raises(NovaIddSyntaxError, match="不存在"):
        surface_of_file(Path("no/such/file.py"))
