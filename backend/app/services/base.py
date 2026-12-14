"""模块服务基类：查询、登记、状态机、版本冲突、请求幂等和回执骨架。

业务差异全部留在各模块文件里：字段校验（``validate``）、入库口径（``normalize``）、
登记前的跨模块准入（``before_create``）、登记后的跨模块写入（``after_create``）、
动作前置条件（``apply``）、动作生效后的跨模块写入（``after``）以及关联单据（``related``）。
任何一条前置条件不满足都会抛 ``ConflictError``，写事务整体回滚，不会留下半成品。
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.store import ConflictError, store


def today() -> str:
    return date.today().isoformat()


def as_int(value: Any, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def as_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


def as_optional_float(value: Any) -> float | None:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def is_date(value: Any) -> bool:
    try:
        date.fromisoformat(str(value).strip())
        return True
    except (TypeError, ValueError):
        return False


def shift_days(value: Any, days: int) -> str:
    """把一个 ISO 日期往后推若干天；日期不合法时以今天为起点。"""
    try:
        start = date.fromisoformat(str(value).strip())
    except (TypeError, ValueError):
        start = date.today()
    return (start + timedelta(days=days)).isoformat()


def text_of(entry: dict[str, Any], field: str) -> str:
    return str(entry.get(field) or "").strip()


def reject(message: str) -> None:
    raise ConflictError(message)


class BaseModuleService:
    MODULE = ""
    ENTITY = ""
    LIST_FIELDS: list[str] = []
    DETAIL_FIELDS: list[str] = []
    REQUIRED_FIELDS: list[str] = []
    NUMERIC_FIELDS: list[str] = []
    STATUS_ORDER: list[str] = []
    ACTION_RULES: dict[str, str] = {}
    TRANSITIONS: dict[str, list[str]] = {}
    NEGATIVE_ACTIONS: list[str] = []
    CLOSED_STATUSES: list[str] = []
    LINKS: list[dict[str, str]] = []

    # ---------- 查询 ----------

    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(store.rows(self.MODULE))
        for field, expected in (filters or {}).items():
            if field in self.LIST_FIELDS:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        if keyword and self.LIST_FIELDS:
            rows = [
                row for row in rows
                if any(keyword.casefold() in str(row.get(field, "")).casefold()
                       for field in self.LIST_FIELDS)
            ]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def get_entry(self, entry_id: int) -> dict[str, Any] | None:
        return store.find(self.MODULE, entry_id)

    def receipts(self, entry_id: int) -> list[dict[str, Any]]:
        return store.receipts_for(self.MODULE, entry_id)

    def related(self, entry: dict[str, Any]) -> list[dict[str, Any]]:
        """按 LINKS 声明的外键把关联单据取出来，供页面顺着单号往下查。"""
        rows: list[dict[str, Any]] = []
        for link in self.LINKS:
            value = entry.get(link["field"])
            if not str(value or "").strip():
                continue
            for row in store.where(link["module"], **{link["field"]: value}):
                rows.append({
                    "module": link["module"],
                    "label": link["label"],
                    "id": row["id"],
                    "status": row.get("status", ""),
                    "summary": link.get("summary", link["field"]),
                    "value": value,
                })
        return rows

    def link_spec(self) -> list[dict[str, str]]:
        return self.LINKS

    # ---------- 登记 ----------

    def validate(self, values: dict[str, Any]) -> list[str]:
        """返回字段级错误；空列表表示可以登记。"""
        errors = [
            f"缺少必填字段：{field}"
            for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        for field in self.NUMERIC_FIELDS:
            raw = str(values.get(field) or "").strip()
            if raw and as_float(raw, -1) < 0:
                errors.append(f"{field}必须是非负数字")
        return errors

    def normalize(self, values: dict[str, Any]) -> dict[str, Any]:
        """把表单值转成入库值；数字字段转成数字，其余去掉首尾空白。"""
        record: dict[str, Any] = {}
        for field in self.LIST_FIELDS:
            raw = values.get(field)
            if field in self.NUMERIC_FIELDS:
                record[field] = as_float(raw) if str(raw or "").strip() else 0
            else:
                record[field] = str(raw or "").strip()
        return record

    def create_entry(
        self,
        values: dict[str, Any],
        *,
        operator: str = "",
        request_key: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        replay = self._replay_new(request_key)
        if replay is not None:
            return replay
        errors = self.validate(values)
        if errors:
            return None, "；".join(errors)
        with store.transaction() as snapshot:
            replay = self._replay_new(request_key)
            if replay is not None:
                return replay
            record = self.normalize(values)
            record.update(
                status=self.STATUS_ORDER[0],
                pending=True,
                abnormal=False,
                version=1,
                经办人=operator or record.get("操作人", "") or record.get("责任人", ""),
            )
            for field in self.DETAIL_FIELDS:
                record.setdefault(field, "")
            self.before_create(record, snapshot)
            entry = store.append(self.MODULE, record)
            self.after_create(entry, snapshot)
            if request_key:
                store.save_receipt(
                    f"{self.MODULE}:new:{request_key}", self.MODULE, entry["id"],
                    "登记", operator, {"status": entry["status"], "version": entry["version"]},
                )
        return entry, f"{self.ENTITY}已登记"

    def create_within(
        self,
        values: dict[str, Any],
        *,
        operator: str = "",
        request_key: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        """在调用方已经开启的事务里登记记录，用于跨模块编排时避免嵌套事务。"""
        errors = self.validate(values)
        if errors:
            return None, "；".join(errors)
        record = self.normalize(values)
        record.update(
            status=self.STATUS_ORDER[0],
            pending=True,
            abnormal=False,
            version=1,
            经办人=operator or record.get("操作人", "") or record.get("责任人", ""),
        )
        for field in self.DETAIL_FIELDS:
            record.setdefault(field, "")
        snapshot = {name: store.rows(name) for name in store.module_names()}
        self.before_create(record, snapshot)
        entry = store.append(self.MODULE, record)
        self.after_create(entry, snapshot)
        if request_key:
            store.save_receipt(
                f"{self.MODULE}:new:{request_key}", self.MODULE, entry["id"],
                "登记", operator, {"status": entry["status"], "version": entry["version"]},
            )
        return entry, f"{self.ENTITY}已登记"

    def _replay_new(self, request_key: str) -> dict[str, Any] | None:
        if not request_key:
            return None
        replay = store.receipt(f"{self.MODULE}:new:{request_key}")
        if not replay:
            return None
        return store.find(self.MODULE, int(replay["entry_id"]))

    def before_create(self, record: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        """登记前的跨模块准入校验；不满足时抛 ConflictError。"""

    def after_create(self, entry: dict[str, Any], snapshot: dict[str, list[dict]]) -> None:
        """登记后的跨模块写入。"""

    # ---------- 动作 ----------

    def run_action(
        self,
        entry_id: int,
        action: str,
        *,
        operator: str = "",
        expected_version: int | None = None,
        request_key: str = "",
        values: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        receipt_key = f"{self.MODULE}:{entry_id}:{action}:{request_key}" if request_key else ""
        if receipt_key and store.receipt(receipt_key):
            return store.find(self.MODULE, entry_id), f"重复请求已返回原回执：{self.ENTITY}{entry_id}的{action}"
        with store.transaction() as snapshot:
            return self._act(entry_id, action, operator, expected_version, receipt_key, values, snapshot)

    def act_within(
        self,
        entry_id: int,
        action: str,
        *,
        operator: str = "",
        expected_version: int | None = None,
        request_key: str = "",
        values: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        """在调用方已经开启的事务里执行动作，用于跨模块编排时避免嵌套事务。"""
        receipt_key = f"{self.MODULE}:{entry_id}:{action}:{request_key}" if request_key else ""
        return self._act(entry_id, action, operator, expected_version, receipt_key, values,
                         {name: store.rows(name) for name in store.module_names()})

    def _act(
        self,
        entry_id: int,
        action: str,
        operator: str,
        expected_version: int | None,
        receipt_key: str,
        values: dict[str, Any] | None,
        snapshot: dict[str, list[dict]],
    ) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if receipt_key and store.receipt(receipt_key):
            return entry, f"重复请求已返回原回执：{self.ENTITY}{entry_id}的{action}"
        if expected_version is not None and int(entry.get("version", 1)) != int(expected_version):
            return None, (
                f"{self.ENTITY}{entry_id}已被他人更新到第{entry.get('version')}版，"
                f"提交基于第{expected_version}版，请刷新后重做"
            )
        target = self.ACTION_RULES.get(action)
        if target is None:
            return None, f"动作「{action}」不属于{self.ENTITY}可执行范围"
        allowed = self.TRANSITIONS.get(action)
        if allowed is not None and entry["status"] not in allowed:
            return None, (
                f"{self.ENTITY}{entry_id}当前是「{entry['status']}」，"
                f"只有{'、'.join(allowed)}时才能{action}"
            )
        payload = values or {}
        for field, raw in payload.items():
            if field in self.LIST_FIELDS:
                entry[field] = str(raw).strip()
        self.apply(entry, action, operator, payload, snapshot)
        entry["status"] = target
        entry["pending"] = target not in self.CLOSED_STATUSES
        entry["abnormal"] = action in self.NEGATIVE_ACTIONS
        entry["version"] = int(entry.get("version", 1)) + 1
        if operator:
            entry["经办人"] = operator
        self.after(entry, action, operator, snapshot)
        if receipt_key:
            store.save_receipt(
                receipt_key, self.MODULE, entry_id, action, operator,
                {"status": entry["status"], "version": entry["version"]},
            )
        return entry, f"{self.ENTITY}已{action}"

    def apply(
        self,
        entry: dict[str, Any],
        action: str,
        operator: str,
        values: dict[str, Any],
        snapshot: dict[str, list[dict]],
    ) -> None:
        """动作前置条件与本单字段回填；不满足时抛 ConflictError。"""

    def after(
        self,
        entry: dict[str, Any],
        action: str,
        operator: str,
        snapshot: dict[str, list[dict]],
    ) -> None:
        """动作生效后的跨模块写入。"""

    # ---------- 统计 ----------

    def domain_snapshot(self) -> dict[str, Any]:
        rows = store.rows(self.MODULE)
        return {
            "module": self.MODULE,
            "entity": self.ENTITY,
            "artifact": f"{self.ENTITY}状态记录",
            "count": len(rows),
            "by_status": {
                status: sum(1 for row in rows if row.get("status") == status)
                for status in self.STATUS_ORDER
            },
            "abnormal": sum(1 for row in rows if row.get("abnormal")),
        }
