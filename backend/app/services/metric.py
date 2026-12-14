"""分拣指标领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class MetricService(BaseModuleService):
    MODULE = "metric"
    ENTITY = "分拣指标"
    OPERATION_TERM = "完成统计"
    ACTION_HOLD = None
    LIST_FIELDS = ["指标编号", "统计周期", "分拣总量", "复核比例", "编制人", "备注"]
    REQUIRED_FIELDS = ["指标编号", "统计周期", "分拣总量"]
    STATUS_ORDER = ["待统计", "已统计", "已发布", "已撤回"]
    ACTION_RULES = {"完成统计": "已统计", "发布指标": "已发布", "撤回指标": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回指标"]
