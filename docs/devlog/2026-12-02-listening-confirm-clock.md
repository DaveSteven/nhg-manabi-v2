# 2026-12-02 修复听力确认页「本阶段剩余」在点击开始前倒计时

## 问题

用户截图：模考听力确认页（点「确认开始听力考试」之前）的「本阶段剩余」显示 `49:55`，并在走。ADR-0024 规定听力阶段确认前不计时。

## 原因

只是显示问题，服务端并没有计时：状态接口在确认前本就返回完整时限。顶栏已按 `phase.duration_seconds` 显示完整时间，但 `ExamPhaseBody` 给 `ListeningConfirm` 传的是客户端实时倒计时 `remaining`，该值由服务端返回的 `expires_at` 推算，因此会在页面上逐秒减少。

## 改动

- `ExamPhaseBody.tsx`：确认页的 `remaining` 改传 `phase.duration_seconds`（与顶栏一致）。
- `MockExam.test.tsx`：新增回归测试，服务端报告还剩 2995 秒、录音未开始时，确认页显示 `50:00` 且 1.5 秒后仍是 `50:00`。修复前该测试得到 `49:55`，已先复现。

## 实际执行的测试

| 命令 | 结果 |
|---|---|
| web 新测试修复前 | 失败（Expected 50:00，Received 49:55） |
| web `pnpm typecheck` | 通过 |
| web `pnpm test` | 47 文件 / 416 passed |

未执行：浏览器实测、点击确认后计时是否从完整时限开始的线上复核（逻辑未改）、Playwright。**未部署**，线上仍是旧行为。
