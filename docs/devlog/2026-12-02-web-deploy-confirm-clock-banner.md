# 2026-12-02 学生端部署：听力确认页时钟与提示条样式

用户授权部署后合并 `main` 并推送。部署提交 `1d0cc9c`（含 `fb84559` 听力确认页显示完整时限、`1d0cc9c` 去掉 mock-banner 背景），仅学生端静态文件（`deploy/prod/release-frontend.sh web`），API、管理端、数据库未动。

- web release `20261202T063414`（沿用旧 assets）；`nginx -t` 通过。回滚：把 `/opt/nhg-manabi-v2/web/current` 指回 `20261202T060839`。
- 公网冒烟：`/study`、`/api/exams`、管理端首页均 200。
- 未验证：线上听力确认页与提示条的实际显示、真机；本地只做了类型检查、416 单测与构建。
- 部署成功后，用户已授权，`develop` 快进合并到 `main` 并推送 `develop`、`main`（见 `progress.md`）。
