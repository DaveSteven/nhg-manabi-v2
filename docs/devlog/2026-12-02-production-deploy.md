# 2026-12-02 线上部署：视觉修复与认证限流

用户授权（「一起发吧」）通过 `ssh manabi` 部署 `develop` 提交 `dccda8c`（含 `d68524f` 视觉修复、`dccda8c` 限流）。未推送、未合并 `main`。

## 过程

- 本地构建 web、admin 静态产物与 `linux/amd64` API 镜像 `nhg-manabi-v2-api:dccda8c`（构建上下文为仓库根目录，`-f backend/Dockerfile`），经 `docker save | ssh docker load` 传到服务器。
- 本次**无迁移**。部署前仍做了 `pg_dump -Fc`：`/opt/nhg-manabi-v2/backups/deploy/pre-dccda8c.dump`（约 20 MB，`pg_restore -l` 可读，权限 600）；`.env.pre-dccda8c`、`compose.yml.pre-dccda8c` 为旧配置备份。
- 服务器 `compose.yml` 替换为仓库版本（新增 `TRUST_PROXY_HEADERS=true`），`.env` 的 `IMAGE_TAG` 由 `ce2ea0c` 改为 `dccda8c`，`docker compose up -d api`。
- web release `20261202T060839`、admin release `20261202T060843`（脚本沿用旧 assets）；`nginx -t` 通过。回滚：`IMAGE_TAG` 改回 `ce2ea0c` 并恢复 `compose.yml.pre-dccda8c`；前端把 `current` 指回上一目录（web `20261201T053051`、admin `20261129T223000-ce2ea0c`）。

## 验收

- API 容器 healthy，容器内 `TRUST_PROXY_HEADERS=true`，本机 `/health` 200。
- 公网：`/study`、`/api/exams`、管理端首页均 200。
- 限流实测：对管理端登录用不存在的用户连发 12 次，前 10 次 401，之后 429，并带 `Retry-After`（298 秒）。说明限流按真实客户端 IP 计数，而非全站共用一个桶。探测只用了不存在的用户名，未触碰任何真实账号；探测所用 IP 的管理端登录被限 5 分钟。

## 未验证

登录后的学生端页面（继续练习卡新文案、文字色）、真机与跨浏览器视觉、邮件找回密码被限流时的前端提示、学生端登录限流的线上行为（仅验了管理端登录）。
