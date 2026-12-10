# nova-idd 🌟

> **意图驱动开发（IDD）门禁工具链 —— 无意图，不代码。零第三方依赖。**

[English](https://github.com/eagleye-china/nova-idd/blob/main/README.md) | **简体中文**

[![PyPI version](https://img.shields.io/pypi/v/nova-idd?color=blue&label=PyPI)](https://pypi.org/project/nova-idd/)
[![Python Version](https://img.shields.io/pypi/pyversions/nova-idd)](https://pypi.org/project/nova-idd/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/eagleye-china/nova-idd/blob/main/LICENSE)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen)](https://github.com/eagleye-china/nova-idd/blob/main/pyproject.toml)

> **在四层范式中的位置**：NDD=念头 · IDD=任务 · **CDD（`nova-gui`）=规则** · `pyside-orbit`=像素。
> IDD 是「有了想法」与「代码可以合入」之间的研发期门禁。

## 这是什么

把「意图文档」从一份写完没人看的散文，变成**一次提交能否进入主干的前置条件**。

```
写意图 → 写代码 → nova-idd check（本地 5 秒） → PR（CI 权威判定） → 封版签署
```

四条铁律，四条可判定的规则：

| 铁律 | 判据 | 违反 |
|---|---|---|
| 意图优先 | 新增代码必须被本次变更集里的意图覆盖（R1b） | 拦截 |
| 不可漂移 | 已封版意图只能追加「变更记录」（R2b） | 拦截 |
| 全量审计 | 封版必须有取舍段 + 验收清单 + 三段式签署（R2a） | 拦截 |
| 意图验收 | 公开面必须与意图契约逐 token 一致（R3） | 拦截 |

## 为什么不是「再写一份规范文档」

- **双向绑定**：不是「改代码要改文档」（`touch` 一个空文件就过闸），而是「代码必须落在某条意图的 `covers` 内，且意图的 `covers` 必须命中真实文件」。
- **契约快照**：不比对 diff（移动/重排会误报），而是把公开面抽成稳定 token 集做集合运算。
- **明说不做**：不判语义漂移（不可判定），不生成代码，不比对实现体。假判据比没判据更伤。
- **双挂载**：`pre-commit` 只做早失败，权威在 CI —— 因为 `--no-verify` 能跳过任何钩子。
- **渐进收编**：存量代码走 `_legacy.yaml` 白名单（带 deadline），只拦增量，不要求一次补 500 份文档。

## 安装

```bash
pipx install nova-idd      # 推荐：隔离环境，任何仓库都能调
# 或
pip install nova-idd
```

零第三方依赖：不需要 Qt，不需要 YAML 库，纯标准库。

## 入口

```bash
nova-idd --help                          # 安装后的控制台脚本（推荐）
python -m nova_idd.main --help           # 模块方式，与 nova-gui / nova-ndd 同构
python -m nova_idd --help                # 包模块方式
python src/nova_idd/main.py --help       # 源文件直跑（apk / 打包入口），无需 PYTHONPATH
python src/nova_idd/__main__.py --help   # 另一 module 入口
python src/nova_idd/cli.py --help        # 同上，直接跑 CLI 模块
```

> `src/nova_idd/main.py` 是 CLI 入口（与 nova-gui / nova-ndd 同构），供要求 `main.py`
> 的 apk / 打包工具使用。**不含任何 Qt/QML** —— 同名但已退场的 0.1.0 桌面骨架不在此列；
> 门禁按内容识别骨架，而非只看文件名。

## 五分钟接入

```bash
# 1. 起草第一条工程意图（L4：分层铁律）
nova-idd new --level L4 --id INT-L4-<Project>Layers-001 \
  --title "<项目>分层铁律" --covers "src/<pkg>/**" --write

# 2. 本地挂 pre-commit（仓库根 .pre-commit-config.yaml）
#    repos:
#      - repo: https://github.com/eagleye-china/nova-idd
#        rev: v0.3.0
#        hooks:
#          - id: nova-idd-check
pre-commit install

# 3. CI 加一步权威判定
nova-idd check --range origin/main...HEAD
```

## 五个命令

| 命令 | 作用 |
|---|---|
| `nova-idd check [--staged\|--range]` | 变更准入判定（R1–R4），退出码 0/1/2 |
| `nova-idd audit [--fail-under 0.8]` | 全库覆盖率报表，可作发布闸 |
| `nova-idd new --level L2 --id ... --covers ...` | 从模板生成意图文档 |
| `nova-idd snapshot <file>` | 导出公开面 token（契约初稿） |
| `nova-idd template --level L2` | 打印模板 / `--checklist` 打印评审清单 |

`snapshot --from-api-json api/xxx.json` 可从 API 冻结文件派生契约初稿（类型记为 `*`，只锁名字不锁类型）。

## 五层意图分级

| 层级 | 粒度 | 典型对象 |
|---|---|---|
| L1 | 单函数 | 解析器、编解码 |
| L2 | 组件 / 工具类 | QML 控件、Service |
| L3 | 业务闭环 | 页面 + 数据层交互 |
| L4 | 系统架构 | 分层、依赖方向、生成物 |
| L5 | 全局哲学 | 研发宪法（不写 covers，全仓生效） |

## 门禁与证据

```bash
python scripts/check_all.py           # 40 项权威门禁，含全量 pytest
python scripts/check_all.py --fast    # pre-commit 早失败路径
```

0.3.0 实测：pytest 142 passed · ruff 净 · `check_all` 40/40 · 四种入口 `--version` 均 exit=0。
mypy strict 报 38 项存量错误，位于未改动的业务代码（`gate.config.*` / `_print_report`），不在门禁判据内。

## 与 pyside-orbit 的关系

`pyside-orbit` 是**运行时组件库**，`nova-idd` 是**研发期门禁**，两者刻意分离：

- orbit 必装 Qt（200 MB 量级），而门禁要能跑在纯 Python 仓与无 GUI 的 CI；
- 门禁必须先于代码存在（无意图不代码），而 orbit 是被治理对象之一；
- orbit 有自己的分层守卫，若把 IDD 塞进去，其余仓库就得反向依赖 orbit。

首个被治理对象就是 orbit：L2 契约可由 `api/orbit-api-*.json` 派生，L4 验收项直接引用它的 `check_all` 与分层守卫。

## 契约 token 语法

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

## 文档

- 法源：[`docs/IDD_ENTERPRISE.md`](docs/IDD_ENTERPRISE.md)（15 节，含判据表、反模式清单、SOP）
- 模板：`nova-idd template --level L1..L5`
- 评审清单：`nova-idd template --checklist`

## 版本说明

`0.1.0` 是桌面模板骨架；`0.2.0`（2026-12-09）将本库重定义为 IDD 门禁工具链；
当前 `0.3.0`（入口双模式 + 门面文档完善）。`pyproject.toml` 与 `nova_idd.__about__`
由门禁守卫保持一致。发布由维护者决策。

## 开源协议

MIT License。

<p align="center"><sub>如果这个项目帮到你，欢迎 <a href="https://ifdian.net/a/eagleye168600">请我喝杯咖啡</a> ☕ —— 完全自愿，不设任何回报。</sub></p>
