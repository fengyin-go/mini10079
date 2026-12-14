"""代理师复核领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ReviewService(BaseModuleService):
    MODULE = "review"
    ENTITY = "复核单"
    OPERATION_TERM = "提交复核"
    ACTION_HOLD = None
    LIST_FIELDS = ["复核单号", "预测编号", "复核结论", "复核人", "复核时间", "备注"]
    REQUIRED_FIELDS = ["复核单号", "预测编号", "复核结论"]
    STATUS_ORDER = ["待复核", "已复核", "需补正", "已关闭"]
    ACTION_RULES = {"提交复核": "已复核", "标记补正": "需补正", "关闭复核": "已关闭"}
    NEGATIVE_ACTIONS = []
