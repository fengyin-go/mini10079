"""置信度记录领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ConfidenceService(BaseModuleService):
    MODULE = "confidence"
    ENTITY = "置信度"
    OPERATION_TERM = "完成判定"
    ACTION_HOLD = None
    LIST_FIELDS = ["记录编号", "预测编号", "置信度值", "阈值口径", "记录人", "备注"]
    REQUIRED_FIELDS = ["记录编号", "预测编号", "置信度值"]
    STATUS_ORDER = ["待判定", "已判定", "超阈值", "已丢弃"]
    ACTION_RULES = {"完成判定": "已判定", "标记超阈值": "超阈值", "丢弃记录": "已丢弃"}
    NEGATIVE_ACTIONS = []
