# 数据采集治理中心

对接多源异构数据，提供采集配置、调度、校验、去重、转换与批次追踪的数据采集治理平台

这是一个前后端分离的管理平台：前端 Vue 3 + Vite + TypeScript，后端 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/            每个业务模块一个页面
│   ├── src/api/              统一请求封装
│   ├── src/stores/           会话与筛选状态
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/          每个业务模块一组接口
│   ├── app/services/         业务规则与状态流转
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 采集配置 | `crawler_config` | 采集任务 | 任务名称、目标URL、解析模板 |
| 数据源 | `data_source` | 接入源 | 源标识、源名称、接入协议 |
| 调度策略 | `fetch_schedule` | 调度计划 | 调度名称、绑定任务、cron表达式 |
| 限速守护 | `rate_guard` | 限速规则 | 规则名称、绑定任务、每秒上限 |
| 字段映射 | `field_mapper` | 映射规则 | 规则名称、源字段路径、目标字段名 |
| 解析规则 | `parse_rule` | 解析模板 | 模板名称、数据格式、解析器类型 |
| 质量审计 | `quality_audit` | 审计规则 | 规则名称、绑定任务、校验维度 |
| 去重引擎 | `dedup_engine` | 去重策略 | 策略名称、唯一键组合、时间窗口 |
| 批次登记 | `batch_registry` | 采集批次 | 批次编号、绑定任务、采集时间 |
| 异常处理 | `error_handler` | 异常记录 | 异常类型、绑定批次、错误码 |
| 数据重采 | `data_retry` | 重采任务 | 重采编号、关联批次、失败原因 |
| 采集监控 | `collection_monitor` | 监控指标 | 指标名称、绑定任务、采集周期 |
| 转换流水线 | `transform_pipeline` | 转换步骤 | 步骤序号、步骤名称、输入字段 |
| 归档存储 | `archive_store` | 归档记录 | 归档编号、数据来源、归档时间 |
| 字段标准化 | `field_standard` | 标准定义 | 标准名称、字段标识、数据类型 |
| 接口适配 | `api_adapter` | API配置 | 配置名称、端点URL、请求方法 |
| 增量追踪 | `incremental_tracker` | 增量游标 | 游标名称、绑定任务、增量字段 |
| 结果导出 | `result_export` | 导出任务 | 导出名称、数据范围、导出格式 |
| 血缘图谱 | `lineage_graph` | 血缘关系 | 关系ID、上游节点、下游节点 |
| 模板管理 | `template_mgr` | 采集模板 | 模板名称、模板分类、适用场景 |

## 约定

- 每个模块的前端页面在 `frontend/src/views/<模块>/index.vue`，后端接口在
  `backend/app/routers/<模块>.py`，业务规则在 `backend/app/services/<模块>.py`。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 转换流水线 → 结果导出：关系清单

转换流水线页的「导出关系清单」不再直接下载临时 CSV，而是发起一笔**关系清单**
（编号形如 `REL-0001`），台账统一落在结果导出工作台（`relationship_list`），
转换流水线页与结果导出页读取同一服务单例，编号与状态天然一致：

- `POST /api/transform_pipeline/relationship-lists`：发起清单。请求体带
  `idempotency_key`（也支持 `Idempotency-Key` 头）；同一笔中断重试只记一次，
  回放同一条记录。`policy=freeze`（默认）发起即冻结交付范围并生成 CSV；
  `policy=pending` 先受理，图恢复后经
  `POST /api/transform_pipeline/relationship-lists/{id}/finalize` 冻结。
- `GET /api/transform_pipeline/relationship-lists` 与
  `GET /api/result_export/relationship-lists`：两处同源台账。
- `GET /api/result_export/relationship-lists/{编号或id}/csv`：按清单编号下载
  当次冻结范围的 CSV（`type,id,name,from,to,label,status`，节点行 + 依赖边行），
  内容与工作台记录的范围快照、校验和一致；冻结后补登记的步骤不影响本笔，
  只能进入下一次导出；受理中清单在恢复后冻结时会纳入当时已生效的补登记步骤
  及其完整依赖闭包。
- 取图接口（`GET /api/transform_pipeline`）失败（如 503）时前端进入明确的
  `error` 态（`data-testid="graph-status" data-state="error"`、
  `graph-load-error`、`graph-retry`），页脚显示「加载失败/节点数未知」，
  绝不把失败显示成 0 个节点；只有成功取到空图时才显示「0 个节点」。

本机 Chromium 端到端验收脚本在 `verify/`（`run-scenario.sh <normal503|freeze|interrupt>`），
后端规则测试在 `backend/tests/test_relationship_export.py`。


