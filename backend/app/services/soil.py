"""测土配方领域服务：按田块编号 + 采样日期筛选候选，分别核实同名田块、样本和用量。"""
from __future__ import annotations

from typing import Any

from app.services import soilflow
from app.services.base import BaseModuleService
from app.services.errors import ServiceError
from app.store import store

LIST_FIELDS = ["采样日期", "氮含量", "磷含量", "钾含量", "田块编号", "样本编号", "登记编号", "负责人", "生效版本", "备注说明"]


class SoilService(BaseModuleService):
    MODULE = "soil"
    ENTITY = "测土配方"
    OPERATION_TERM = "确认测土"
    ACTION_HOLD = None
    LIST_FIELDS = LIST_FIELDS
    REQUIRED_FIELDS = ["采样日期", "氮含量", "磷含量"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认测土": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def list_entries(self, *, filters=None, keyword=None, status=None, page=1, size=20):
        """田块编号精确匹配：避免 B6 把 B60 之类的相邻田块一起带出来。"""
        filters = dict(filters or {})
        rows = list(store.rows(self.MODULE))
        field_code = soilflow.text(filters.pop("田块编号", ""))
        if field_code:
            rows = [
                row for row in rows
                if soilflow.text(row.get("田块编号")).casefold() == field_code.casefold()
            ]
        for field, expected in filters.items():
            if field in self.LIST_FIELDS:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        if keyword and self.LIST_FIELDS:
            field_name = self.LIST_FIELDS[0]
            rows = [
                row for row in rows
                if keyword.casefold() in str(row.get(field_name, "")).casefold()
            ]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        rows.sort(key=lambda row: (soilflow.text(row.get("采样日期")), int(row.get("id", 0))))
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def candidates(
        self,
        field_code: str,
        sample_date: str | None = None,
        field_id: int | None = None,
    ) -> dict[str, Any]:
        try:
            return soilflow.candidate_bundle(field_code, sample_date, field_id)
        except ServiceError as error:
            return {"ok": False, "error": str(error)}

    def revision_summary(self, field_code: str, sample_date: str | None = None) -> dict[str, Any]:
        """复测回来后给出“采用哪一版”的判断，并挂上可追查的原采用单。"""
        try:
            bundle = soilflow.candidate_bundle(field_code, sample_date)
        except ServiceError as error:
            return {"ok": False, "error": str(error)}
        soils = bundle["候选测土"]
        latest = soils[-1] if soils else None
        adoption = next(
            (
                row for row in soilflow.adoption_rows()
                if soilflow.text(row.get("田块编号")).casefold() == field_code.casefold()
            ),
            None,
        )
        conflict = bundle["复查冲突"]
        review = bundle["已完成复核"]
        return {
            "ok": True,
            "田块编号": field_code,
            "采样日期": sample_date,
            "候选测土": soils,
            "最新复测": latest,
            "原采用单": adoption,
            "复查冲突": conflict,
            "已完成复核": review,
            "定位说明": (
                f"按田块编号 {field_code} + 采样日期 {sample_date} 精确定位"
                if sample_date else f"按田块编号 {field_code} 列出全部采样，再按日期选择"
            ),
            "结论": (
                f"复测 {soilflow.text(conflict.get('复测氮值'))} 超复核线，新申请先复核"
                if conflict else "可按当前采样开具采用单"
            ),
        }
