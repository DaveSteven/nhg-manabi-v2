# v2 线上部署：会话与练习文案

日期：2026-11-29。用户授权通过 `ssh manabi` 部署，并明确确认公开两篇现有会话样例。部署代码提交 `ce2ea0c`（`develop`）；未推送、未合并 `main`。

## 范围

- 线上原状态：v2 API 镜像 `b98434a`、数据库迁移 `0021_question_type_labels_zh`、web 发布目录 `20261125T052841`；V1 未作为当前入口。
- 本地构建 web/admin 静态产物和 `linux/amd64` API 镜像 `ce2ea0c`；上传到新发布目录，保留旧目录与旧镜像。
- 迁移升级到 `0022_dialogues`，重启 API；两篇样例先 dry-run 再 `--apply --publish`，结果均为 created/published。样例读音、翻译和内容尚未完整人工核对，结构校验不能替代内容核验。
- web/admin `current` 指向 `20261129T223000-ce2ea0c`，沿用旧资源文件以兼容旧标签页；`nginx -t` 通过后 reload。

## 备份与验收

- 迁移前 `pg_dump -Fc` 保存于服务器 `/opt/nhg-manabi-v2/backups/deploy/pre-32eb3bd.dump`（约 20 MB），在 PostgreSQL 容器中执行 `pg_restore -l` 验证可读。旧 `.env` 备份为 `.env.pre-ce2ea0c`。
- API 容器、PostgreSQL 容器均 healthy；数据库迁移为 `0022_dialogues`、两条会话均为 published；API 进程 `/health` 为 200。
- 公网 `/study`、`/study/dialogue`、`/study/exams`、`/api/exams`、管理端首页均为 200；试卷目录仍有 105 套。匿名访问 `/api/dialogues` 为预期的 401。
- `/api/health` 返回 404，因为健康端点是 `/health`，不作为上线失败指标。
- 未执行真实账号登录后的会话列表/详情浏览器验收、真机或跨浏览器视觉验收。生产 `0022` 迁移未做回滚演练；恢复需先评估迁移后新增会话数据，再使用备份与旧镜像/静态目录。

## 测试

此前会话模块后端 367 passed、2 skipped，并在临时库验证 0022 升降级；本轮部署未重跑后端全量测试。会话前端定向测试、类型检查与构建已通过（见同日 UI 日志）。本轮单题文案定向测试 15 passed，web 类型检查与构建通过；admin 构建通过。未在本轮重跑前端全量测试。
