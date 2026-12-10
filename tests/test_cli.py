"""CLI：退出码、JSON、五个子命令。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from helpers import build_intent

from nova_idd import __version__
from nova_idd.cli import main


def test_new_prints_document(capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(
        [
            "new",
            "--level",
            "L1",
            "--id",
            "INT-L1-Demo-001",
            "--title",
            "演示",
            "--owner",
            "t@e.com",
            "--covers",
            "src/a.py",
        ]
    )
    out = capsys.readouterr().out
    assert rc == 0
    assert "id: INT-L1-Demo-001" in out
    assert "covers:" in out


def test_new_write_and_refuse_overwrite(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = [
        "new",
        "--level",
        "L2",
        "--id",
        "INT-L2-Demo-001",
        "--title",
        "演示",
        "--owner",
        "t@e.com",
        "--covers",
        "src/demo.py",
        "--root",
        str(repo),
        "--write",
    ]
    assert main(args) == 0
    target = repo / "docs/intent/INT-L2-Demo-001.md"
    assert target.is_file()
    assert main(args) == 2
    assert "拒绝覆盖" in capsys.readouterr().err


def test_check_paths_blocks(repo: Path) -> None:
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src/demo.py").write_text("x = 1\n", encoding="utf-8")
    assert main(["check", "--root", str(repo), "--paths", "src/demo.py"]) == 1


def test_check_paths_passes_with_intent(repo: Path) -> None:
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src/demo.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "docs/intent/INT-L2-Demo-001.md").write_text(
        build_intent(contract=[], signoff={"by": "t@e.com", "at": "2026-12-09T10:00:00+08:00",
                                          "commit": "abc1234"},
                     review={"by": "t@e.com", "at": "2026-12-09T09:00:00+08:00"}),
        encoding="utf-8",
    )
    assert main(["check", "--root", str(repo), "--paths", "src/demo.py"]) == 0


def test_check_json_is_parseable(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src/demo.py").write_text("x = 1\n", encoding="utf-8")
    rc = main(["check", "--root", str(repo), "--paths", "src/demo.py", "--json"])
    data = json.loads(capsys.readouterr().out)
    assert rc == 1
    assert data["ok"] is False
    assert data["violations"][0]["rule"] == "R1a"


def test_audit_fail_under(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src/demo.py").write_text("x = 1\n", encoding="utf-8")
    rc = main(["audit", "--root", str(repo), "--fail-under", "0.5"])
    out = capsys.readouterr().out
    assert rc == 1
    assert "覆盖" in out


def test_audit_json(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "src").mkdir(exist_ok=True)
    (repo / "src/demo.py").write_text("x = 1\n", encoding="utf-8")
    assert main(["audit", "--root", str(repo), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["stats"]["code_files"] == 1


def test_template_command(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["template", "--level", "L2"]) == 0
    assert "## 契约" in capsys.readouterr().out
    assert main(["template", "--checklist"]) == 0
    assert "评审" in capsys.readouterr().out


def test_snapshot_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    src = tmp_path / "m.py"
    src.write_text("def f():\n    pass\n", encoding="utf-8")
    assert main(["snapshot", str(src)]) == 0
    assert "func f()" in capsys.readouterr().out


def test_snapshot_api_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    api = tmp_path / "api.json"
    api.write_text(
        json.dumps(
            {
                "schema": "orbit-api-freeze/1",
                "types": {
                    "Nova.Orbit.Widget": {
                        "props": ["a:string", "ro b:int", "bad name:bool"],
                        "signals": ["hit(var v)"],
                        "methods": ["clear()"],
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    assert main(["snapshot", "--from-api-json", str(api), "--filter", "Widget"]) == 0
    captured = capsys.readouterr()
    assert "qmlproperty Widget.a -> *" in captured.out
    assert "qmlsignal Widget.hit(var v)" in captured.out
    assert "qmlfunction Widget.clear()" in captured.out
    assert "bad name" not in captured.out
    assert "跳过非法成员名" in captured.err


def test_snapshot_exclude(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    api = tmp_path / "api.json"
    api.write_text(
        json.dumps({"types": {"M.W": {"props": ["a:string", "b:int"]}}}), encoding="utf-8"
    )
    assert main(["snapshot", "--from-api-json", str(api), "--exclude", "b"]) == 0
    out = capsys.readouterr().out
    assert "Widget" not in out
    assert "qmlproperty W.a -> *" in out
    assert "W.b" not in out


def test_version_exits_zero() -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0


def test_missing_subcommand_exits_two() -> None:
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == 2


def test_config_error_exits_two(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["check", "--root", str(tmp_path), "--paths", "a.py"]) == 2
    assert "意图目录不存在" in capsys.readouterr().err


@pytest.mark.parametrize("entry", ["main.py", "__main__.py", "cli.py"])
def test_entry_point_runs_as_plain_script(tmp_path: Path, entry: str) -> None:
    """源文件绝对路径直跑必须可用（无包上下文、无 PYTHONPATH、任意 cwd）。"""
    src = Path(__file__).resolve().parents[1] / "src" / "nova_idd" / entry
    env = {k: v for k, v in os.environ.items() if k.upper() != "PYTHONPATH"}
    proc = subprocess.run(
        [sys.executable, str(src), "--version"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert f"nova-idd {__version__}" in proc.stdout
