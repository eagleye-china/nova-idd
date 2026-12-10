"""门禁 R1–R4 的回归。每条规则至少一个「该拦」与一个「该放」。"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from helpers import DEFAULT_REVIEW, DEFAULT_SIGNOFF, build_intent, commit, git, write

from nova_idd.changeset import Changeset
from nova_idd.errors import NovaIddConfigError
from nova_idd.gate import Gate

INTENT = "docs/intent/INT-L2-Demo-001.md"
DEMO_PY = """class Demo:
    def add(self, a, b):
        return a + b
"""


def signed(commit_sha: str = "abc1234", **kwargs) -> str:
    kwargs.setdefault("contract", [])
    return build_intent(
        signoff={**DEFAULT_SIGNOFF, "commit": commit_sha}, review=DEFAULT_REVIEW, **kwargs
    )


def make_gate(root: Path, today: date | None = None) -> Gate:
    return Gate(root=root, today=today or date(2026, 12, 9))


# --------------------------------------------------------------------------
# R1 覆盖
# --------------------------------------------------------------------------
def test_uncovered_code_blocks(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    report = make_gate(repo).run(Changeset.from_pairs([("M", "src/demo.py")]))
    assert "UNCOVERED" in [i.code for i in report.errors]
    assert report.exit_code == 1


def test_covered_code_passes(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, INTENT, signed())
    report = make_gate(repo).run(Changeset.from_pairs([("M", INTENT)]))
    assert report.errors == []
    assert report.exit_code == 0


def test_legacy_whitelist_warns(repo: Path) -> None:
    write(repo, "src/legacy_mod.py", "x = 1\n")
    write(repo, "docs/intent/_legacy.yaml", 'paths:\n  - "src/legacy_mod.py"\n')
    report = make_gate(repo).run(Changeset.from_pairs([("M", "src/legacy_mod.py")]))
    assert [i.code for i in report.issues] == ["LEGACY-SKIP"]
    assert report.exit_code == 0


def test_legacy_expired_blocks(repo: Path) -> None:
    write(repo, "src/legacy_mod.py", "x = 1\n")
    write(
        repo,
        "docs/intent/_legacy.yaml",
        'paths:\n  - "src/legacy_mod.py"\ndeadline: 2026-01-01\n',
    )
    report = make_gate(repo, date(2026, 12, 9)).run(
        Changeset.from_pairs([("M", "src/legacy_mod.py")])
    )
    assert "UNCOVERED" in [i.code for i in report.errors]


def test_new_file_needs_intent_in_changeset(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, INTENT, signed())  # 已封版但本次没改
    report = make_gate(repo).run(Changeset.from_pairs([("A", "src/demo.py")]))
    assert "NEW-NEEDS-INTENT" in [i.code for i in report.errors]


def test_new_file_with_intent_change_passes(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(
        repo,
        INTENT,
        signed(contract=["class Demo(object)", "method Demo.add(a, b)"]),
    )
    report = make_gate(repo).run(
        Changeset.from_pairs([("A", "src/demo.py"), ("M", INTENT)])
    )
    assert report.errors == []


def test_untouched_intent_warns_w2(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(
        repo,
        INTENT,
        signed(contract=["class Demo(object)", "method Demo.add(a, b)"]),
    )
    report = make_gate(repo).run(Changeset.from_pairs([("M", "src/demo.py")]))
    assert "INTENT-UNTOUCHED" in [i.code for i in report.issues]
    assert report.errors == []


# --------------------------------------------------------------------------
# R2a 签署
# --------------------------------------------------------------------------
def test_missing_signoff_blocks(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, INTENT, build_intent())
    report = make_gate(repo).run(Changeset.from_pairs([("M", INTENT)]))
    assert "SIGNOFF-INCOMPLETE" in [i.code for i in report.errors]


def test_signoff_commit_must_touch_something(repo: Path) -> None:
    write(repo, "docs/other.md", "无关文件\n")
    sha = commit(repo, "docs: other")
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, INTENT, signed(commit_sha=sha))
    commit(repo, "docs: intent")
    report = make_gate(repo).run(Changeset.from_pairs([("M", INTENT)]))
    assert "SIGNOFF-COMMIT" in [i.code for i in report.errors]


def test_signoff_commit_touching_covers_ok(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    sha = commit(repo, "feat: demo")
    write(repo, INTENT, signed(commit_sha=sha))
    report = make_gate(repo).run(Changeset.from_pairs([("M", INTENT)]))
    assert report.errors == []


def test_pending_signoff_commit_is_warning_only(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, INTENT, signed(commit_sha="deadbee"))
    report = make_gate(repo).run(Changeset.from_pairs([("M", INTENT)]))
    assert report.errors == []
    assert any(i.rule == "W6" for i in report.issues)


# --------------------------------------------------------------------------
# R2b 封版不可静默改
# --------------------------------------------------------------------------
def _frozen_repo(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, INTENT, signed(commit_sha="abc1234"))
    commit(repo, "docs: 封版")


def test_silent_edit_of_final_blocks(repo: Path) -> None:
    _frozen_repo(repo)
    text = (repo / INTENT).read_text(encoding="utf-8")
    write(repo, INTENT, text.replace("只做加法的计算器", "顺便改个目的"))
    report = make_gate(repo).run(Changeset.from_pairs([("M", INTENT)]))
    assert "SILENT-EDIT" in [i.code for i in report.errors]


def test_changelog_append_is_allowed(repo: Path) -> None:
    _frozen_repo(repo)
    text = (repo / INTENT).read_text(encoding="utf-8")
    text = text.replace("revision: 1", "revision: 2", 1)
    text = text.rstrip("\n") + "\n- 2026-12-09 措辞澄清（rev2）。\n"
    write(repo, INTENT, text)
    report = make_gate(repo).run(Changeset.from_pairs([("M", INTENT)]))
    assert "SILENT-EDIT" not in [i.code for i in report.errors]


def test_new_intent_not_checked_for_silent_edit(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, INTENT, signed())
    report = make_gate(repo).run(Changeset.from_pairs([("A", INTENT)]))
    assert "SILENT-EDIT" not in [i.code for i in report.errors]


# --------------------------------------------------------------------------
# R3 契约
# --------------------------------------------------------------------------
def test_contract_added_blocks(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, INTENT, signed(contract=["class Demo(object)"]))
    report = make_gate(repo).run(Changeset.from_pairs([("M", "src/demo.py"), ("M", INTENT)]))
    assert "CONTRACT-ADDED" in [i.code for i in report.errors]


def test_contract_exact_match_passes(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(
        repo,
        INTENT,
        signed(contract=["class Demo(object)", "method Demo.add(a, b)"]),
    )
    report = make_gate(repo).run(Changeset.from_pairs([("M", "src/demo.py"), ("M", INTENT)]))
    assert report.errors == []


def test_contract_removed_blocks(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(
        repo,
        INTENT,
        signed(contract=["class Demo(object)", "method Demo.gone()"]),
    )
    report = make_gate(repo).run(Changeset.from_pairs([("M", "src/demo.py"), ("M", INTENT)]))
    assert "CONTRACT-REMOVED" in [i.code for i in report.errors]


def test_contract_removed_declared_passes(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(
        repo,
        INTENT,
        signed(
            contract=["class Demo(object)", "method Demo.add(a, b)", "method Demo.gone()"],
            contract_removed=["method Demo.gone()"],
        ),
    )
    report = make_gate(repo).run(Changeset.from_pairs([("M", "src/demo.py"), ("M", INTENT)]))
    assert report.errors == []


# --------------------------------------------------------------------------
# R4 结构
# --------------------------------------------------------------------------
def test_duplicate_id(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, INTENT, signed())
    write(repo, "docs/intent/sub/INT-L2-Demo-001.md", signed())
    report = make_gate(repo).run(Changeset.from_pairs([("M", "src/demo.py")]))
    assert "ID-DUP" in [i.code for i in report.errors]


def test_dangling_covers(repo: Path) -> None:
    write(repo, INTENT, signed(covers=("src/不存在.py",)))
    report = make_gate(repo).run(Changeset.from_pairs([("M", INTENT)]))
    assert "DANGLING-COVERS" in [i.code for i in report.errors]


def test_supersede_missing_target(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, INTENT, signed(supersedes="INT-L2-Gone-001"))
    report = make_gate(repo).run(Changeset.from_pairs([("M", INTENT)]))
    assert "SUPERSEDE-MISSING" in [i.code for i in report.errors]


def test_parse_error_is_fatal(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, INTENT, "没有 front-matter 的垃圾\n")
    report = make_gate(repo).run(Changeset.from_pairs([("M", "src/demo.py")]))
    assert report.fatal is True
    assert report.exit_code == 2


def test_missing_intent_dir_is_config_error(tmp_path: Path) -> None:
    with pytest.raises(NovaIddConfigError, match="意图目录不存在"):
        make_gate(tmp_path).run(Changeset.from_pairs([("M", "a.py")]))


# --------------------------------------------------------------------------
# audit
# --------------------------------------------------------------------------
def test_audit_coverage(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, "src/other.py", "x = 1\n")
    write(repo, INTENT, signed())
    report = make_gate(repo).audit()
    assert report.stats["code_files"] == 2
    assert report.stats["covered_files"] == 1
    assert report.stats["uncovered_top"] == ["src/other.py"]


def test_audit_fail_under(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, "src/other.py", "x = 1\n")
    write(repo, INTENT, signed())
    gate = make_gate(repo)
    gate.config.fail_under = 0.9
    report = gate.audit()
    assert "COVERAGE-LOW" in [i.code for i in report.errors]


# --------------------------------------------------------------------------
# 配置
# --------------------------------------------------------------------------
def test_config_rejects_source_exempt(repo: Path) -> None:
    write(repo, ".nova-idd.toml", '[code]\nexempt = ["src/"]\n')
    with pytest.raises(NovaIddConfigError, match="关掉门禁"):
        Gate(root=repo)


def test_config_custom_intents_dir(repo: Path) -> None:
    write(repo, ".nova-idd.toml", '[intent]\ndir = "docs/idd"\n')
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, "docs/idd/INT-L2-Demo-001.md", signed())
    report = make_gate(repo).run(Changeset.from_pairs([("M", "docs/idd/INT-L2-Demo-001.md")]))
    assert report.errors == []


# --------------------------------------------------------------------------
# JSON 契约
# --------------------------------------------------------------------------
def test_json_shape_stable(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    report = make_gate(repo).run(Changeset.from_pairs([("M", "src/demo.py")]))
    data = report.to_dict()
    assert set(data) == {"ok", "root", "changed", "violations", "stats"}
    assert data["ok"] is False
    assert set(data["violations"][0]) == {"rule", "severity", "code", "path", "message"}
    assert set(data["stats"]) >= {"intents", "final", "code_files", "covered_files", "covered"}


def test_no_git_history_is_not_fatal(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, INTENT, signed())
    report = make_gate(repo).run(Changeset.from_pairs([("M", INTENT)]))
    assert report.fatal is False
    assert report.errors == []


def test_git_used_for_range(repo: Path) -> None:
    write(repo, "src/demo.py", DEMO_PY)
    write(repo, INTENT, signed(commit_sha="abc1234"))
    commit(repo, "init")
    write(repo, "src/demo.py", DEMO_PY + "\n# tweak\n")
    commit(repo, "tweak")
    cs = Changeset.from_git(Gate(root=repo).git, range_="HEAD~1...HEAD")
    assert [c.path for c in cs.changes] == ["src/demo.py"]
    assert git(repo, "rev-parse", "--short", "HEAD")
