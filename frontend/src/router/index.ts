import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
const CrawlerConfig = () => import('@/views/crawler_config/index.vue')
const DataSource = () => import('@/views/data_source/index.vue')
const FetchSchedule = () => import('@/views/fetch_schedule/index.vue')
const RateGuard = () => import('@/views/rate_guard/index.vue')
const FieldMapper = () => import('@/views/field_mapper/index.vue')
const ParseRule = () => import('@/views/parse_rule/index.vue')
const QualityAudit = () => import('@/views/quality_audit/index.vue')
const DedupEngine = () => import('@/views/dedup_engine/index.vue')
const BatchRegistry = () => import('@/views/batch_registry/index.vue')
const ErrorHandler = () => import('@/views/error_handler/index.vue')
const DataRetry = () => import('@/views/data_retry/index.vue')
const CollectionMonitor = () => import('@/views/collection_monitor/index.vue')
const TransformPipeline = () => import('@/views/transform_pipeline/index.vue')
const ArchiveStore = () => import('@/views/archive_store/index.vue')
const FieldStandard = () => import('@/views/field_standard/index.vue')
const ApiAdapter = () => import('@/views/api_adapter/index.vue')
const IncrementalTracker = () => import('@/views/incremental_tracker/index.vue')
const ResultExport = () => import('@/views/result_export/index.vue')
const LineageGraph = () => import('@/views/lineage_graph/index.vue')
const TemplateMgr = () => import('@/views/template_mgr/index.vue')

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    { path: '/crawler_config', name: 'crawler_config', component: CrawlerConfig },
    { path: '/data_source', name: 'data_source', component: DataSource },
    { path: '/fetch_schedule', name: 'fetch_schedule', component: FetchSchedule },
    { path: '/rate_guard', name: 'rate_guard', component: RateGuard },
    { path: '/field_mapper', name: 'field_mapper', component: FieldMapper },
    { path: '/parse_rule', name: 'parse_rule', component: ParseRule },
    { path: '/quality_audit', name: 'quality_audit', component: QualityAudit },
    { path: '/dedup_engine', name: 'dedup_engine', component: DedupEngine },
    { path: '/batch_registry', name: 'batch_registry', component: BatchRegistry },
    { path: '/error_handler', name: 'error_handler', component: ErrorHandler },
    { path: '/data_retry', name: 'data_retry', component: DataRetry },
    { path: '/collection_monitor', name: 'collection_monitor', component: CollectionMonitor },
    { path: '/transform_pipeline', name: 'transform_pipeline', component: TransformPipeline },
    { path: '/archive_store', name: 'archive_store', component: ArchiveStore },
    { path: '/field_standard', name: 'field_standard', component: FieldStandard },
    { path: '/api_adapter', name: 'api_adapter', component: ApiAdapter },
    { path: '/incremental_tracker', name: 'incremental_tracker', component: IncrementalTracker },
    { path: '/result_export', name: 'result_export', component: ResultExport },
    { path: '/lineage_graph', name: 'lineage_graph', component: LineageGraph },
    { path: '/template_mgr', name: 'template_mgr', component: TemplateMgr },
  ],
})

export default router
