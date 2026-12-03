# 2026-12-03 历史回顾显示修订后的内容

## 范围
用户要求历史回顾改为修订后的内容。决定见 ADR-0039。

## 改动
- `app/api/content.py`：新增 `review_release_id`。
- `app/api/practice.py`：已结束会话的单元 `release_id`、解析与听力原文取回顾版本。
- `app/api/mock_exam.py`：成绩页 `release_id` 与题型名称、解析、听力原文取回顾版本。
- 接口结构、Schema、前端未改。同步更新 AGENTS、business-rules、decisions 索引。

## 测试
- 新增 `tests/test_review_revision.py` 4 项（结束后切换、进行中不变、答案键变化回退、模考）。实现前切换用例失败。
- 后端全量 379 passed、2 skipped（真实 PG 测试库）；`ruff check app tests alembic` 通过。
- 生产只读验证：N2 2025-12 旧版与当前版本的（单元、题、选项、正确项）差异 0 行，满足切换条件。
- 未做：浏览器验收、前端测试（未改前端）、部署。未覆盖用例：当前版本下架时回退。
