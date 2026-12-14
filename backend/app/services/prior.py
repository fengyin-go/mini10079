"""现有技术领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class PriorService(BaseModuleService):
    MODULE = "prior"
    ENTITY = "现有技术"
    OPERATION_TERM = "登记检索"
    ACTION_HOLD = None
    LIST_FIELDS = ["现有编号", "申请编号", "公开号", "公开日", "检索人", "备注"]
    REQUIRED_FIELDS = ["现有编号", "申请编号", "公开号"]
    STATUS_ORDER = ["待检索", "已检索", "已引用", "已排除"]
    ACTION_RULES = {"登记检索": "已检索", "引用文献": "已引用", "排除文献": "已排除"}
    NEGATIVE_ACTIONS = []
