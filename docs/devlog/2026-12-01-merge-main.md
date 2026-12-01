# 合并 develop 到 main

日期：2026-12-01。用户指示「合并到 main」。

- 合并前：`main` = `origin/main` = `1bbae48`，`main` 无独有提交，快进合并。
- 线上对应状态：API 镜像与管理端 `ce2ea0c`，学生端 web release `20261201T053051`（`38b8623`）。`ce2ea0c` 至今 `backend`、`apps/admin`、`deploy` 无差异。
- 本次只有文档改动；检查：`git diff --check`、线上版本与分支差异核对。未重跑测试（代码与 `38b8623` 部署时相同）。
- 遗留：登录后的线上作答与真机验收没有记录结果。未推送远端。
