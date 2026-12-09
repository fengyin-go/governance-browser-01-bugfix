# 关系清单故障修复 —— Chromium 验收脚本

本目录是本次修复的独立验收脚本（不属于 `frontend/tests`，不会被
`playwright test` 的 testDir 收集）。它使用 `frontend/node_modules` 里的
playwright-core 驱动系统 Chromium（`/usr/bin/chromium`）。

## 前置

- 后端依赖已安装：`/workspace/backend/.venv`（`pip install -r requirements.txt`）
- 前端依赖已安装：`/workspace/frontend/node_modules`
- 前端 dev server 在 `http://127.0.0.1:5173`（或先 `npm run build && npm run preview`
  起在 `http://127.0.0.1:4173`，vite 已配置 `/api` 代理）

## 运行

```bash
# 每个场景都会重启一个干净种子状态的后端（8000）
bash /workspace/verify/run-scenario.sh normal503          # 5173 dev
bash /workspace/verify/run-scenario.sh freeze            # 冻结范围优先级
bash /workspace/verify/run-scenario.sh interrupt         # 中断重试 + 补登记 + 恢复
bash /workspace/verify/run-scenario.sh normal503 http://127.0.0.1:4173  # 生产构建
```

下载的 CSV 与失败诊断写入 `/tmp/rel-acceptance/downloads/<场景>/`，
后端日志在 `/tmp/rel-acceptance/backend-<场景>.log`。

## 覆盖的验收点

- `normal503`：三节点图正常发起 REL-0001 并在流水线页/结果导出页按编号下载一致 CSV；
  取图接口经 Playwright 路由连续两次返回 503，页面始终处于 `error` 态、
  文案与页脚明确区分「加载失败」与「0 个节点」；恢复后用原入口发起 REL-0002。
- `freeze`：先发出三步骤清单后，另页登记第四步并完成测试/启用、依赖第三步；
  原编号 CSV 仍只有冻结的三步与 1→2、2→3；下一笔 REL-0002 才含第四步与 1→2→3→4；
  同幂等键重试只记一笔。
- `interrupt`：首次发起的答复被路由中断（请求不到达服务端），另页登记并启用第四步；
  图恢复后用「重试同一笔」续办，沿用 REL-0001，CSV 含实际采用的四步与完整依赖；
  重开两个页面、多次点选同一编号下载，台账始终只有一笔。

后端单元测试：

```bash
/workspace/backend/.venv/bin/python -m unittest discover -s /workspace/backend/tests
```
