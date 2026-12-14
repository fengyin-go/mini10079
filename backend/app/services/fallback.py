"""兜底规则领域服务：触发条件决定分拣阈值与低置信度的处理动作。

触发条件只接受「置信度<数值」和「领域=名称」两种写法，前者决定分类器的生效阈值，
后者约束某一条规则只在指定领域上兜底；同样的触发条件不允许两条规则同时启用。
停用阈值规则前要确认没有在途的置信度记录仍沿用这个阈值口径。
"""

from __future__ import annotations

import re

from app.services.audit import write_audit
from app.services.base import BaseModuleService, as_optional_float, reject, text_of
from app.store import store

CONDITION_RE = re.compile(r"^\s*(置信度\s*<\s*[0-9.]+|领域\s*=\s*\S+)\s*$")
THRESHOLD_RE = re.compile(r"置信度\s*<\s*([0-9.]+)")
HANDLINGS = ("转人工复核", "标记补正", "自动通过")


def rule_threshold(entry: dict) -> float | None:
    match = THRESHOLD_RE.search(str(entry.get("触发条件") or ""))
    return float(match.group(1)) if match else None


class FallbackService(BaseModuleService):
    MODULE = "fallback"
    ENTITY = "兜底规则"
    LIST_FIELDS = ["规则编号", "规则名称", "触发条件", "处理动作", "维护人", "备注"]
    DETAIL_FIELDS = ["生效阈值", "接替规则"]
    REQUIRED_FIELDS = ["规则编号", "规则名称", "触发条件", "处理动作"]
    STATUS_ORDER = ["草稿", "已启用", "已停用", "已替代"]
    ACTION_RULES = {"启用规则": "已启用", "停用规则": "已停用", "替代规则": "已替代"}
    TRANSITIONS = {
        "启用规则": ["草稿", "已停用"],
        "停用规则": ["已启用"],
        "替代规则": ["已启用"],
    }
    NEGATIVE_ACTIONS = ["停用规则"]
    CLOSED_STATUSES = ["已替代"]
    LINKS = []

    def validate(self, values):
        errors = super().validate(values)
        if not CONDITION_RE.match(str(values.get("触发条件") or "")):
            errors.append("触发条件要写成「置信度<数值」或「领域=名称」")
        if str(values.get("处理动作") or "") not in HANDLINGS:
            errors.append(f"处理动作只能是 {'/'.join(HANDLINGS)}")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        condition = text_of(entry, "触发条件")
        if action == "启用规则":
            if text_of(entry, "处理动作") not in HANDLINGS:
                reject(f"处理动作只能是 {'/'.join(HANDLINGS)}")
            twin = next(
                (row for row in store.rows("fallback")
                 if row.get("status") == "已启用" and text_of(row, "触发条件") == condition
                 and row.get("id") != entry.get("id")),
                None,
            )
            if twin is not None:
                reject(f"同样的触发条件已由 {twin.get('规则编号')} 启用")
            if condition.startswith("领域"):
                name = condition.split("=", 1)[-1].strip()
                domain = next((row for row in store.rows("domain")
                               if row.get("领域名称") == name and row.get("status") == "已启用"), None)
                if domain is None:
                    reject(f"领域 {name} 还没有启用，规则无法兜底")
            threshold = rule_threshold(entry)
            if threshold is not None:
                entry["生效阈值"] = threshold
            return
        if action == "停用规则":
            threshold = rule_threshold(entry)
            if threshold is not None:
                waiting = [row for row in store.rows("confidence")
                           if row.get("status") in {"待判定", "超阈值"}
                           and as_optional_float(row.get("阈值口径")) == threshold]
                if waiting:
                    reject(f"还有 {len(waiting)} 条在途判定沿用该阈值，停用会让它们失去依据")
            return
        if action == "替代规则":
            match = re.search(r"由\s*([A-Za-z]+-\d+)\s*接替", text_of(entry, "备注"))
            if not match:
                reject("备注里要写明由哪条规则接替，例如「由 FALL-0002 接替」")
            successor = store.find_by("fallback", "规则编号", match.group(1))
            if successor is None or successor.get("status") != "已启用":
                reject(f"接替规则 {match.group(1)} 还没有启用")
            entry["接替规则"] = match.group(1)

    def after(self, entry, action, operator, snapshot):
        if action == "替代规则":
            successor = store.find_by("fallback", "规则编号", entry.get("接替规则"))
            if successor is not None:
                note = text_of(successor, "备注")
                successor["备注"] = (f"{note}；接替 {text_of(entry, '规则编号')}" if note
                                     else f"接替 {text_of(entry, '规则编号')}")
                successor["version"] = int(successor.get("version", 1)) + 1
        elif action in {"启用规则", "停用规则"}:
            write_audit(text_of(entry, "规则编号"), action, operator,
                        f"触发条件 {text_of(entry, '触发条件')}")
