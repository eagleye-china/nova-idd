"""意图解析与结构校验（R4a / R4c / R2a）。"""

from __future__ import annotations

import pytest
from helpers import DEFAULT_REVIEW, DEFAULT_SIGNOFF, build_intent

from nova_idd.errors import NovaIddSyntaxError
from nova_idd.intent import (
    Intent,
    change_log_entries,
    check_final,
    check_identity,
    check_missing_sections,
    check_supersede,
    checkbox_items,
    parse_front_matter,
    section_names,
    section_text,
    split_document,
)

PATH = "docs/intent/INT-L2-Demo-001.md"


def test_parse_basic_fields() -> None:
    intent = Intent.from_text(build_intent(contract=["method A.b()"]), PATH)
    assert intent.id == "INT-L2-Demo-001"
    assert intent.level == "L2"
    assert intent.status == "final"
    assert intent.is_final
    assert intent.covers == ("src/demo.py",)
    assert intent.contract == ("method A.b()",)
    assert intent.signoff == {}  # 没传 signoff 就没有
    assert intent.path == PATH


def test_parse_crlf_and_bom() -> None:
    text = "\ufeff" + build_intent().replace("\n", "\r\n")
    intent = Intent.from_text(text, PATH)
    assert intent.id == "INT-L2-Demo-001"
    assert "目标" in intent.body


def test_parse_signoff_submap() -> None:
    text = build_intent(
        signoff={"by": "a@b.c", "at": "2026-12-09T10:00:00+08:00", "commit": "abc1234"},
        review=DEFAULT_REVIEW,
    )
    intent = Intent.from_text(text, PATH)
    assert intent.signoff["commit"] == "abc1234"
    assert intent.review["by"] == "t@e.com"


def test_parse_contract_empty_list_is_not_none() -> None:
    intent = Intent.from_text(build_intent(contract=[]), PATH)
    assert intent.contract == ()
    assert intent.has_contract is True


def test_parse_missing_contract_key_is_none() -> None:
    intent = Intent.from_text(build_intent(contract=None, level="L1"), "docs/intent/INT-L1-Demo-001.md")
    assert intent.contract is None
    assert intent.has_contract is False


@pytest.mark.parametrize(
    "broken, needle",
    [
        ("id: INT-L2-Demo-001", "缺少开头的 '---'"),
        ("---\nid: x\n", "未闭合"),
        ("---\nid: a\nid: b\n---\n", "重复键"),
        ("---\nid: a\ncovers: |\n  x\n---\n", "不支持的 YAML 写法"),
        ("---\nid: a\n孤行\n---\n", "不是 'key: value'"),
        ("---\nid: a\n  orphan: v\n---\n", "缩进无归属"),
    ],
)
def test_syntax_errors_fail_closed(broken: str, needle: str) -> None:
    with pytest.raises(NovaIddSyntaxError) as exc:
        split_document(broken, "x.md")
    assert needle in str(exc.value)


def test_tab_indent_rejected() -> None:
    with pytest.raises(NovaIddSyntaxError, match="制表符"):
        parse_front_matter("covers:\n\t- a\n", "x.md")


def test_coerce_scalars() -> None:
    meta = parse_front_matter('revision: 3\nstatus: final\ntitle: "带 引号"\ncovers: []\n', "x.md")
    assert meta["revision"] == 3
    assert meta["title"] == "带 引号"
    assert meta["covers"] == []


# -- 段落 -------------------------------------------------------------------
def test_sections_and_checkboxes() -> None:
    intent = Intent.from_text(build_intent(), PATH)
    assert section_names(intent.body)[:3] == ["目标", "边界", "契约"]
    assert "只做加法" in section_text(intent.body, "目标")
    assert checkbox_items(intent.body, "验收") == [(True, "add(1, 2) == 3")]
    assert change_log_entries(intent.body) == 1
    assert section_text(intent.body, "不存在的段") == ""


# -- R4a --------------------------------------------------------------------
def test_identity_ok_for_good_intent() -> None:
    intent = Intent.from_text(build_intent(contract=[]), PATH)
    assert check_identity(intent) == []


@pytest.mark.parametrize(
    "kwargs, code",
    [
        ({"intent_id": "INT-L9-X-001"}, "ID-FORMAT"),
        ({"intent_id": "INT-L3-Demo-001", "level": "L2"}, "ID-LEVEL"),
        ({"status": "done"}, "STATUS"),
        ({"revision": 0}, "REVISION"),
        ({"level": "L5", "covers": ("a/**",)}, "L5-COVERS"),
        ({"level": "L4", "covers": None}, "COVERS-EMPTY"),
        ({"contract": None}, "CONTRACT-MISSING"),
    ],
)
def test_identity_codes(kwargs: dict, code: str) -> None:
    intent = Intent.from_text(build_intent(**kwargs), PATH)
    assert code in [i.code for i in check_identity(intent)]


def test_identity_filename_must_match_id() -> None:
    intent = Intent.from_text(build_intent(), "docs/intent/wrong-name.md")
    assert "ID-FILENAME" in [i.code for i in check_identity(intent)]


# -- R2a --------------------------------------------------------------------
def test_final_without_signoff_is_error() -> None:
    intent = Intent.from_text(build_intent(), PATH)
    codes = [i.code for i in check_final(intent)]
    assert "SIGNOFF-INCOMPLETE" in codes
    assert "REVIEW-MISSING" in codes


def test_final_complete_signoff_passes() -> None:
    intent = Intent.from_text(
        build_intent(signoff={**DEFAULT_SIGNOFF, "commit": "abc1234"}, review=DEFAULT_REVIEW),
        PATH,
    )
    assert check_final(intent) == []


def test_final_empty_tradeoff_is_error() -> None:
    body = build_intent().split("## 取舍与降级")[0] + "## 取舍与降级\n\n## 验收\n\n- [x] ok\n"
    intent = Intent.from_text(
        build_intent(signoff={**DEFAULT_SIGNOFF, "commit": "a"}, review=DEFAULT_REVIEW, body=body),
        PATH,
    )
    assert "SECTION-EMPTY" in [i.code for i in check_final(intent)]


def test_final_without_checkbox_is_error() -> None:
    body = "## 目标\n\na\n\n## 取舍与降级\n\n- 放弃 X\n\n## 验收\n\n没有可勾选项\n"
    intent = Intent.from_text(
        build_intent(signoff={**DEFAULT_SIGNOFF, "commit": "a"}, review=DEFAULT_REVIEW, body=body),
        PATH,
    )
    assert "ACCEPTANCE-NONE" in [i.code for i in check_final(intent)]


def test_final_future_signoff_is_error() -> None:
    intent = Intent.from_text(
        build_intent(
            signoff={"by": "t@e.com", "at": "2099-01-01T00:00:00+08:00", "commit": "a"},
            review=DEFAULT_REVIEW,
        ),
        PATH,
    )
    assert "SIGNOFF-FUTURE" in [i.code for i in check_final(intent)]


def test_final_bad_iso_date_is_error() -> None:
    intent = Intent.from_text(
        build_intent(
            signoff={"by": "t@e.com", "at": "昨天", "commit": "a"}, review=DEFAULT_REVIEW
        ),
        PATH,
    )
    assert "SIGNOFF-AT" in [i.code for i in check_final(intent)]


def test_revision_two_needs_two_entries() -> None:
    intent = Intent.from_text(
        build_intent(
            revision=3,
            signoff={**DEFAULT_SIGNOFF, "commit": "a"},
            review=DEFAULT_REVIEW,
        ),
        PATH,
    )
    issues = check_final(intent)
    assert any(i.rule == "W3" and i.code == "CHANGELOG-SHORT" for i in issues)


def test_draft_needs_no_signoff() -> None:
    intent = Intent.from_text(build_intent(status="draft"), PATH)
    assert check_final(intent) == []


# -- R4c --------------------------------------------------------------------
def test_supersede_missing_target() -> None:
    intent = Intent.from_text(build_intent(supersedes="INT-L2-Gone-001", contract=[]), PATH)
    codes = [i.code for i in check_supersede(intent, {intent.id}, {intent.id: intent})]
    assert codes == ["SUPERSEDE-MISSING"]


def test_supersede_target_must_be_superseded() -> None:
    old = Intent.from_text(
        build_intent(intent_id="INT-L2-Old-001", contract=[]), "docs/intent/INT-L2-Old-001.md"
    )
    new = Intent.from_text(build_intent(supersedes=old.id, contract=[]), PATH)
    codes = [i.code for i in check_supersede(new, {old.id, new.id}, {old.id: old, new.id: new})]
    assert codes == ["SUPERSEDE-STATUS"]


def test_supersede_ok() -> None:
    old = Intent.from_text(
        build_intent(intent_id="INT-L2-Old-001", status="superseded", contract=[]),
        "docs/intent/INT-L2-Old-001.md",
    )
    new = Intent.from_text(build_intent(supersedes=old.id, contract=[]), PATH)
    assert check_supersede(new, {old.id, new.id}, {old.id: old, new.id: new}) == []


# -- 段落缺失 ----------------------------------------------------------------
def test_missing_sections_warns_only() -> None:
    body = "## 目标\n\na\n"
    intent = Intent.from_text(build_intent(level="L4", body=body), "docs/intent/INT-L4-Demo-001.md")
    issues = check_missing_sections(intent)
    assert issues and all(i.severity == "warning" for i in issues)
    assert "SECTION-MISSING" in [i.code for i in issues]
