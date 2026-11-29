# 会话详情页阅读布局

日期：2026-11-29。

范围：学生端会话详情 UI 与规范，不改内容、接口或数据结构。无架构决策变化。

逐轮白色卡片改为说话者窄列与正文列；“あなた”用浅樱底识别。标题、难度、场景与角色归入紧凑页头；Tab 置于阅读设置前，中文译文仍紧随对应日文。窄屏改为上下布局。

检查：`pnpm -F web exec vitest run app/features/dialogue/Dialogue.test.tsx`、`pnpm -F web typecheck`、`pnpm -F web build` 均通过；构建产物检查通过。未运行后端测试（无后端变更）、真实浏览器与跨浏览器视觉验收。测试输出有既有未匹配 MSW 请求噪声。
