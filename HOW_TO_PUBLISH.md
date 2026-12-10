# 🚀 发版手册（Trusted Publishing）

本仓已配置 **OIDC Trusted Publishing**（免密）。GitHub 里不存任何 PyPI Token。

## 0. 版本号只有一个事实源

```
src/nova_idd/__about__.py   ← __version__
pyproject.toml              ← version（必须与上者相同）
CHANGELOG.md                ← 最新 `## [x.y.z]` 段（必须与上者相同）
```

三处不一致时 `scripts/check_all.py` 直接红。不要手改生成物，也不要让 `pyproject`
去读 `__about__`（构建隔离环境下读不到 src）。

## 1. 首次绑定（每个新项目一次）

登录 PyPI → [Publishing 设置](https://pypi.org/manage/account/publishing/) →
**Add a new pending publisher**：

| 字段 | 值 |
|---|---|
| PyPI Project Name | `nova-idd` |
| Owner | `eagleye-china` |
| Repository name | `nova-idd` |
| Workflow name | `publish.yml` |
| Environment name | `pypi` |

## 2. 发版前四道自检

```bash
# ① 自守门禁（模板齐备 / 零依赖 / 入口 / 版本三方一致 / 判据有回归）
python scripts/check_all.py

# ② 测试
python -m pytest -q

# ③ 构建
rm -rf dist build && python -m build

# ④ 解包核对：模板必须真的在 wheel 里
python - <<'PY'
import zipfile
z = zipfile.ZipFile("dist/nova_idd-0.2.0-py3-none-any.whl")
md = [n for n in z.namelist() if n.endswith(".md")]
print("模板:", [n.split("nova_idd/")[-1] for n in md if "templates/" in n])
meta = z.read([n for n in z.namelist() if n.endswith("METADATA")][0]).decode()
print([l for l in meta.splitlines() if l.startswith(("Version:", "Requires-Dist"))])
PY
```

第 ④ 步不可省：`[tool.setuptools.package-data]` 的 glob **不递归**，写错一层就会打出
「CLI 在、模板不在」的空壳包 —— 那种包能装、能 import，一跑 `new` 就崩。
（这是真实踩过的坑：pyside-orbit 0.3.0 曾因 `qml/Nova/Orbit/*` 不递归而只打进去 1 个 QML。）

## 3. 打 tag 发版

```bash
git add -A
git commit -m "chore(release): v0.2.0 — IDD 门禁工具链"
git tag v0.2.0
git push origin main && git push origin v0.2.0     # tag 一推，CI 自动发
```

也可在 GitHub Actions 页面手动触发 `publish.yml`。

## 4. 发版后核对

```bash
pip index versions nova-idd
python -m venv /tmp/idd && /tmp/idd/bin/pip install -q nova-idd
/tmp/idd/bin/nova-idd --version
/tmp/idd/bin/nova-idd template --level L2 | head -5
```

最后一条是真正的验收：**装出来的包，模板要能读出来**。
