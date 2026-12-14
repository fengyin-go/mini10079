"""技术领域领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class DomainService(BaseModuleService):
    MODULE = "domain"
    ENTITY = "技术领域"
    OPERATION_TERM = "启用领域"
    ACTION_HOLD = None
    LIST_FIELDS = ["领域编号", "领域名称", "上位领域", "审查重点", "维护人", "备注"]
    REQUIRED_FIELDS = ["领域编号", "领域名称", "上位领域"]
    STATUS_ORDER = ["草稿", "已启用", "已停用", "已合并"]
    ACTION_RULES = {"启用领域": "已启用", "停用领域": "已停用", "合并领域": "已合并"}
    NEGATIVE_ACTIONS = ["停用领域"]
