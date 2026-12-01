# 提交后标注正确答案；离开页面不丢草稿

日期：2026-12-01。来源：同日视觉评审的 F1、F2。用户要求修复、提交并部署到线上。仅 web 前端改动，后端、数据库、接口未变。无需 ADR。

## 原因

- F1：接口一直返回 `correct_option_id`，两个练习页只在答对时给所选项加绿色，答错或未答时没有任何正确项标记。
- F2：自动保存防抖 800ms，卸载时只清定时器；刷新、跳转前的选择从未发出。

## 改动

- 新增 `PracticeOptions`（`PracticePage`、`UnifiedPractice` 共用）：仅在拿到反馈数据后标注「正确答案」「你的答案」（文字加颜色），选中状态以提交结果为准。
- `useDraftManager`：卸载、`pagehide`、页面隐藏时立即发送未保存选择；同时写本地重试记录，服务端确认后清除；上一请求未返回时排队补发；按选择时所在 Unit 保存；已提交题目不再发送。
- 草稿 PUT 使用 `keepalive`（练习与模考共用同一机制）。
- `useSessionRestore` 设 `gcTime: 0`，返回练习时不用缓存里的旧草稿。
- 规范 `practice-interactions.md` 补一条离开页面时的保存要求。

## 实际执行的检查

| 检查 | 结果 |
|---|---|
| web `vitest run`（连续 5 次） | 47 files / 409 passed |
| web `typecheck`、`build`（含构建检查） | 通过 |
| `pnpm test:e2e`（Chromium、WebKit，桌面与手机模拟） | 36 passed |
| 新增 `draft-leave.spec.ts` 对旧应用代码运行（桌面两浏览器） | 4 failed（符合预期，证明能复现） |
| `pnpm review:shots` 与 375px 反馈截图抽查 | 标注显示正常 |
| 后端、管理端测试 | 未执行（代码未改） |

## 剩余风险

- 离线或请求失败时仍依赖本地重试记录，换设备不生效。
- 慢网下极快地离开又返回，重放记录可能与尚未返回的保存撞版本，出现草稿冲突弹窗（不会静默覆盖）。
- `keepalive` 在不支持的旧浏览器上会被忽略，刷新场景靠重试记录补救。
- 模考页的离开补发未单独做浏览器用例；真机、Firefox 未验收。

## 线上发布

用户授权部署。提交 `294b1e9`，仅学生端静态文件：`deploy/prod/release-frontend.sh web`。与线上 `ce2ea0c` 相比后端、管理端、迁移无变化，API 镜像与数据库未动。

- web `current`：`20261129T223000-ce2ea0c` → `20261201T042338`。回滚：把 `current` 软链指回旧目录。
- 验收：`/study`、`/study/practice`、`/study/exams`、`/login`、`/api/exams` 200，匿名 `/api/dialogues` 401；73 个 JS/CSS 资源与本地构建哈希一致；旧版本资源仍可访问；入口 HTML 为 `no-cache`；API 与数据库容器 healthy。
- Chromium、WebKit 匿名打开首页、试卷目录、登录页，无页面异常和 5xx。
- 未做：真实账号登录后的线上作答验收、真机。
- 发现（原有问题，本次未改）：线上构建的 `VITE_SITE_URL` 为占位域名 `https://jlptgo.example.com`。
- 未推送、未合并 `main`。
