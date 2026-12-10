# nova-idd 🌟

> **Intent-Driven Development (IDD) gate for Python repos — no intent, no code. Zero dependencies.**

**English** | [简体中文](https://github.com/eagleye-china/nova-idd/blob/main/README_zh.md)

[![PyPI version](https://img.shields.io/pypi/v/nova-idd?color=blue&label=PyPI)](https://pypi.org/project/nova-idd/)
[![Python Version](https://img.shields.io/pypi/pyversions/nova-idd)](https://pypi.org/project/nova-idd/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/eagleye-china/nova-idd/blob/main/LICENSE)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)](https://github.com/eagleye-china/nova-idd/blob/main/pyproject.toml)

> **Where it fits**: NDD = volition · IDD = task · **CDD (`nova-gui`) = rules** · `pyside-orbit` = pixels.
> IDD is the development-time gate between "someone had an idea" and "code may merge".

## What it is

Turns the intent document from prose nobody reads into **a precondition for merging**:

```
write intent → write code → nova-idd check (5s, local) → PR (authoritative, CI) → sign off
```

Four laws, four decidable rules:

| Law | Rule | On violation |
|---|---|---|
| Intent first | New code must be covered by an intent changed in this changeset (R1b) | block |
| No silent drift | A `final` intent may only append to its change log (R2b) | block |
| Full audit | A `final` intent needs a trade-off section, acceptance checklist and 3-part sign-off (R2a) | block |
| Intent acceptance | Public surface must match the declared contract token-by-token (R3) | block |

## Why not "one more spec document"

- **Two-way binding** — not "touch an `INT-*.md` file to pass" (that gate is trivially bypassed), but "every changed file must match some intent's `covers`, and every `covers` pattern must match a real file".
- **Contract snapshots** — public surface is extracted into a stable token set; set algebra is immune to moving a method from the bottom of a class to the top. Raw diffs are not.
- **Declares what it does NOT do** — no semantic-drift detection (undecidable), no code generation, no implementation-body comparison. A fake criterion is worse than none.
- **Dual mounting** — `pre-commit` is early failure only; CI is authoritative, because `--no-verify` skips any hook.
- **Brown-field adoption** — `_legacy.yaml` allowlist with a deadline; only increments are gated, so you never have to back-fill 500 documents at once.

## Install

```bash
pipx install nova-idd      # recommended: isolated, callable from any repo
# or
pip install nova-idd
```

Zero third-party dependencies — no Qt, no YAML library, stdlib only.

## Entry points

```bash
nova-idd --help                      # installed console script (recommended)
python -m nova_idd.main --help       # module mode, same entry as nova-gui / nova-ndd
python -m nova_idd --help            # package module mode
python src/nova_idd/main.py --help   # direct script mode (apk/build entry), no PYTHONPATH needed
python src/nova_idd/__main__.py --help   # alternate module entry
python src/nova_idd/cli.py --help        # same, via the CLI module directly
```

> `src/nova_idd/main.py` is the CLI entry point (same layout as nova-gui / nova-ndd),
> suitable for apk/build tools that require a `main.py`. It contains **no Qt/QML** —
> the retired 0.1.0 desktop skeleton with that name is gone; the gate checks content,
> not just the filename.

## Five-minute adoption

```bash
# 1. draft your first engineering intent (L4: layering rule)
nova-idd new --level L4 --id INT-L4-<Project>Layers-001 \
  --title "<project> layering rules" --covers "src/<pkg>/**" --write

# 2. local hook (.pre-commit-config.yaml)
#    repos:
#      - repo: https://github.com/eagleye-china/nova-idd
#        rev: v0.3.0
#        hooks:
#          - id: nova-idd-check
pre-commit install

# 3. CI authoritative gate
nova-idd check --range origin/main...HEAD
```

## Commands

| Command | Purpose |
|---|---|
| `nova-idd check [--staged\|--range]` | Admission check (R1–R4), exit 0/1/2 |
| `nova-idd audit [--fail-under 0.8]` | Repo-wide coverage report, usable as a release gate |
| `nova-idd new --level L2 --id ... --covers ...` | Scaffold an intent from the level template |
| `nova-idd snapshot <file>` | Dump public-surface tokens (contract bootstrap) |
| `nova-idd template --level L2` | Print a template, or `--checklist` for the review sheet |

`snapshot --from-api-json api/xxx.json` derives a contract draft from an API freeze file
(types are recorded as `*`: names are locked, types are not).

## Five intent levels

| Level | Granularity | Typical subject |
| :-- | :-- | :-- |
| L1 | single function | parser, codec |
| L2 | component / utility | QML control, Service |
| L3 | business loop | page + data-layer interaction |
| L4 | system architecture | layering, dependency direction, generated files |
| L5 | global philosophy | engineering constitution (no `covers`, repo-wide) |

## Verification

```bash
python scripts/check_all.py           # 40 authority gates, includes full pytest
python scripts/check_all.py --fast    # pre-commit early-failure path
```

Measured for 0.3.0: pytest 142 passed · ruff clean · `check_all` 40/40 ·
all four entry points return exit 0 for `--version`. mypy strict reports 38 pre-existing
errors in untouched business code (`gate.config.*`, `_print_report`); they are not part of the gate.

## Relation to pyside-orbit

`pyside-orbit` is a runtime QML component library; `nova-idd` is a development-time gate. They are deliberately separate: orbit requires Qt, while a gate must run in pure-Python repos and headless CI; a gate must exist before the code it governs; and putting IDD inside orbit would force the other five repos to depend on orbit — breaking orbit's own layering guard.

orbit is the first governed subject: its L2 contracts can be derived from `api/orbit-api-*.json`, and its `check_all` plus layering guard become acceptance items of the L4 intent.

## Contract token syntax

```text
signal      Facade.busyChanged()
slot        Facade.commitAll()
property    Facade.dirtyCount -> int
method      Repo.page(limit, offset)
class       NovaDatabase(object)
export      NovaDatabase
qmlproperty NovaSegmented.modelValue -> var
qmlsignal   NovaSegmented.valueChanged(var value)
```

## Docs

- Source of truth: [`docs/IDD_ENTERPRISE.md`](docs/IDD_ENTERPRISE.md) (Chinese, 15 sections: criteria tables, anti-pattern list, SOP)
- Templates: `nova-idd template --level L1..L5`
- Review checklist: `nova-idd template --checklist`

## Version note

`0.1.0` was the desktop template scaffold. `0.2.0` (2026-12-09) redefined the library as the IDD gate toolchain.
`0.3.0` is the current version (entry-point dual mode + facade docs). `pyproject.toml` and
`nova_idd.__about__` are kept in sync by a gate check. Publishing is a decision made by the maintainer.

## License

MIT License.
