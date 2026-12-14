"""期限提醒领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class DeadlineService(BaseModuleService):
    MODULE = "deadline"
    ENTITY = "期限提醒"
    OPERATION_TERM = "处理提醒"
    ACTION_HOLD = None
    LIST_FIELDS = ["提醒编号", "申请编号", "期限类型", "到期日", "责任人", "备注"]
    REQUIRED_FIELDS = ["提醒编号", "申请编号", "期限类型"]
    STATUS_ORDER = ["待处理", "已处理", "已延期", "已作废"]
    ACTION_RULES = {"处理提醒": "已处理", "登记延期": "已延期", "作废提醒": "已作废"}
    NEGATIVE_ACTIONS = ["作废提醒"]
