# 2026-12-02 会话 03、04 上线（生产导入并公开）

用户明确说「上线吧」，沿用此前授权的 `ssh manabi`。**只导入内容，没有改代码、镜像、迁移或前端。** 线上 API 仍是 `dccda8c`，web 仍是 `20261202T063414`。

## 过程

- 部署前备份：`/opt/nhg-manabi-v2/backups/deploy/pre-dialogue-0304.dump`（约 20 MB，`pg_restore -l` 可读，权限 600）。
- 将 `dialogue-03.json`、`dialogue-04.json` 复制进 API 容器，先 dry-run（生产原有 01、02 两篇 published；dry-run 仅 created 03、04，01、02 不变），再 `python -m app.dialogue_import … --apply --publish`。
- 结果：生产 `dialogues` 现为 01–04 四篇均 published；重跑 dry-run 为 unchanged（幂等）。临时文件已从容器和服务器 `/tmp` 删除。

## 验收

公网 `/study/dialogue`、`/api/exams` 为 200；匿名访问 `/api/dialogues` 为预期的 401。**未做登录后的列表与详情页浏览器验收**，也未在真机查看。

## 未核对（上线前用户未逐项复核）

读音、语法讲解、中文翻译未经人工核对；转写的还原判断（见 `2026-12-02-dialogue-03.md`、`2026-12-02-dialogue-04.md`）未逐条确认。内容是改编自真实会议的虚构对话，人名与对象名均已改写。

## 回滚

下架：把对应行 `status` 改回 `draft`（无管理端界面，需直接改库）；或从备份恢复。
