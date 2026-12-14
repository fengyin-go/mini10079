"""权利要求领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ClaimService(BaseModuleService):
    MODULE = "claim"
    ENTITY = "权利要求"
    OPERATION_TERM = "提交审阅"
    ACTION_HOLD = None
    LIST_FIELDS = ["要求编号", "申请编号", "要求类型", "要求内容", "撰写人", "备注"]
    REQUIRED_FIELDS = ["要求编号", "申请编号", "要求类型"]
    STATUS_ORDER = ["草稿", "待审阅", "已审阅", "已定稿"]
    ACTION_RULES = {"提交审阅": "待审阅", "完成审阅": "已审阅", "定稿要求": "已定稿"}
    NEGATIVE_ACTIONS = []
