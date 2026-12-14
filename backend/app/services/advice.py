"""审查建议领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class AdviceService(BaseModuleService):
    MODULE = "advice"
    ENTITY = "审查建议"
    OPERATION_TERM = "采纳建议"
    ACTION_HOLD = None
    LIST_FIELDS = ["建议编号", "申请编号", "建议要点", "生成依据", "采纳状态", "备注"]
    REQUIRED_FIELDS = ["建议编号", "申请编号", "建议要点"]
    STATUS_ORDER = ["待确认", "已采纳", "已忽略", "已撤回"]
    ACTION_RULES = {"采纳建议": "已采纳", "忽略建议": "已忽略", "撤回建议": "已撤回"}
    NEGATIVE_ACTIONS = ["忽略建议", "撤回建议"]
