"""接口出入参模型：列表分页、动作结果与各模块的明细结构。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    """登记或修改一条业务记录时提交的字段集合。"""

    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    """状态动作使用独立契约，避免与登记的 values 载荷混用。"""

    action: str
    remark: str | None = None


class RelationshipIssuePayload(BaseModel):
    """转换流水线发起关系清单的请求体。

    idempotency_key 由发起端为「同一笔办理」生成并在中断重试时复用；
    node_ids 为当前图上采用的节点（不传表示全图）；policy=freeze 在发起时
    冻结交付范围，policy=pending 则等图恢复后 finalize 再冻结。
    """

    idempotency_key: str | None = None
    node_ids: list[int] | None = None
    policy: str = "freeze"
    note: str | None = None



class CrawlerConfigEntry(BaseModel):
    """采集任务明细结构。"""

    field_0: str | None = None  # 任务名称
    field_1: str | None = None  # 目标URL
    field_2: str | None = None  # 解析模板
    field_3: str | None = None  # 采集频率
    field_4: str | None = None  # 超时阈值
    field_5: str | None = None  # 重试上限
    field_6: str | None = None  # 数据源标识

class DataSourceEntry(BaseModel):
    """接入源明细结构。"""

    field_0: str | None = None  # 源标识
    field_1: str | None = None  # 源名称
    field_2: str | None = None  # 接入协议
    field_3: str | None = None  # 连接参数
    field_4: str | None = None  # 认证方式
    field_5: str | None = None  # 数据格式
    field_6: str | None = None  # 字符编码

class FetchScheduleEntry(BaseModel):
    """调度计划明细结构。"""

    field_0: str | None = None  # 调度名称
    field_1: str | None = None  # 绑定任务
    field_2: str | None = None  # cron表达式
    field_3: str | None = None  # 并发数
    field_4: str | None = None  # 批次窗口
    field_5: str | None = None  # 优先级
    field_6: str | None = None  # 生效时段

class RateGuardEntry(BaseModel):
    """限速规则明细结构。"""

    field_0: str | None = None  # 规则名称
    field_1: str | None = None  # 绑定任务
    field_2: str | None = None  # 每秒上限
    field_3: str | None = None  # 突发容量
    field_4: str | None = None  # 冷却时长
    field_5: str | None = None  # 熔断阈值
    field_6: str | None = None  # 降级策略

class FieldMapperEntry(BaseModel):
    """映射规则明细结构。"""

    field_0: str | None = None  # 规则名称
    field_1: str | None = None  # 源字段路径
    field_2: str | None = None  # 目标字段名
    field_3: str | None = None  # 数据类型
    field_4: str | None = None  # 转换函数
    field_5: str | None = None  # 默认值
    field_6: str | None = None  # 是否必填

class ParseRuleEntry(BaseModel):
    """解析模板明细结构。"""

    field_0: str | None = None  # 模板名称
    field_1: str | None = None  # 数据格式
    field_2: str | None = None  # 解析器类型
    field_3: str | None = None  # 提取表达式
    field_4: str | None = None  # 嵌套层级
    field_5: str | None = None  # 数组展开
    field_6: str | None = None  # 多值分隔符

class QualityAuditEntry(BaseModel):
    """审计规则明细结构。"""

    field_0: str | None = None  # 规则名称
    field_1: str | None = None  # 绑定任务
    field_2: str | None = None  # 校验维度
    field_3: str | None = None  # 阈值条件
    field_4: str | None = None  # 采样比例
    field_5: str | None = None  # 违规动作
    field_6: str | None = None  # 告警渠道

class DedupEngineEntry(BaseModel):
    """去重策略明细结构。"""

    field_0: str | None = None  # 策略名称
    field_1: str | None = None  # 唯一键组合
    field_2: str | None = None  # 时间窗口
    field_3: str | None = None  # 去重粒度
    field_4: str | None = None  # 冲突解决
    field_5: str | None = None  # 保留策略
    field_6: str | None = None  # 索引字段

class BatchRegistryEntry(BaseModel):
    """采集批次明细结构。"""

    field_0: str | None = None  # 批次编号
    field_1: str | None = None  # 绑定任务
    field_2: str | None = None  # 采集时间
    field_3: str | None = None  # 记录数
    field_4: str | None = None  # 成功数
    field_5: str | None = None  # 失败数
    field_6: str | None = None  # 校验状态

class ErrorHandlerEntry(BaseModel):
    """异常记录明细结构。"""

    field_0: str | None = None  # 异常类型
    field_1: str | None = None  # 绑定批次
    field_2: str | None = None  # 错误码
    field_3: str | None = None  # 错误详情
    field_4: str | None = None  # 发生时间
    field_5: str | None = None  # 重试次数
    field_6: str | None = None  # 处置结果

class DataRetryEntry(BaseModel):
    """重采任务明细结构。"""

    field_0: str | None = None  # 重采编号
    field_1: str | None = None  # 关联批次
    field_2: str | None = None  # 失败原因
    field_3: str | None = None  # 重采策略
    field_4: str | None = None  # 保留范围
    field_5: str | None = None  # 覆盖模式
    field_6: str | None = None  # 重采状态

class CollectionMonitorEntry(BaseModel):
    """监控指标明细结构。"""

    field_0: str | None = None  # 指标名称
    field_1: str | None = None  # 绑定任务
    field_2: str | None = None  # 采集周期
    field_3: str | None = None  # 成功率
    field_4: str | None = None  # 平均耗时
    field_5: str | None = None  # 数据量
    field_6: str | None = None  # 健康评分

class TransformPipelineEntry(BaseModel):
    """转换步骤明细结构。"""

    field_0: str | None = None  # 步骤序号
    field_1: str | None = None  # 步骤名称
    field_2: str | None = None  # 输入字段
    field_3: str | None = None  # 转换逻辑
    field_4: str | None = None  # 输出字段
    field_5: str | None = None  # 依赖步骤
    field_6: str | None = None  # 失败策略

class ArchiveStoreEntry(BaseModel):
    """归档记录明细结构。"""

    field_0: str | None = None  # 归档编号
    field_1: str | None = None  # 数据来源
    field_2: str | None = None  # 归档时间
    field_3: str | None = None  # 存储路径
    field_4: str | None = None  # 压缩算法
    field_5: str | None = None  # 保留天数
    field_6: str | None = None  # 校验和

class FieldStandardEntry(BaseModel):
    """标准定义明细结构。"""

    field_0: str | None = None  # 标准名称
    field_1: str | None = None  # 字段标识
    field_2: str | None = None  # 数据类型
    field_3: str | None = None  # 格式约束
    field_4: str | None = None  # 枚举范围
    field_5: str | None = None  # 精度要求
    field_6: str | None = None  # 空值策略

class ApiAdapterEntry(BaseModel):
    """API配置明细结构。"""

    field_0: str | None = None  # 配置名称
    field_1: str | None = None  # 端点URL
    field_2: str | None = None  # 请求方法
    field_3: str | None = None  # 认证令牌
    field_4: str | None = None  # 分页策略
    field_5: str | None = None  # 响应格式
    field_6: str | None = None  # 限速配置

class IncrementalTrackerEntry(BaseModel):
    """增量游标明细结构。"""

    field_0: str | None = None  # 游标名称
    field_1: str | None = None  # 绑定任务
    field_2: str | None = None  # 增量字段
    field_3: str | None = None  # 上次水位
    field_4: str | None = None  # 当前水位
    field_5: str | None = None  # 增量方式
    field_6: str | None = None  # 偏移量

class ResultExportEntry(BaseModel):
    """导出任务明细结构。"""

    field_0: str | None = None  # 导出名称
    field_1: str | None = None  # 数据范围
    field_2: str | None = None  # 导出格式
    field_3: str | None = None  # 字段筛选
    field_4: str | None = None  # 批次过滤
    field_5: str | None = None  # 分片大小
    field_6: str | None = None  # 创建时间

class LineageGraphEntry(BaseModel):
    """血缘关系明细结构。"""

    field_0: str | None = None  # 关系ID
    field_1: str | None = None  # 上游节点
    field_2: str | None = None  # 下游节点
    field_3: str | None = None  # 数据字段
    field_4: str | None = None  # 转换类型
    field_5: str | None = None  # 关系强度
    field_6: str | None = None  # 更新时间

class TemplateMgrEntry(BaseModel):
    """采集模板明细结构。"""

    field_0: str | None = None  # 模板名称
    field_1: str | None = None  # 模板分类
    field_2: str | None = None  # 适用场景
    field_3: str | None = None  # 预置规则
    field_4: str | None = None  # 参数占位
    field_5: str | None = None  # 版本号
    field_6: str | None = None  # 发布状态
