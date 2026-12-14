"""审阅日志领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class AuditService(BaseModuleService):
    MODULE = "audit"
    ENTITY = "审阅日志"
    OPERATION_TERM = "归档日志"
    ACTION_HOLD = None
    LIST_FIELDS = ["日志编号", "操作对象", "操作类型", "操作人", "操作时间", "备注"]
    REQUIRED_FIELDS = ["日志编号", "操作对象", "操作类型"]
    STATUS_ORDER = ["待归档", "已归档", "已作废"]
    ACTION_RULES = {"归档日志": "已归档", "作废日志": "已作废"}
    NEGATIVE_ACTIONS = ["作废日志"]
