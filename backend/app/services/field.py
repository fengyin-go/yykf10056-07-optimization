"""田块登记领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class FieldService(BaseModuleService):
    MODULE = "field"
    ENTITY = "田块"
    OPERATION_TERM = "登记田块"
    ACTION_HOLD = None
    LIST_FIELDS = ["田块编号", "面积亩", "土壤类型", "承包农户", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["田块编号", "面积亩", "土壤类型"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"登记田块": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def match_soil_data(self, field_id: int, sample_date: str | None = None) -> dict:
        """地块登记 → 土壤检测匹配：按田块编号和采样日期定位，不再按土壤类型猜测。"""
        from app.services import soilflow
        from app.store import store
        field = store.find(self.MODULE, field_id)
        if not field:
            return {"ok": False, "error": f"田块 {field_id} 不存在"}
        field_code = field.get("田块编号", "")
        regs = soilflow.field_registrations(field_code)
        soils = soilflow.soil_rows(field_code, sample_date)
        usage = soilflow.history_usage(field_code)
        return {
            "ok": True,
            "field_code": field_code,
            "field_id": field.get("id"),
            "soil_type": field.get("土壤类型"),
            "area": field.get("面积亩"),
            "sample_date": sample_date,
            "same_name_count": len(regs),
            "same_name_registrations": regs,
            "same_name_note": (
                f"田块编号 {field_code} 有 {len(regs)} 条同名登记，定位测土时按田块编号精确匹配"
                if len(regs) > 1 else "田块编号唯一"
            ),
            "matched_soil_count": len(soils),
            "soil_records": soils,
            "samples": soilflow.sample_units(soils),
            "history_usage": usage,
        }

    def match_water_sources(self, field_id: int) -> dict:
        """地块 → 灌溉水源匹配：查找服务于该地块的灌溉方案。"""
        from app.store import store
        field = store.find(self.MODULE, field_id)
        if not field:
            return {"ok": False, "error": f"田块 {field_id} 不存在"}
        field_code = field.get("田块编号", "")
        irrigates = store.rows("irrigate")
        related = [i for i in irrigates if field_code.casefold() in (i.get("登记编号", "").casefold())]
        return {
            "ok": True,
            "field_code": field_code,
            "irrigation_count": len(related),
            "irrigations": related[:5],
        }
