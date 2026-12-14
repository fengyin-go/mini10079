"""疑难升级领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class EscalateService(BaseModuleService):
    MODULE = "escalate"
    ENTITY = "升级单"
    OPERATION_TERM = "接手处理"
    ACTION_HOLD = None
    LIST_FIELDS = ["升级单号", "复核单号", "升级原因", "升级对象", "发起人", "备注"]
    REQUIRED_FIELDS = ["升级单号", "复核单号", "升级原因"]
    STATUS_ORDER = ["待处理", "处理中", "已结论", "已关闭"]
    ACTION_RULES = {"接手处理": "处理中", "给出结论": "已结论", "关闭升级": "已关闭"}
    NEGATIVE_ACTIONS = []
