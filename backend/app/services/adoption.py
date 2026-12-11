"""配方采用单领域服务：施肥岗凭单领料和施用，受理后采用依据固定可追溯。"""
from __future__ import annotations

from typing import Any

from app.services import soilflow
from app.services.base import BaseModuleService
from app.services.errors import ServiceError
from app.store import store


class AdoptionService(BaseModuleService):
    MODULE = "adoption"
    ENTITY = "配方采用单"
    OPERATION_TERM = "开具采用单"
    ACTION_HOLD = None
    LIST_FIELDS = ["采用单号", "田块编号", "测土登记编号", "采样日期", "采用氮值", "采用范围", "复核启用", "岗位", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["田块编号", "采样日期", "测土登记编号"]
    STATUS_ORDER = ["已受理", "已施用", "已暂停", "已复核"]
    ACTION_RULES = {"开具采用单": "已受理", "确认施用": "已施用", "暂停复核": "已暂停", "提交确认": "已受理", "撤回记录": "已暂停"}
    NEGATIVE_ACTIONS = ["撤回记录", "暂停复核"]

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not soilflow.text(values.get(field))
        ]
        if missing:
            return None, missing
        with store.edit_many(["adoption", "adoptionlog"]):
            try:
                return soilflow.issue_adoption(values), []
            except ServiceError as error:
                return None, [str(error)]

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action == "开具采用单":
            return None, "采用单应在测土候选中按田块和采样日期开具"
        if action == "暂停复核":
            with store.edit_many(["adoption", "recheck", "adoptionlog"]):
                # 事务内重新取行，保证改的是本次事务要落盘的副本。
                entry = store.find(self.MODULE, entry_id)
                try:
                    soilflow.suspend(entry, {})
                except ServiceError as error:
                    return None, str(error)
            return entry, "原资格已暂停并已发起复核"
        if action == "确认施用":
            with store.edit_many(["adoption", "fertilize", "recheck", "adoptionlog"]):
                entry = store.find(self.MODULE, entry_id)
                try:
                    _, _, entry = soilflow.submit_fertilize(
                        str(entry.get("采用单号")), {"用量公斤": entry.get("锁定用量公斤")}
                    )
                except ServiceError as error:
                    return None, str(error)
            return entry, "已按原采用单提交用肥"
        return super().run_action(entry_id, action)

    def trace(self, key: str) -> dict[str, Any]:
        return soilflow.result_bundle(key)
