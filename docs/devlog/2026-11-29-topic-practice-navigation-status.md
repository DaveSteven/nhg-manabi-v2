# 专项练习导航文案与题号状态

日期：2026-11-29

## 范围与结论

本次只调整学生端专项练习的 Unit 导航文案、题号状态及相应 UI 规范；未修改 API、数据库、抽样、草稿保存、跳题、提交确认或结果计算。无需求/架构变化，不新增 ADR。

## 改动

- 专项练习按 Unit 的真实题数决定导航文案：单题使用「上一题 / 下一题」，多题 Unit 使用「上一组 / 下一组」；最后一个 Unit 保持「完成并提交练习」。来源 Unit 即使是 passage，只含一题时也不再称「篇」或「组」。Quick Practice 仍按试卷结构使用题 / 组 / 篇，不受影响。
- 判题前题号状态分离：完整作答为浅品牌色 `#F8D7E1` 且无对勾，当前 Unit 用 `#B8486A` 强调，未答保持中性。
- 即时反馈会话只对已正式提交的 Unit 请求既有反馈，并按真实结果显示绿色 `✓`、红色 `✗` 或中性未答；统一反馈在整次正式提交前仍不请求反馈、不显示正误。
- 更新 `practice-interactions.md` 与 `design-system.md`，记录文案、颜色、判题门控和无障碍要求。
- 回归用例补充真实多题组 / 单题之间的导航文案，以及判题前未答、已答、当前题无正误图标状态。

## 实际测试

- `pnpm -F web exec vitest run app/features/practice/UnifiedPractice.test.tsx app/features/practice/PracticePage.test.tsx`：通过，2 files / 22 tests。
- `pnpm -F web typecheck`：通过。
- `pnpm -F web test`：通过，46 files / 398 tests。输出仍包含既有 MSW 未匹配请求、连接拒绝和 happy-dom AbortError 噪声，但无失败用例。
- `pnpm -F web build`：通过；预渲染、SPA noindex 与凭据泄漏检查均通过。构建有既有 React Router future flag 与第三方 Zod 注释警告。
- `git diff --check`：提交前执行，结果见本次提交。

未执行：后端测试（无后端改动）、数据库迁移验证（无 Schema 变更）、真实浏览器与跨浏览器视觉验收。颜色和响应式实际观感仍需浏览器目检。
