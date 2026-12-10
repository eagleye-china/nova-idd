"""模板自洽：`new` 出来的东西必须能过自己的门禁。"""

from __future__ import annotations

import pytest

from nova_idd.errors import NovaIddConfigError
from nova_idd.intent import LEVELS, Intent, check_identity, check_missing_sections
from nova_idd.templates import checklist, load_template, render


@pytest.mark.parametrize("level", LEVELS)
def test_every_template_renders_valid_intent(level: str) -> None:
    covers = () if level == "L5" else ("src/demo.py",)
    text = render(
        level,
        intent_id=f"INT-{level}-Demo-001",
        title="演示",
        owner="t@e.com",
        covers=covers,
    )
    intent = Intent.from_text(text, f"docs/intent/INT-{level}-Demo-001.md")
    assert intent.level == level
    assert intent.status == "draft"
    assert check_identity(intent) == []
    assert check_missing_sections(intent) == []


@pytest.mark.parametrize("level", LEVELS)
def test_templates_declare_all_placeholders(level: str) -> None:
    text = load_template(level)
    for key in ("{{ID}}", "{{TITLE}}", "{{OWNER}}", "{{DATE}}"):
        assert key in text
    if level == "L5":
        assert "{{COVERS}}" not in text
    else:
        assert "{{COVERS}}" in text


@pytest.mark.parametrize("level", LEVELS)
def test_rendered_document_has_no_placeholders(level: str) -> None:
    covers = () if level == "L5" else ("src/demo.py",)
    text = render(
        level,
        intent_id=f"INT-{level}-Demo-001",
        title="演示",
        owner="t@e.com",
        covers=covers,
    )
    assert "{{" not in text


def test_l5_template_has_no_covers_or_contract() -> None:
    text = load_template("L5")
    assert "covers:" not in text
    assert "contract:" not in text


def test_l2_template_requires_contract_key() -> None:
    assert "contract:" in load_template("L2")


def test_render_rejects_l5_covers() -> None:
    with pytest.raises(NovaIddConfigError, match="L5"):
        render("L5", intent_id="INT-L5-X-001", title="t", owner="o", covers=("a/**",))


def test_render_rejects_missing_covers() -> None:
    with pytest.raises(NovaIddConfigError, match="covers"):
        render("L2", intent_id="INT-L2-X-001", title="t", owner="o")


def test_render_rejects_level_mismatch() -> None:
    with pytest.raises(NovaIddConfigError, match="层级"):
        render("L2", intent_id="INT-L3-X-001", title="t", owner="o", covers=("a/**",))


def test_render_rejects_bad_id() -> None:
    with pytest.raises(NovaIddConfigError, match="ID 不符合"):
        render("L2", intent_id="L2-X", title="t", owner="o", covers=("a/**",))


def test_render_rejects_empty_title_and_owner() -> None:
    with pytest.raises(NovaIddConfigError, match="title"):
        render("L2", intent_id="INT-L2-X-001", title="  ", owner="o", covers=("a/**",))
    with pytest.raises(NovaIddConfigError, match="owner"):
        render("L2", intent_id="INT-L2-X-001", title="t", owner="", covers=("a/**",))


def test_render_multi_covers() -> None:
    text = render(
        "L4",
        intent_id="INT-L4-Layers-001",
        title="分层",
        owner="t@e.com",
        covers=("src/a/**", "src/b/**"),
    )
    assert '  - "src/a/**"' in text
    assert '  - "src/b/**"' in text


def test_checklist_mentions_rules() -> None:
    text = checklist()
    assert "## 一、边界与目标" in text
    assert "snapshot" in text
    assert "signoff" in text
