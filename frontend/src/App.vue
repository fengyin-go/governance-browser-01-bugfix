<template>
  <div class="app-shell">
    <aside class="app-side">
      <h1 class="app-title">数据采集治理中心</h1>
      <nav class="nav-list">
        <RouterLink v-for="item in navItems" :key="item.path" :to="item.path" class="nav-item">
          {{ item.label }}
        </RouterLink>
      </nav>
    </aside>
    <main class="app-main">
      <header class="app-head">
        <span class="head-desc">对接多源异构数据，提供采集配置、调度、校验、去重、转换与批次追踪的数据采集治理平台</span>
        <span class="head-user">当前值班：{{ store.operator }} · {{ store.shiftLabel }}</span>
      </header>
      <RouterView />
    </main>
  </div>
</template>

<script setup lang="ts">
import { useSessionStore } from '@/stores/session'

const store = useSessionStore()

const navItems = [{ label: "运营概览", path: "/" }, { label: "采集配置", path: "/crawler_config" }, { label: "数据源", path: "/data_source" }, { label: "调度策略", path: "/fetch_schedule" }, { label: "限速守护", path: "/rate_guard" }, { label: "字段映射", path: "/field_mapper" }, { label: "解析规则", path: "/parse_rule" }, { label: "质量审计", path: "/quality_audit" }, { label: "去重引擎", path: "/dedup_engine" }, { label: "批次登记", path: "/batch_registry" }, { label: "异常处理", path: "/error_handler" }, { label: "数据重采", path: "/data_retry" }, { label: "采集监控", path: "/collection_monitor" }, { label: "转换流水线", path: "/transform_pipeline" }, { label: "归档存储", path: "/archive_store" }, { label: "字段标准化", path: "/field_standard" }, { label: "接口适配", path: "/api_adapter" }, { label: "增量追踪", path: "/incremental_tracker" }, { label: "结果导出", path: "/result_export" }, { label: "血缘图谱", path: "/lineage_graph" }, { label: "模板管理", path: "/template_mgr" }]
</script>
