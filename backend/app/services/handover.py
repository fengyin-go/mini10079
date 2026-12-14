"""交接签收领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class HandoverService(BaseModuleService):
    MODULE = "handover"
    ENTITY = "交接单"
    OPERATION_TERM = "提交交接"
    ACTION_HOLD = None
    LIST_FIELDS = ["交接单号", "交班人", "接班人", "遗留事项", "交接时间", "备注"]
    REQUIRED_FIELDS = ["交接单号", "交班人", "接班人"]
    STATUS_ORDER = ["待交接", "已交接", "已签收", "已撤回"]
    ACTION_RULES = {"提交交接": "已交接", "确认签收": "已签收", "撤回交接": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回交接"]
