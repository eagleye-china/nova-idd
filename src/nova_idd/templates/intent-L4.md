---
id: {{ID}}
level: L4
title: "{{TITLE}}"
status: draft
owner: {{OWNER}}
revision: 1
covers:
{{COVERS}}
depends: []
signoff:
  by: ""
  at: ""
  commit: ""
review:
  by: ""
  at: ""
---

# {{ID}} · {{TITLE}}

## 目标

<!-- 这条工程意图锁住哪条架构约束？违反它会导致什么后果？ -->

## 边界

- 能：约束 层之间的依赖方向与数据流向
- **不能**：不规定具体实现细节（那是 L1/L2 的事）
  <!-- L4 只管「谁能依赖谁」「谁能写什么」，不管函数怎么写。 -->

## 契约

### 依赖方向（单向，不可逆）

```text
db  ←  repositories  ←  models / workers  ←  bridge  ＋  runtime
        唯一知道连接串    唯一写 SQL        只编排        异常现场
```

| 层 | 唯一职责 | 禁止 |
|---|---|---|
| `db/` | 连接、事务、迁移 | 不得出现业务表名 |
| `repositories/` | 写 SQL、审计 | 不得 import Qt 控件 |
| `models/` | 数据视图模型 | 不得 import db |
| `bridge/` | 编排用例 | 不得写 SQL |
| `runtime/` | 异常兜底 | 不得依赖业务 |

### 生成物

- `api/*.json`、`qml/qmldir`、`docs/api/*` 为生成物，**禁止手改**；改源头后重跑生成链。

## 质量基线

| 项 | 基线 | 如何验证 |
|---|---|---|
| 依赖方向 | 越层即失败 | AST 静态扫描（`test_enterprise_layering.py`） |
| 门禁 | `check_all` 全绿 | 跑脚本 |
| 生成物一致 | 重跑生成链后 git diff 为空 | CI 比对 |

## 取舍与降级

- 放弃 ，因为
  <!-- 必填非空。架构级的取舍最贵，必须写下来。 -->

## 验收

- [ ] 分层守卫全绿（AST 扫描无越层 import）
- [ ] `check_all` 全绿
- [ ] 生成链重跑后 diff 为空

## 红线

- 任何层不得反向依赖上层（环依赖 = 架构崩塌的第一步）
- 不得在 `db/` 之外出现连接串字面量

## 变更记录

- {{DATE}} 首次起草。
