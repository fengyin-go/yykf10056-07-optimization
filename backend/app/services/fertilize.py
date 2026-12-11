"""施肥记录领域服务：只从配方采用单办理实际用肥，同一采用单不重复开新笔。"""
from __future__ import annotations

from typing import Any

from app.services import soilflow
from app.services.base import BaseModuleService
from app.services.errors import ServiceError
from app.store import store


class FertilizeService(BaseModuleService):
    MODULE = "fertilize"
    ENTITY = "施肥记录"
    OPERATION_TERM = "确认施肥"
    ACTION_HOLD = None
    LIST_FIELDS = ["施肥日期", "肥料种类", "用量公斤", "施用方式", "田块编号", "采用单号", "配方氮值", "田块范围", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["施肥日期", "肥料种类", "用量公斤"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认施肥": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        adoption_no = soilflow.text(values.get("采用单号"))
        if not adoption_no:
            return None, ["采用单号"]
        with store.edit_many(["adoption", "fertilize", "recheck", "adoptionlog"]):
            try:
                fertilize, _, _ = soilflow.fertilize_entry(adoption_no, values)
            except ServiceError as error:
                return None, [str(error)]
            return fertilize, []

    def run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        # 确认施肥不能只改状态：必须走采用单，并把采用依据回写复查台账。
        if action != "确认施肥":
            return super().run_action(entry_id, action)
        with store.edit_many(["adoption", "fertilize", "recheck", "adoptionlog"]):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            if not entry.get("采用单号"):
                return None, "该施肥记录没有关联采用单，不能确认；请从配方采用单进入"
            try:
                fertilize, _, _ = soilflow.fertilize_entry(str(entry["采用单号"]), {})
            except ServiceError as error:
                return None, str(error)
            return fertilize, "已按原采用单确认施肥并回写复查台账"

    def trace(self, key: str) -> dict[str, Any]:
        return soilflow.result_bundle(key)

    def suggest_quality_check(self, fertilize_id: int) -> dict:
        """施肥执行 → 质检生成：施肥后建议生成土壤肥力检测项。"""
        fert = store.find(self.MODULE, fertilize_id)
        if not fert:
            return {"ok": False, "error": f"施肥记录 {fertilize_id} 不存在"}
        qualities = store.rows("quality")
        existing = [q for q in qualities if fert.get("施肥日期", "") in (q.get("登记编号", ""))]
        return {
            "ok": True,
            "fertilize_date": fert.get("施肥日期"),
            "fertilizer_type": fert.get("肥料种类"),
            "amount": fert.get("用量公斤"),
            "adoption_no": fert.get("采用单号"),
            "check_items": ["氮磷钾含量检测", "土壤酸碱度检测", "有机质含量检测"],
            "existing_quality_count": len(existing),
        }
