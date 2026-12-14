"""申请材料分拣台的记录仓库：一次写事务锁定全部模块，跨模块改动一起提交。

分拣台的一条业务动作常常同时改动申请案、预测记录、相近申请、置信度、复核单和标注样本。
如果每个模块各自提交，中途失败会留下半套状态，代理师刷新后会看到互相矛盾的两份结论。
所以这里把全部模块读进同一份内存快照，业务服务在快照里跨模块读写，
提交时一次性落库；事务里抛出 ConflictError 就整批丢弃，不会留下半成品。

操作回执按「模块 + 单据 + 动作 + 请求号」去重：同一个请求号重复送达只会生效一次，
重复请求直接返回原回执指向的那条记录。
"""

from __future__ import annotations

from contextlib import closing, contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import threading

from app.seed import SEED_ROWS


class ConflictError(RuntimeError):
    """事务内业务校验失败：整批写入回滚，调用方拿到一句可读的原因。"""


class Store:
    def __init__(self, path: str | None = None):
        self.path = Path(path or os.environ.get("WORKBENCH_DB", "runtime/workbench.sqlite3"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.active: ContextVar[tuple[sqlite3.Connection, dict[str, list[dict]]] | None] = ContextVar(
            "patent_triage_transaction", default=None)
        self._lock = threading.RLock()
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS receipts ("
                "receipt_key TEXT PRIMARY KEY, module TEXT NOT NULL, entry_id INTEGER NOT NULL,"
                " action TEXT NOT NULL, operator TEXT NOT NULL, result TEXT NOT NULL,"
                " created_at TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR IGNORE INTO modules VALUES (?,?)",
                [(name, json.dumps(rows, ensure_ascii=False)) for name, rows in SEED_ROWS.items()],
            )

    def connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10)

    def reset(self) -> bool:
        """清空当前库并重新灌入示例数据，用于本地验证时把状态拉回起点。"""
        if self.path.exists():
            self.path.unlink()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS modules (name TEXT PRIMARY KEY, records TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS receipts ("
                "receipt_key TEXT PRIMARY KEY, module TEXT NOT NULL, entry_id INTEGER NOT NULL,"
                " action TEXT NOT NULL, operator TEXT NOT NULL, result TEXT NOT NULL,"
                " created_at TEXT NOT NULL)"
            )
            db.executemany(
                "INSERT OR REPLACE INTO modules VALUES (?,?)",
                [(name, json.dumps(rows, ensure_ascii=False)) for name, rows in SEED_ROWS.items()],
            )
        return True

    @contextmanager
    def transaction(self):
        """锁定并载入全部模块；正常退出时整体提交，抛出异常时整体回滚。

        回执读写必须复用同一个连接：事务已经持有写锁，另开连接会互相等锁。
        """
        with self._lock:
            with closing(self.connect()) as db:
                db.execute("BEGIN IMMEDIATE")
                snapshot = {name: self._read(db, name) for name in self.module_names()}
                token = self.active.set((db, snapshot))
                try:
                    yield snapshot
                except Exception:
                    db.rollback()
                    raise
                else:
                    for name, records in snapshot.items():
                        db.execute(
                            "UPDATE modules SET records=? WHERE name=?",
                            (json.dumps(records, ensure_ascii=False), name),
                        )
                    db.commit()
                finally:
                    self.active.reset(token)

    @staticmethod
    def _read(db: sqlite3.Connection, module: str) -> list[dict]:
        row = db.execute("SELECT records FROM modules WHERE name=?", (module,)).fetchone()
        return json.loads(row[0]) if row else []

    def module_names(self) -> list[str]:
        return sorted(SEED_ROWS)

    def _connection(self) -> tuple[sqlite3.Connection, bool]:
        """返回当前事务连接；不在事务里时临时开一个连接并标记需要关闭。"""
        active = self.active.get()
        if active is not None:
            return active[0], False
        return self.connect(), True

    def rows(self, module: str) -> list[dict]:
        snapshot = self.active.get()
        if snapshot is not None:
            return snapshot[1].setdefault(module, [])
        with closing(self.connect()) as db:
            return self._read(db, module)

    def find(self, module: str, entry_id: int) -> dict | None:
        return next((row for row in self.rows(module) if int(row.get("id", 0)) == int(entry_id)), None)

    def find_by(self, module: str, field: str, value: object) -> dict | None:
        """按业务字段定位一条记录；同名字段可能有重复，取最早登记的那条。"""
        return next(
            (row for row in self.rows(module) if str(row.get(field, "")) == str(value)),
            None,
        )

    def where(self, module: str, **conditions: object) -> list[dict]:
        """按字段等值筛出记录；值为 None 时表示该字段为空字符串。"""
        result = list(self.rows(module))
        for field, expected in conditions.items():
            if expected is None:
                result = [row for row in result if not str(row.get(field, "")).strip()]
            else:
                result = [row for row in result if str(row.get(field, "")) == str(expected)]
        return result

    def next_id(self, module: str) -> int:
        return max((int(row.get("id", 0)) for row in self.rows(module)), default=0) + 1

    def append(self, module: str, record: dict, status: str | None = None) -> dict:
        record["id"] = self.next_id(module)
        record.setdefault("version", 1)
        record.setdefault("pending", True)
        record.setdefault("abnormal", False)
        if status is not None:
            record["status"] = status
        self.rows(module).append(record)
        return record

    def receipt(self, key: str) -> dict | None:
        db, owned = self._connection()
        try:
            return self._receipt(db, key)
        finally:
            if owned:
                db.close()

    @staticmethod
    def _receipt(db: sqlite3.Connection, key: str) -> dict | None:
        row = db.execute(
            "SELECT module, entry_id, action, operator, result, created_at"
            " FROM receipts WHERE receipt_key=?",
            (key,),
        ).fetchone()
        if not row:
            return None
        return {
            "key": key,
            "module": row[0],
            "entry_id": row[1],
            "action": row[2],
            "operator": row[3],
            "payload": json.loads(row[4]),
            "created_at": row[5],
        }

    def save_receipt(self, key: str, module: str, entry_id: int, action: str,
                     operator: str, payload: dict) -> None:
        db, owned = self._connection()
        try:
            db.execute(
                "INSERT OR REPLACE INTO receipts VALUES (?,?,?,?,?,?,?)",
                (key, module, entry_id, action, operator,
                 json.dumps(payload, ensure_ascii=False),
                 datetime.now(timezone.utc).isoformat(timespec="seconds")),
            )
            if owned:
                db.commit()
        finally:
            if owned:
                db.close()

    def receipts_for(self, module: str, entry_id: int) -> list[dict]:
        db, owned = self._connection()
        try:
            rows = db.execute(
                "SELECT receipt_key, action, operator, result, created_at FROM receipts"
                " WHERE module=? AND entry_id=? ORDER BY created_at, receipt_key",
                (module, entry_id),
            ).fetchall()
        finally:
            if owned:
                db.close()
        return [
            {
                "key": row[0],
                "action": row[1],
                "operator": row[2],
                "payload": json.loads(row[3]),
                "created_at": row[4],
            }
            for row in rows
        ]

    def overview(self) -> dict:
        modules = []
        for name in self.module_names():
            rows = self.rows(name)
            modules.append(
                dict(
                    name=name,
                    created=len(rows),
                    pending=sum(bool(row.get("pending")) for row in rows),
                    abnormal=sum(bool(row.get("abnormal")) for row in rows),
                )
            )
        cards = [{"label": "业务模块", "value": len(modules)}]
        for field, label in [
            ("created", "记录总数"),
            ("pending", "待处理"),
            ("abnormal", "异常量"),
        ]:
            cards.append({"label": label, "value": sum(row[field] for row in modules)})
        return {"cards": cards, "modules": modules}


store = Store()
