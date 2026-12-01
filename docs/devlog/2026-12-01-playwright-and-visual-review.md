# 2026-12-01 接入 Playwright 与首轮视觉评审

## 范围

按用户要求为学生端接入 Playwright，并做一轮视觉评审。**未修改任何应用代码**，评审发现仅记录，修复另行安排。未推送、未部署、未改生产。无架构或产品决策变化，不新增 ADR。

## 改动

- `apps/web`：新增开发依赖 `@playwright/test` 1.65.1、`@types/node`；`pnpm test:e2e`、`pnpm review:shots`。
- `playwright.config.ts` + `e2e/`：Chromium / WebKit × 桌面 1440 / 手机（Pixel 7、iPhone 13 模拟）四个项目；覆盖登录守卫回跳、游客目录、专项统一反馈（草稿刷新恢复、提交前接口无答案字段、未答确认、结果解析）、Quick Practice 提交门控、听力媒体加载与原文门控、主要页面无横向溢出、会话页假名开关。
- `playwright.review.config.ts` + `e2e/review/`：截图脚本（Chromium 375/768/1440，WebKit 375），不是通过/失败测试。产物在 `e2e/.artifacts/`（gitignored，含题库内容）。
- `scripts/e2e_web_api.sh`、`e2e_web_prepare.py`：测试用独立库 `<DB>_pw`（每次删除重建，合成数据）；评审用 `<DB>_review`（从开发库 `pg_dump` 复制，开发库只读）。只删除这两个后缀的库。`e2e_seed_n2.py` 增加 `E2E_DB_SUFFIX`，默认行为不变。邮件密钥置空。
- `vite.config.ts`：Vitest 只收 `app/**`，避免执行 Playwright 用例。
- `pnpm-workspace.yaml`：`@parcel/watcher` 不执行构建脚本。锁文件里 `apps/admin` 的可选 peer `playwright` 随之由 1.59.1 升到 1.65.1。

## 实际执行的测试

| 命令 | 结果 |
|---|---|
| `pnpm test:e2e`（apps/web） | 28 passed |
| `pnpm review:shots` | 脚本完成；记录两处横向溢出（见 F3） |
| 临时探针：选择后立即刷新 / 点导航离开 | 两种情况返回后均未选中，PUT 请求 0 次（见 F2），探针未入库 |
| 其余检查 | 见文末「收尾检查」 |

过程中的问题：本机 `HTTP_PROXY` 导致 Playwright 访问 localhost 超时，配置里已设置 `NO_PROXY`；首轮失败均为用例假设错误，另有一次「答案泄漏」误报（匹配到开发服务器下发的前端源码），断言已限定 `/api/` 路径。

未执行：后端 pytest（未改后端应用代码）、生产构建产物上的 E2E（现跑开发服务器）、严格模考流程、注册/找回密码、管理端、Firefox、真机、听力出声、深色模式、200% 缩放、慢网/断网。手机项目是浏览器模拟，不等于真机。

## 视觉评审发现

样本：开发库副本，N2 2010 年 12 月真题及各学习页面。依据 `design-system.md`、`responsive-design.md`、`practice-interactions.md`、`quick-practice.md`。未使用第三方 Skill。

### 高（行为与规范不符）

- （F1、F2 已于同日修复，见 `2026-12-01-answer-marks-and-draft-flush.md`）
- **F1 即时反馈答错时不显示正确答案**。词汇外的完形、读解、听力截图中只有「✗ 错误」和解析，选项上没有正确项标记。`PracticePage.tsx` 只在答对时加 `option-correct`，`FeedbackView.tsx` 不读 `correct_option_id`（接口 DTO 有该字段）。与 `quick-practice.md`「就地展示对/错/未答、正确答案」和状态矩阵不符。专项结果页（`ReviewQuestion`）显示正常，可复用其标注方式。
- **F2 选择后 0.8 秒内离开会丢草稿**。`useDraftManager` 防抖 800ms，卸载时只清定时器；`flushPending` 无任何调用方，也无 `pagehide` 处理。刷新和站内导航均复现（chromium-desktop，专项统一反馈）。属可靠性问题，非视觉。

### 中（版式缺陷）

- **F3 历年答案分布页 375px 横向溢出 110px**（Chromium、WebKit 一致），页头与背景右侧露出空白。
- **F4 听力原文面板 375px 标题竖排**：「听力原文」被两个开关挤成一字一行。
- **F5 次要文字对比度不足**：`--color-text-muted` #88838A 在页面底色 3.47:1、白底 3.71:1、渐变顶部约 2.9:1，低于设计规范要求的 4.5:1。`--color-text-secondary` 与主色在渐变顶部约 3.8–4.2:1。数值为按色值计算，未逐处核对字号与实际背景。
- **F6 继续练习卡信息缺失**：专项会话标题只显示「进行中的练习」，规范 §6.3 要求优先显示试卷、等级、科目及进度。

### 低（打磨）

- F7 首页标题 375px 换行，末行只剩「试」；规范 §7.2 要求单行。
- F8 试卷详情 375px「問題11」「問題12」折成两行。
- F9 用户中心 375px「字号设置」按钮文字折行。
- F10 练习历史的快速练习记录只显示试卷名，多条无法区分。
- F11 学习概览覆盖率 4/3266 显示「0%」，建议显示「<1%」。

### 观察，需决定或真机确认

- 窄屏吸顶胶囊约占 740px 视口的八分之一并盖住内容；WebKit 截图中底下文字透出明显（可能是无头渲染的模糊效果差异），需真机确认。是否在作答页收起属设计取舍。
- 信息检索图片题在 375px 下表格文字过小，依赖点击放大（放大交互本轮未走查）。

### 表现良好

桌面双栏阅读、专项结果页的正误标注、题型与课程卡片层级、胶囊导航与樱墨配色一致；除 F3 外所查页面无横向溢出。

## 剩余风险

截图只覆盖一套 N2 试卷和账户的少量数据；空状态、错误状态、长列表分页未走查。`<DB>_pw`、`<DB>_review` 两个本地库保留，可删除。

## 收尾检查

| 命令 | 结果 |
|---|---|
| web `pnpm typecheck` | 通过 |
| web `pnpm test` | 46 文件 / 399 passed |
| web `pnpm build` | 通过（含产物检查） |
| web `pnpm test:e2e`（最终复跑） | 28 passed |
| admin `pnpm --filter admin test` | 10 文件 / 53 passed |
| 新脚本 `py_compile`、`sh -n` | 通过 |
| `git diff --check` | 通过 |
