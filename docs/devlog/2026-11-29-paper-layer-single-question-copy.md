# 试卷整类练习单题文案

日期：2026-11-29。用户截图显示从试卷详情进入的一类单题练习被称为「组 2 / 下一组」。本次按 Unit 的题数把单题标题、进度、题号可访问名称和下一步改为「题」，多题 Unit 保持「组」；已有明确的试卷「問題N」标签继续保留。作答、保存、提交与反馈逻辑未改；无架构变化。

检查：`pnpm -F web exec vitest run app/features/practice/PracticePage.test.tsx` 15 passed（新增单题整类练习回归），`pnpm -F web typecheck` 与 `pnpm -F web build` 通过。全量前端测试未在本次文案修复后重跑；后端与数据库测试未因这处 UI 文案单独重跑。线上部署验收见 `2026-11-29-production-deploy.md`。
