# 2026-12-03 线上部署：回顾显示修订内容（仅 API）

用户授权（「部署吧」）。部署 `develop` 提交 `a06aab1` 的 API 镜像（含 ADR-0039，以及此前未上线的 ruff 清理）。前端、admin、迁移、compose 未改。未推送、未合并 `main`。

## 过程
- 本地构建 `linux/amd64` 镜像，容器内导入冒烟通过；`docker save | ssh docker load`。
- 备份：`backups/deploy/pre-a06aab1.dump`（约 20 MB，`pg_restore -l` 可读，600；未做恢复演练）、`.env.pre-a06aab1`。
- `.env` 的 `IMAGE_TAG` `dccda8c` → `a06aab1`，`docker compose up -d api`。
- 回滚：`IMAGE_TAG` 改回 `dccda8c` 后 `docker compose up -d api`（无迁移，数据无需回滚）。

## 验收
- API healthy，`/health` 200，启动日志无 error/traceback；公网 `/study`、`/api/exams`、试卷详情 200，匿名访问成绩接口 401。
- 容器内只读验证：用户指出的模考会话（作答版本 revision 1）回顾取 revision 2，解析为订正版，作答记录仍在。
- 未做：登录后的浏览器与真机验收。
