"""技术领域领域服务：领域目录决定预测可用的结论，合并时把引用整体迁移到目标领域。

启用一个领域前要先写清审查重点，否则代理师拿到预测也不知道该看什么；
停用要等在途预测和已发布知识全部撤出；合并则把标注样本、预测、复核结论和知识条目
里指向旧领域的引用一次性改到目标领域，并在备注里留下迁移条数。
"""

from __future__ import annotations

import re

from app.services.base import BaseModuleService, reject, text_of
from app.store import store

MERGE_RE = re.compile(r"并入\s*([A-Za-z]+-\d+)")


def parse_merge_target(note: str) -> str:
    match = MERGE_RE.search(str(note or ""))
    return match.group(1) if match else ""


def domain_by_code(code: str):
    return store.find_by("domain", "领域编号", code)


def enabled_domain_by_name(name: str):
    return next(
        (row for row in store.rows("domain")
         if row.get("领域名称") == name and row.get("status") == "已启用"),
        None,
    )


def waiting_predictions(name: str) -> list[dict]:
    return [row for row in store.rows("predict")
            if row.get("预测领域") == name and row.get("status") == "待确认"]


class DomainService(BaseModuleService):
    MODULE = "domain"
    ENTITY = "技术领域"
    LIST_FIELDS = ["领域编号", "领域名称", "上位领域", "审查重点", "维护人", "备注"]
    DETAIL_FIELDS = ["合并去向", "迁移条数"]
    REQUIRED_FIELDS = ["领域编号", "领域名称", "上位领域", "审查重点"]
    STATUS_ORDER = ["草稿", "已启用", "已停用", "已合并"]
    ACTION_RULES = {"启用领域": "已启用", "停用领域": "已停用", "合并领域": "已合并"}
    TRANSITIONS = {
        "启用领域": ["草稿", "已停用"],
        "停用领域": ["已启用"],
        "合并领域": ["已启用", "已停用"],
    }
    NEGATIVE_ACTIONS = ["停用领域"]
    CLOSED_STATUSES = ["已合并"]
    LINKS = [
        {"label": "挂在该领域下的知识条目", "module": "knowledge", "field": "领域编号"},
        {"label": "标注到该领域的样本", "module": "labelsample", "field": "标注领域"},
    ]

    def validate(self, values):
        errors = super().validate(values)
        name = str(values.get("领域名称") or "").strip()
        clash = next(
            (row for row in store.rows("domain")
             if row.get("领域名称") == name and row.get("status") != "已合并"),
            None,
        )
        if clash is not None:
            errors.append(f"领域名称 {name} 已被 {clash.get('领域编号')} 占用")
        if len(str(values.get("审查重点") or "").strip()) < 8:
            errors.append("审查重点至少 8 个字，代理师要靠它判断")
        return errors

    def apply(self, entry, action, operator, values, snapshot):
        code = text_of(entry, "领域编号")
        name = text_of(entry, "领域名称")
        if action == "启用领域":
            if len(text_of(entry, "审查重点")) < 8:
                reject("审查重点不足 8 个字，启用后代理师无从判断")
            twin = next(
                (row for row in store.rows("domain")
                 if row.get("领域名称") == name and row.get("status") == "已启用"
                 and row.get("id") != entry.get("id")),
                None,
            )
            if twin is not None:
                reject(f"同名领域 {twin.get('领域编号')} 已在启用中")
            return
        if action == "停用领域":
            waiting = waiting_predictions(name)
            if waiting:
                reject(f"还有 {len(waiting)} 条待确认预测指向该领域，停用会让它们失去依据")
            rules = [row for row in store.rows("fallback")
                     if row.get("status") == "已启用"
                     and text_of(row, "触发条件") == f"领域={name}"]
            if rules:
                reject(f"兜底规则 {rules[0].get('规则编号')} 仍按该领域触发")
            published = [row for row in store.rows("knowledge")
                         if row.get("领域编号") == code and row.get("status") == "已发布"]
            if published:
                reject(f"还有 {len(published)} 条已发布知识条目挂在该领域下")
            return
        if action == "合并领域":
            target_code = parse_merge_target(entry.get("备注"))
            if not target_code:
                reject("备注里要写明并入的目标领域编号，例如「并入 DOMA-0002」")
            target = domain_by_code(target_code)
            if target is None:
                reject(f"目标领域 {target_code} 不存在")
            if target.get("status") != "已启用":
                reject(f"目标领域 {target_code} 还没有启用")
            if target.get("id") == entry.get("id"):
                reject("不能把领域并入自己")
            waiting = waiting_predictions(name)
            if waiting:
                reject(f"还有 {len(waiting)} 条待确认预测指向该领域，合并会改掉它们的依据")
            entry["合并去向"] = target_code

    def after(self, entry, action, operator, snapshot):
        if action != "合并领域":
            return
        code = text_of(entry, "领域编号")
        name = text_of(entry, "领域名称")
        target = domain_by_code(entry.get("合并去向"))
        if target is None:
            return
        target_code = target.get("领域编号")
        target_name = target.get("领域名称")
        moved = 0
        for module, field, old, new in (
            ("labelsample", "标注领域", name, target_name),
            ("predict", "预测领域", name, target_name),
            ("predict", "落定领域", name, target_name),
            ("review", "复核结论", name, target_name),
            ("knowledge", "领域编号", code, target_code),
        ):
            for row in store.rows(module):
                if row.get(field) == old:
                    row[field] = new
                    moved += 1
        entry["迁移条数"] = moved
        note = text_of(entry, "备注")
        entry["备注"] = f"{note}；已迁移 {moved} 处引用" if note else f"已迁移 {moved} 处引用"
