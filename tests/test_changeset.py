"""变更集解析。"""

from __future__ import annotations

from nova_idd.changeset import Changeset, _parse_name_status


def test_parse_name_status_modified() -> None:
    changes = _parse_name_status(b"M\0src/a.py\0A\0src/b.py\0")
    assert [(c.status, c.path) for c in changes] == [("M", "src/a.py"), ("A", "src/b.py")]


def test_parse_name_status_rename() -> None:
    changes = _parse_name_status(b"R100\0old.py\0new.py\0")
    assert changes[0].path == "new.py"
    assert changes[0].old_path == "old.py"
    assert changes[0].kind == "R"


def test_parse_name_status_unicode_path() -> None:
    changes = _parse_name_status("M\0docs/意图.md\0".encode())
    assert changes[0].path == "docs/意图.md"


def test_code_filters_exempt_and_deleted() -> None:
    cs = Changeset.from_pairs(
        [
            ("M", "src/a.py"),
            ("M", "tests/test_a.py"),
            ("D", "src/gone.py"),
            ("M", "docs/readme.md"),
            ("A", "src/W.qml"),
        ]
    )
    assert [c.path for c in cs.code(("tests/",))] == ["src/a.py", "src/W.qml"]


def test_intents_filter() -> None:
    cs = Changeset.from_pairs(
        [
            ("A", "docs/intent/INT-L2-X-001.md"),
            ("M", "docs/intent/_legacy.yaml"),
            ("D", "docs/intent/INT-L2-Y-001.md"),
            ("M", "src/a.py"),
        ]
    )
    assert [c.path for c in cs.intents("docs/intent")] == ["docs/intent/INT-L2-X-001.md"]


def test_paths_excludes_deleted() -> None:
    cs = Changeset.from_pairs([("M", "a.py"), ("D", "b.py")])
    assert cs.paths == ["a.py"]
