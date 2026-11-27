# 2026-11-27 情景会话第一版实现

## 范围
按 ADR-0033 实现第一版，只在本地；未推送、未部署、未合并 main。

## 改动
- 后端：迁移 `0022_dialogues`；`dialogue_content.py`（校验与白名单）；`dialogue_import.py`（默认 dry-run）；`api/dialogues.py`（登录只读）。
- 前端：导航第六项「会话」；`/study/dialogue`、`/study/dialogue/:dialogueId`（登录后）；振り仮名与中文开关；五个内容 Tab；768–1023px 导航只显示文字。
- `docs/dialogue-drafts/check_dialogue.py` 改为调用后端同一份校验。
- 决定（见 ADR-0033「第一版实现」）：内容原地覆盖、不版本化；中文开关不隐藏题干和句型说明。

## 测试（实际结果）
- 后端 `pytest -q`（真实 PostgreSQL 测试库）：366 passed，2 skipped。
- 迁移在临时库上升级到 head → 降级到 0021（表已删除）→ 再升级（表存在）；临时库已删除。
- web `tsc --noEmit` 通过；`vitest run` 397 passed；`npm run build` 通过。
- 本地开发库升级到 0022，两篇样例 dry-run → `--apply --publish` → 重跑为 unchanged。
- 浏览器（本地 API + dev server）：未登录跳转登录、列表、会话页、开关与偏好保持、句型/问答/中译日 Tab、1280/1024/800/768/375px、手机菜单。走查中发现 800px 导航重叠并已修复，复查 768 与 1024px；375px 页面无横向溢出。控制台的 404 是 `GET /api/mock-exams/current`（无进行中模考的既有响应）。
- 走查用的临时账户与 `.claude/launch.json` 已删除。

## 未执行 / 风险
- 未在 Safari、Firefox、真机验证；`ruby-align` 在不支持的浏览器上假名间距会略有差异。
- 样例读音、语法说明和翻译未完整人工核对，上线前需要核对。
- 本地开发库已是 0022，而 Docker 的 API 镜像是旧的：再次运行 compose 的 migrate 前需 `docker compose up -d --build`。
- 部署时需先执行迁移，再单独授权导入内容。
- 阅读字号设置（ADR-0034）未应用到会话页。
- 无管理端界面；下架需改数据库。

## 追加：本地 Docker 重建（同日）
- `docker compose up -d --build`：api、web 镜像重建，migrate 退出码 0，数据库版本 `0022_dialogues`，两篇样例为 published。
- `localhost:8080`：`/api/dialogues` 未登录 401，`/api/exams` 200，`/study/dialogue` 打开后跳转登录页。未在该环境登录后走查（登录后的页面此前在 dev server 上验证）。未重跑测试（无代码改动）。
- 上文「Docker 镜像是旧的」风险已解除。

## 追加：会话页去掉小节标题（同日，用户决定）
- 对话连续显示，不显示 `sections[].title`；数据格式、导入与接口不变。同步 `page-structure.md`、ADR-0033。
- web `tsc --noEmit` 通过，`vitest run` 397 passed；本地 Docker web 重建，页面返回 200。登录后页面未做浏览器复查；后端无改动，未重跑后端测试。

## 追加：内容格式取消分段（同日，用户决定「原稿也不要分段」）
- `sections[].turns[]` 改为顶层 `turns[]`；校验器拒绝带 `sections` 的文件；接口、前端、测试、两篇草稿（16 / 19 句）、生成提示词、ADR-0033、页面与接口文档同步。格式名仍为 `dialogue-draft-v1`（生产未部署，无需兼容）。
- 实际结果：草稿校验通过；后端 367 passed、2 skipped；web `tsc` 通过、397 passed。
- 本地 Docker 重建，两篇重新导入（库中已无 `sections`）；重启瞬间接口返回过一次 502，重试后 401。登录后页面未做浏览器复查。
