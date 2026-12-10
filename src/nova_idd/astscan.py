"""公开面快照：把「一个文件对外承诺了什么」抽成稳定 token 集。

为什么是快照而不是 diff：diff 对「方法从类尾挪到类首」会同时报一删一增，
把人逼疯；集合运算天然免疫移动与重排。见 docs/IDD_ENTERPRISE.md §5。

token 语法（稳定契约，改动即视为破坏）：

===============  ==========================================  ==============================
kind             token 形态                                   例
===============  ==========================================  ==============================
``signal``       ``signal <Class>.<name>(<argtypes>)``        ``signal NovaModel.moreRequested()``
``slot``         ``slot <Class>.<name>(<params>)``            ``slot Facade.commitAll()``
``property``     ``property <Class>.<name> -> <type>``        ``property NovaModel.dirtyCount -> int``
``method``       ``method <Class>.<name>(<params>)``          ``method Repo.page(limit, offset)``
``func``         ``func <name>(<params>)``                    ``func convert_qmarks(sql)``
``class``        ``class <name>(<bases>)``                    ``class NovaDatabase(object)``
``export``       ``export <name>``                            ``export NovaDatabase``
``qmlproperty``  ``qmlproperty <Stem>.<name> -> <type>``      ``qmlproperty NovaSegmented.modelValue -> string``
``qmlsignal``    ``qmlsignal <Stem>.<name>(<args>)``          ``qmlsignal NovaSegmented.activated(string)``
``qmlfunction``  ``qmlfunction <Stem>.<name>(<args>)``        ``qmlfunction NovaSegmented._indexOf(string)``
===============  ==========================================  ==============================

两条口径必须记住：

1. **私有面（``_`` 开头）不进快照** —— 这正是「``_`` 私有 PATCH 优先」那条铁律的机器化。
2. **QML 是行级正则，不是语法树**。它对多行信号声明、注释里的伪代码会误判，所以 QML token
   只用于「新增公开面」告警，不做破坏性变更拦截（见 docs/IDD_ENTERPRISE.md §5.2）。
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

from .errors import NovaIddSyntaxError

CODE_SUFFIXES = frozenset({".py", ".qml", ".js", ".ts"})

#: 不参与「未覆盖」判定的目录前缀（默认值；仓库可在 .nova-idd.toml 覆盖，但禁止把源码根加进去）。
DEFAULT_EXEMPT_PREFIXES = ("tests/", "docs/", "scripts/", "examples/")

def _strip_qml_comments(text: str) -> str:
    """逐行剥 ``//`` 与 ``/* */`` 注释，**保留行数与缩进**。

    不用 ``re.sub(r"/\\*.*?\\*/", "", text, re.S)``：跨行块注释被整体删除会把两侧
    内容拼成一行 —— 拼接行里后半段的声明既没有行首缩进、也不在行首，正则直接漏收；
    拼出 0 缩进行时更会把「缩进定层」的最小缩进拉到 0，整个文件成员被静默滤空。
    与 ``pyside-nova/scripts/gen_apidocs.py:_strip_comments``、
    ``pyside-orbit/scripts/gen_api_freeze.py:_strip_comments`` 同一实现（三处一口径）。
    """
    out: list[str] = []
    in_block = False
    for line in text.splitlines():
        buf: list[str] = []
        i = 0
        while i < len(line):
            if in_block:
                end = line.find("*/", i)
                if end < 0:
                    break
                in_block = False
                i = end + 2
                continue
            block = line.find("/*", i)
            slash = line.find("//", i)
            if slash >= 0 and (block < 0 or slash < block):
                buf.append(line[i:slash])
                break
            if block >= 0:
                buf.append(line[i:block])
                in_block = True
                i = block + 2
                continue
            buf.append(line[i:])
            break
        out.append("".join(buf))
    return "\n".join(out)
_QML_PROP = re.compile(
    r"^[ \t]*(?:readonly[ \t]+)?property[ \t]+([A-Za-z_][\w.<>]*)[ \t]+([A-Za-z_]\w*)"
)
_QML_SIGNAL = re.compile(r"^[ \t]*signal[ \t]+([A-Za-z_]\w*)[ \t]*\(([^)]*)\)")
_QML_FUNC = re.compile(r"^[ \t]*function[ \t]+([A-Za-z_]\w*)[ \t]*\(([^)]*)\)")
_JS_FUNC = re.compile(r"^[ \t]*(?:export[ \t]+)?function[ \t]+([A-Za-z_$][\w$]*)[ \t]*\(([^)]*)\)")
_JS_CLASS = re.compile(r"^[ \t]*(?:export[ \t]+)?class[ \t]+([A-Za-z_$][\w$]*)")
_JS_EXPORT = re.compile(r"^[ \t]*export[ \t]+(?:const|let|var|function|class)[ \t]+([A-Za-z_$][\w$]*)")


def _is_public(name: str) -> bool:
    return bool(name) and not name.startswith("_")


def _params(func: ast.FunctionDef | ast.AsyncFunctionDef, drop_self: bool) -> str:
    """参数名列表。只取名字不取注解 —— 加一个 ``Optional`` 不该算契约变更。"""
    args = func.args
    positional = list(args.posonlyargs) + list(args.args)
    if drop_self and positional:
        positional = positional[1:]
    names = [a.arg for a in positional]
    if args.vararg:
        names.append("*" + args.vararg.arg)
    elif args.kwonlyargs:
        names.append("*")
    names.extend(a.arg for a in args.kwonlyargs)
    if args.kwarg:
        names.append("**" + args.kwarg.arg)
    return ", ".join(names)


def _decorator_name(node: ast.expr) -> str:
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return ""


def _arg_repr(node: ast.expr) -> str:
    """参数/装饰器实参的稳定文本。

    ``Signal("QVariantMap")`` 这种用字符串写类型的写法很常见（PySide6 允许），
    ``ast.unparse`` 会保留引号变成 ``'QVariantMap'``；去掉引号才是真实契约名。
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    try:
        return ast.unparse(node)
    except Exception:  # pragma: no cover - unparse 极少失败
        return "?"


def _decorator_args(node: ast.expr) -> list[str]:
    if not isinstance(node, ast.Call):
        return []
    return [_arg_repr(arg) for arg in node.args]


def _class_tokens(cls: ast.ClassDef) -> list[str]:
    bases = ", ".join(ast.unparse(b) for b in cls.bases) or "object"
    out = [f"class {cls.name}({bases})"]
    for node in cls.body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            value = node.value
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if not (isinstance(value, ast.Call) and isinstance(value.func, ast.Name)):
                continue
            kind = value.func.id
            if kind != "Signal":
                continue
            for tgt in targets:
                if isinstance(tgt, ast.Name) and _is_public(tgt.id):
                    sig = ", ".join(_arg_repr(a) for a in value.args if not isinstance(a, ast.Starred))
                    out.append(f"signal {cls.name}.{tgt.id}({sig})")
            continue
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        names = [_decorator_name(d) for d in node.decorator_list]
        if not _is_public(node.name):
            continue
        if "Slot" in names:
            out.append(f"slot {cls.name}.{node.name}({_params(node, True)})")
        elif "Property" in names:
            declared: list[str] = []
            for dec in node.decorator_list:
                if _decorator_name(dec) == "Property":
                    declared = _decorator_args(dec)
                    break
            rtype = declared[0] if declared else (
                ast.unparse(node.returns) if node.returns else "Any"
            )
            out.append(f"property {cls.name}.{node.name} -> {rtype}")
        else:
            out.append(f"method {cls.name}.{node.name}({_params(node, True)})")
    return out


def surface_python(source: str, stem: str) -> list[str]:
    """从 Python 源码提取公开面 token（已排序去重）。"""
    try:
        tree = ast.parse(source, filename=stem)
    except SyntaxError as exc:
        raise NovaIddSyntaxError(f"{stem}: 语法错误 第 {exc.lineno} 行 {exc.msg}") from exc

    tokens: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == "__all__" for t in node.targets):
                value = node.value
                if isinstance(value, (ast.List, ast.Tuple)):
                    for elt in value.elts:
                        if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                            tokens.append(f"export {elt.value}")
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if _is_public(node.name):
                tokens.append(f"func {node.name}({_params(node, False)})")
        elif isinstance(node, ast.ClassDef) and _is_public(node.name):
            tokens.extend(_class_tokens(node))
    return sorted(set(tokens))


def _norm_args(raw: str) -> str:
    return ", ".join(part.strip() for part in raw.split(",") if part.strip())


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def surface_qml(source: str, stem: str) -> list[str]:
    """从 QML 源码提取公开面 token（行级正则 + 缩进定层，见模块文档的局限声明）。

    **缩进定层**这条是必需的，不是雕花：QML 里 ``delegate: Item { readonly property bool
    on: ... }`` 这类委托作用域属性，从行级看和组件根属性长得一模一样。若不按缩进分层，
    就会把 ``on`` 当成 NovaSegmented 的公开属性 —— 而 orbit 的 API 冻结文件正是这么错的
    （``ro on:bool``）。规则：**只有缩进等于本文件内属性/信号/函数最小缩进的那些行，
    才算组件级成员**；委托永远比根深一层。
    """
    text = _strip_qml_comments(source)
    hits: list[tuple[int, str]] = []
    for line in text.splitlines():
        m = _QML_PROP.match(line)
        if m and _is_public(m.group(2)):
            hits.append((_indent(line), f"qmlproperty {stem}.{m.group(2)} -> {m.group(1)}"))
            continue
        m = _QML_SIGNAL.match(line)
        if m and _is_public(m.group(1)):
            hits.append((_indent(line), f"qmlsignal {stem}.{m.group(1)}({_norm_args(m.group(2))})"))
            continue
        m = _QML_FUNC.match(line)
        if m and _is_public(m.group(1)):
            hits.append((_indent(line), f"qmlfunction {stem}.{m.group(1)}({_norm_args(m.group(2))})"))
    if not hits:
        return []
    top = min(indent for indent, _ in hits)
    return sorted({token for indent, token in hits if indent == top})


def surface_js(source: str, stem: str) -> list[str]:
    """JS/TS 尽力而为（同样只认行首声明，不解析语法树）。"""
    text = _strip_qml_comments(source)
    tokens: list[str] = []
    for line in text.splitlines():
        m = _JS_EXPORT.match(line)
        if m and _is_public(m.group(1)):
            tokens.append(f"export {m.group(1)}")
        m = _JS_FUNC.match(line)
        if m and _is_public(m.group(1)):
            tokens.append(f"jsfunction {stem}.{m.group(1)}({_norm_args(m.group(2))})")
            continue
        m = _JS_CLASS.match(line)
        if m and _is_public(m.group(1)):
            tokens.append(f"class {m.group(1)}()")
    return sorted(set(tokens))


def surface_of_file(path: Path) -> list[str]:
    """按后缀分派。文件不存在时抛 :class:`NovaIddSyntaxError`（悬空 covers 由 R4b 判）。"""
    if not path.is_file():
        raise NovaIddSyntaxError(f"{path}: 文件不存在，无法生成快照")
    source = path.read_text(encoding="utf-8-sig", errors="replace")
    suffix = path.suffix.lower()
    if suffix == ".py":
        return surface_python(source, path.stem)
    if suffix == ".qml":
        return surface_qml(source, path.stem)
    if suffix in (".js", ".ts"):
        return surface_js(source, path.stem)
    raise NovaIddSyntaxError(f"{path}: 不支持的后缀 {suffix}")


__all__ = [
    "CODE_SUFFIXES",
    "DEFAULT_EXEMPT_PREFIXES",
    "surface_js",
    "surface_of_file",
    "surface_python",
    "surface_qml",
]
