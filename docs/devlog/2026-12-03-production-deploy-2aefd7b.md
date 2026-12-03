# 2026-12-03 线上部署：题目图片显示 + N2 2026年7月校准

用户授权（「部署吧」）。未合并 `main`、未推送。

## 过程（顺序：前端 → API → 内容）
- 部署前无进行中的计时考试阶段。
- 学生端 web release `20261203T103449`（脚本沿用旧 assets）。回滚：`web/current` 指回 `releases/20261202T063414`。
- API 镜像 `nhg-manabi-v2-api:2aefd7b`，无迁移；相对 `bbafba2` 后端仅题目图片改动。备份 `backups/deploy/pre-2aefd7b.dump`（`pg_restore -l` 可读，未演练恢复）、`.env.pre-2aefd7b`。回滚：`IMAGE_TAG` 改回 `bbafba2`。
- 内容 `JLPTGO-N2-2026-07-r4`：导入前确认生产当前版本即源版本，暂存哈希与本地一致后发布。

## 验收
- API healthy、本机 `/health` 200、日志无 error/traceback；公网 `/study`、`/study/exams`、入口脚本 200。
- 公网第70题返回 `image_asset_ids`，图片 200（image/png），选项为「ハオさん」，匿名响应无答案与解析；该卷模考可用。
- 未做：登录后练习/模考/回顾页面与手机宽度的浏览器验收。
