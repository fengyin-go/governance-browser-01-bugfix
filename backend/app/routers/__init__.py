"""业务模块路由汇总。

这里统一按别名导入再暴露 ROUTERS：模块名有可能和内置名撞车（某个业务模块就叫 dict、list
这种名字时），按名字直接 import 会把内置类型覆盖掉，函数注解在运行时求值就会报
'module' object is not subscriptable。
"""
from __future__ import annotations

from app.routers import crawler_config as router_crawler_config
from app.routers import data_source as router_data_source
from app.routers import fetch_schedule as router_fetch_schedule
from app.routers import rate_guard as router_rate_guard
from app.routers import field_mapper as router_field_mapper
from app.routers import parse_rule as router_parse_rule
from app.routers import quality_audit as router_quality_audit
from app.routers import dedup_engine as router_dedup_engine
from app.routers import batch_registry as router_batch_registry
from app.routers import error_handler as router_error_handler
from app.routers import data_retry as router_data_retry
from app.routers import collection_monitor as router_collection_monitor
from app.routers import transform_pipeline as router_transform_pipeline
from app.routers import archive_store as router_archive_store
from app.routers import field_standard as router_field_standard
from app.routers import api_adapter as router_api_adapter
from app.routers import incremental_tracker as router_incremental_tracker
from app.routers import result_export as router_result_export
from app.routers import lineage_graph as router_lineage_graph
from app.routers import template_mgr as router_template_mgr

ROUTERS = [router_crawler_config, router_data_source, router_fetch_schedule, router_rate_guard, router_field_mapper, router_parse_rule, router_quality_audit, router_dedup_engine, router_batch_registry, router_error_handler, router_data_retry, router_collection_monitor, router_transform_pipeline, router_archive_store, router_field_standard, router_api_adapter, router_incremental_tracker, router_result_export, router_lineage_graph, router_template_mgr]
