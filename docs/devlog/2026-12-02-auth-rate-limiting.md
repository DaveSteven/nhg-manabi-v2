# 2026-12-02 认证与发信接口 IP 限流（上线硬化第一项）

## 范围

`progress.md`「已知缺口」与 `cutover-plan.md` 都列出「未做 IP 级限流」。本次只做这一项；备份异地副本、V1 备份 cron 清理、发布快照 DB 不可变约束、静态检查工具均**未做**（见文末）。**未部署、未推送、未改服务器。** 新增 ADR-0038。

## 改动

- `backend/app/rate_limit.py`：进程内存滑动窗口，`limit_by_ip` 依赖、`limit_target` 按目标邮箱计数；超限 429 + `Retry-After`；被拒请求不入窗口；键表有 5 万上限；`RATE_LIMIT_ENABLED=false` 可关；`TRUST_PROXY_HEADERS=true` 才信任 `X-Real-IP`。
- 已接入：学生 login / register / verify-email / reset-password / resend-verification / forgot-password、管理端 login。限额与理由见 ADR-0038。
- `tests/conftest.py`：每个测试前后清空计数，避免互相限流。
- 前端：忘记密码与重发验证邮件原本吞掉所有错误，现对 429 显示提示（不泄露账号）；管理端登录对 429 给明确文案。
- `deploy/prod/compose.yml`：api 增加 `TRUST_PROXY_HEADERS=true`（API 只绑 127.0.0.1）；`deploy/prod/README.md`、`docs/development/deployment.md` 同步说明。**生产尚未应用此配置。**

## 实际执行的测试

| 命令 | 结果 |
|---|---|
| backend `pytest`（真实本地 PG，source 根目录 `.env`） | 375 passed, 2 skipped（新增 `test_rate_limit.py` 8 项：窗口/滑动/互相独立/代理头信任/邮箱计数/可关闭/键表上限/路由接线） |
| web `pnpm typecheck`、`pnpm test` | 通过；415 passed（新增忘记密码 429 一项） |
| admin `tsc --noEmit`、`pnpm test` | 通过；53 passed |
| `git diff --check` | 见提交前检查 |

未执行：真实 nginx 后的端到端（`X-Real-IP` 实际取值）、浏览器里看 429 提示、压测、管理端 429 文案的单测（仅一行映射）。

## 剩余风险

- 计数在进程内存，API 重启清零；多进程/多实例部署不共享（ADR-0038 已记）。
- 生产没改：`compose.yml` 的变量需随下次部署生效；若不设置，则按连接对端（容器网络里是 nginx 的地址）计数，等于全站共用一个桶——**部署时必须同时带上该变量**。
- 限额数值是按正常使用估的，未用真实流量校准。

## 上线硬化其余项（未做）

异地备份（需用户定存放位置与凭据）、清理 V1 备份 cron（生产操作）、发布快照 DB 不可变约束（需迁移与受限角色，涉及生产权限）、ruff/mypy、真实邮件与真机验收。
