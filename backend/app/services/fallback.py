"""兜底规则领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class FallbackService(BaseModuleService):
    MODULE = "fallback"
    ENTITY = "兜底规则"
    OPERATION_TERM = "启用规则"
    ACTION_HOLD = None
    LIST_FIELDS = ["规则编号", "规则名称", "触发条件", "处理动作", "维护人", "备注"]
    REQUIRED_FIELDS = ["规则编号", "规则名称", "触发条件"]
    STATUS_ORDER = ["草稿", "已启用", "已停用", "已替代"]
    ACTION_RULES = {"启用规则": "已启用", "停用规则": "已停用", "替代规则": "已替代"}
    NEGATIVE_ACTIONS = ["停用规则"]
