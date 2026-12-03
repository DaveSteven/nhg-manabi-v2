# 2026-12-03 线上部署：题型归类与名称（迁移 0023 + 6 套内容）

用户授权（「上线」，中途「继续上线」）。未合并 `main`、未推送。

## 过程
- 相对线上 `a06aab1`，后端仅新增迁移 0023。本地构建 `linux/amd64` 镜像 `nhg-manabi-v2-api:bbafba2`。
- 导入前生产当前版本与修复所基于的内容一致。备份 `backups/deploy/pre-bbafba2.dump`（`pg_restore -l` 可读，未演练恢复）、`.env.pre-bbafba2`。
- `IMAGE_TAG` 改为 `bbafba2`，`docker compose up -d api`，迁移 `0022_dialogues` → `0023_reading_type_labels`。
- 6 个包先暂存，content_hash 与本地期望一致后发布；容器临时文件已删。

## 验收
- API healthy，服务器本机 `/health` 200，日志无 error/traceback；公网 `/study`、`/api/exams` 200（公网 `/health` 为 404，本次未改代理配置）。
- 读解/聴解单元与大题不一致 0；词汇错位 0；名称为 中篇 / 长篇；105 套、10647 题；历年卷本地与生产哈希差异 0。
- 未做：浏览器与登录后页面验收。

## 回滚
`IMAGE_TAG` 改回 `a06aab1`（迁移只改字典文字；旧镜像的迁移容器不认识 0023，需先 `alembic downgrade -1`）。内容回滚用上述备份或下架后上架旧版。均未演练。
