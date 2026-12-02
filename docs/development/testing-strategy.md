# 分层测试与验收计划

## 测试层级

1. **结构/转换测试**：Canonical 包 manifest 哈希、数目、外键、RichText slot、媒体引用、重跑幂等；不代表语言学正确。
2. **数据库集成测试（真实 PostgreSQL）**：Alembic 空库升级、回滚、唯一约束、复合 FK、事务失败回滚、release 快照不可改写。
3. **API 测试**：登录授权、内容可见性、禁泄漏答案、提交幂等、跨设备版本冲突、错误码契约。
4. **业务单元测试**：完整 Unit 抽样、跨年份 release 绑定、智能随机软配额、统计正确率、错题历史 B。
5. **React 组件/集成测试**：富文本、cloze、选项选择/锁定、音频播放器覆盖、安全渲染、焦点和空状态。
6. **端到端**：从 N2 试卷目录→Unit→提交→复盘，含刷新恢复、跳过题、模考严守时限。

## 已验证的样本基线

| 等级/会期 | Layer | Unit | Question | MediaAsset |
|---|---:|---:|---:|---:|
| N5 2018-07 | 14 | 86 | 91 | 43 |
| N4 2018-07 | 15 | 90 | 98 | 46 |
| N3 2025-12 | 17 | 90 | 101 | 36 |
| N2 2018-12 | 19 | 88 | 103 | 37 |
| N1 2018-12 | 18 | 86 | 105 | 42 |
| **合计** | **83** | **440** | **498** | **204** |

N2 的 **41 显式材料组 + 47 独立单题 → 88 Unit**；真实样本资料见 `architecture/validation-report.md`。旧报告中 `slot_binding.bound` 计数可能不符合实际已绑定结构，修正统计脚本时检查具体 slot 关联，而不是把报表数值当唯一事实。N1/N2 A/B 对比切分仍有 needs_review，不能当成已通过人工复核。

## 数据库验收集合

- 同包重复导入不会产生第二套记录、release 或来源映射。
- `Question` 不能关联不同 release 的 Unit/Option；正确答案必须属于同题。
- 发布门槛验证失败会回滚并保留可诊断导入错误，不能留下半张试卷可见。
- 草稿更新/正式提交相互隔离、重复提交不双记分；`skip` 的 `is_correct=null`。
- 用户最近错→对→skip，历史曾错仍在，最近有效仍对。

## 核心端到端场景

- 同一个练习抽到多个年份 Unit 时，每个 Session Unit 保存确切 release。
- 即时反馈一篇 3 题、只答 2 题，完整提交后解析才显示。
- 中途刷新后恢复题目顺序、选项和已提交锁定状态；服务端故障时显示保存失败。
- 模考刷新不暂停时钟；正确答案/解析不得出现在前端网络响应。
- 正在练习时管理员发布新 release，历史 Session 仍使用旧版内容。
- 手机底部听力播放器不遮住题目提交按钮，图片题 `prompt=null` 正常展示。

## 视觉回归标准

真实文章长度、日文换行、图片缩放、键盘焦点、移动端 360/390px、桌面 1024/1440px、网络慢/离线、浅色/深色（如启用）。不仅快照组件，还须走查整页。

## 浏览器端到端（Playwright，2026-12-01）

前置：本地 PostgreSQL 容器运行、根目录 `.env`、`backend/.venv`；首次执行 `pnpm exec playwright install chromium webkit`（在 `apps/web`）。

- `pnpm test:e2e`：独立库 `<DB>_pw` 每次重建（合成数据），API 8031、前端 5199；Chromium / WebKit × 桌面 / 手机模拟。报告在 `apps/web/e2e/.artifacts/report`。
- `pnpm --filter web review:shots`：把开发库复制到 `<DB>_review`，用真实内容生成多视口截图供人工评审；产物含题库内容，不得提交。
- 尚未覆盖：严格模考、注册与找回密码、管理端、Firefox、真机与听感、生产构建产物、慢网与断网。手机项目是模拟，不能代替真机验收。

## 后端静态检查（ruff，2026-12-02）

`cd backend && .venv/bin/ruff check app tests alembic`（`pip install -e ".[dev]"` 会装 ruff）。配置在 `backend/pyproject.toml`，只启用 pyflakes（F）、bugbear（B）和少量 E 规则，即会抓真实缺陷的那部分；风格类规则不启用，被有意忽略的规则与理由写在配置注释里。`alembic/versions` 与仓库根 `scripts/` 不在检查范围。尚未接入 CI 或提交钩子，也没有 mypy。
