# Changelog
所有版本变更记录，遵循 [Semantic Versioning](https://semver.org/) 规范。

## [0.3.0] - 2026-12-10 · 入口直跑兼容 + 门面文档完善

### 🔧 修正
- 按 CSA 明示新增 `src/nova_idd/main.py`，与 nova-gui / nova-ndd 同构（CLI 入口转发，
  `python -m nova_idd.main` 与源文件直跑均可用），满足要求 `main.py` 入口的 apk / 打包工具。
  **不含 Qt/QML**：0.1.0 同名桌面骨架仍是残影，门禁从「按文件名禁止」改为「按内容识别桌面骨架」
  （禁 `PySide6`/`QtQuick`/`QQmlApplicationEngine`/`QGuiApplication`）+「必须转调 CLI」双守卫。
- `__main__.py` / `cli.py` 源文件绝对路径直跑原报 `ImportError: attempted relative import with no known parent package`
  （坑位 104）。两处改为检测 `__package__` 为空时注入 `src` 并走绝对导入；`cli.py` 补直跑执行块。
- `scripts/check_all.py` 增三入口双模式静态守卫 + `cli.py` 执行块守卫 + main.py 内容骨架守卫（35 → 40）；
  `tests/test_cli.py` 增三入口无 `PYTHONPATH`、任意 cwd 直跑回归；README 中英补入口段。
- 判据：pytest **142 passed** · ruff 净 · check_all **40/40 ALL GREEN**；模块 / 源文件直跑 / 控制台脚本
  四种方式 `--version` 均 exit=0。mypy strict 的 38 项存量错误在 `gate.config.*` / `_print_report`，
  与本次改动无关，未擅自扩大范围。
- 版本由 `0.2.0` 升 `0.3.0`（CSA 明示统一升版）；本仓 pyproject 为静态 version 双写，已与 `__about__` 同步改。
- README.md / README_zh.md 双语对齐并完善：补五层意图分级、`snapshot --from-api-json` 派生契约、入口双模式、
  验收判据与版本说明。**零 commit / push / tag / PyPI**（由 CSA 分别发布）。

## [0.2.0] - 2026-12-09

> **身份变更**：0.1.0 是 PySide6 桌面模板骨架（`main.py` + `qml/main.qml`）；
> 0.2.0 起本库是 **IDD 门禁工具链**。0.x 语义允许破坏性调整，且 0.1.0 的
> 骨架从未被任何下游引用，故不保留兼容层（法源 §0.4）。

### ✨ Features

- **门禁 R1–R4**（`nova-idd check`）：覆盖（R1a）、新增需意图（R1b）、签署完整（R2a）、
  封版不可静默改（R2b）、契约新增/移除（R3a/R3b）、结构卫生（R4a）、悬空 covers（R4b）、
  取代链（R4c）。退出码 `0/1/2` 三态，`--json` 输出字段固定。
- **契约快照**（`nova-idd snapshot`）：Python 走 AST 全量提取（`Signal`/`@Slot`/`@Property`/
  公开方法/`__all__`/类），QML 走行级扫描 + **缩进定层**（委托作用域属性不算组件公开面）。
- **覆盖率审计**（`nova-idd audit`）：全库覆盖率、未覆盖 top-20（按体积）、`--fail-under` 发布闸。
- **模板与清单**（`nova-idd new` / `template`）：L1–L5 五份模板 + 评审清单，作为 package-data
  随包分发；`new` 生成后立刻用同一套校验器自检，模板不可能生成过不了门禁的文档。
- **渐进收编**：`_legacy.yaml` 白名单 + `deadline`，只拦增量；`.nova-idd.toml` 可改意图目录与
  豁免目录（拒绝把 `src/` 加进豁免 —— 那是关掉门禁）。
- **双挂载**：`.pre-commit-hooks.yaml` 提供 `nova-idd-check`（pre-commit）与
  `nova-idd-audit`（manual）；CI 用 `check --range` 做权威判定。

### 🐛 修正（相对上游 IDD 方案）

1. 「改代码必须改文档」→ **双向绑定**：`covers` 必须命中真实文件，新增文件必须由本次变更集里的意图覆盖。
2. 「比对代码 diff 与意图 diff」→ **契约快照**：集合运算免疫移动/重排；补上 `Signal` 类属性与 QML 面。
3. 补齐「**明确不做**」：不判语义漂移、不生成代码、不比对实现体（假判据比没判据更伤）。
4. 只挂 pre-commit → **双挂载**，权威在 CI（`--no-verify` 可跳过任何钩子）。
5. 自由文本签名 → **signoff 三段式**（`by`/`at`/`commit`，commit 必须触及本文件或 covers 内文件）。
6. 无层级触发差异 → **L1–L5 触发矩阵**（L5 不参与覆盖判定，只在宪法级变更时动）。
7. 单序号 ID → 全库唯一 + 封版永不复用 + `supersedes` 取代链。
8. 七份模板 → **一份模板源 + 层级裁剪**（校验器与模板同一套段落定义，不会各走各的）。
9. 未考虑存量代码 → **渐进收编**（白名单 + deadline + 覆盖率报表），否则第一天全红即废弃。
10. 与 `check_all` 关系未定 → **正交**：IDD 管变更准入，`check_all` 管仓库状态；冲突时以事实为准。

### 🔥 退场（Breaking，0.x）

- 删除 `src/nova_idd/main.py`、`src/nova_idd/qml/`（桌面骨架，与 nova-gui/nova-ndd 同模板）。
- 依赖 `PySide6` / `openai` / `markdown` **全部移除**，改为零依赖 —— 门禁必须能跑在纯 Python 仓
  与无 GUI 的 CI 容器里。
- 版本号来源由「读 pyproject 回退到元数据」改为 `__about__.py` 单一来源。

### ✅ 验收

- `pytest` **137 passed**（覆盖解析/扫描/四条规则/CLI/模板自洽/glob/变更集）。
- `scripts/check_all.py` 自守门禁全绿（模板六件、零第三方 import、入口声明、版本三方一致、
  打包含模板、判据有回归、无残影）。
- 端到端（真 git 仓）：无意图新增 → R1a 拦截；补 final 意图 → 放行；新增公开方法 → R3a 拦截；
  静默改封版意图 → R2b 拦截；追加变更记录 + 升 revision → 放行；`audit` 覆盖率 100%。

### ⚠️ Notes

- 未 commit / 未打 tag / 未上传 PyPI，发布须明示。
- `nova-idd` 0.1.0 已在 PyPI（模板骨架），0.2.0 为身份变更后的首个正式版。

## [0.1.0] - 2026-12-08
### ✨ Features
- 初始版本发布，搭建完整的企业级工程骨架。
- 完成 PyPI 和 GitHub 的发版流水线配置。
