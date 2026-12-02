# 2026-12-02 服务器备份存本地，并清理 V1 残留

用户指示「先存本地一份，v1 清理掉」，沿用此前部署授权的 `ssh manabi`。无代码、架构变化，不新增 ADR。

## 本地副本

- 位置：`/Users/David/Backups/nhg-manabi-server-20261202/`（目录权限 700，不在仓库内）：`v2-backups/`（每日 `pg_dump` 12 份、切换前备份、部署前备份 2 份、nginx 旧配置，约 303 MB）、`v1-backups/`（V1 最终库 `database-final-v1-20261124T233934.dump` 等，约 26 MB）、两份旧 `compose.yml`。
- 校验：服务器端逐个 `sha256sum`，与本地 19 个 `.dump` 全部一致（0 不一致）。
- **这是一次性的手动拷贝，不是自动异地备份**：之后新增的备份不会自动下来；本机磁盘损坏时本副本也一起丢。

## V1 清理（服务器）

- 删除 `/etc/cron.d/nhg-manabi-backup`（每天 03:35 运行并因 V1 数据库已停而一直失败）。
- 删除已停止的容器 `nhg-manabi-api-1`、`nhg-manabi-db-1`，数据卷 `nhg-manabi_postgres`，镜像 `nhg-manabi-api:latest`，目录 `/opt/nhg-manabi`（含 7 GB V1 素材 `assets/`、`normalized/`、V1 备份）。删前确认已启用的 nginx 站点只指向 `/opt/nhg-manabi-v2`、无容器使用该卷。
- 磁盘占用 24 GB → 17 GB。仓库删除 `deploy/prod/backup-v1.sh`。
- **V1 素材 7 GB 未下载到本地**：当时判断本机已有原始素材（V1 重新上线用的就是本地素材）、v2 媒体在 `/opt/nhg-manabi-v2/media` 另存。若本机没有，则服务器上的这份已无法找回。

## 验收

`nginx -t` 通过；`/study`、`/api/exams`、管理端首页公网 200；v2 api、postgres 容器 healthy，v2 每日备份 cron 仍在。

## 剩余

- 仍无自动异地备份。
- 追加：用户确认后，已删除 `/etc/nginx/sites-available/` 里两份未启用的 V1 站点文件（副本留在服务器 `/opt/nhg-manabi-v2/backups/nginx-v1-sites/`）；启用站点是指向 v2 的软链，`nginx -t` 与公网 200 正常。
- 服务器上旧 v2 镜像（`b98434a`、`d4588c8`、`ce2ea0c`）保留作回滚用。
