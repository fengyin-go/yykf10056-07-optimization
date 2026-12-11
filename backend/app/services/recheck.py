"""测土复查台账领域服务：复测冲突登记、复核通过与回写留档。"""
from __future__ import annotations

from typing import Any

from app.services import soilflow
from app.services.base import BaseModuleService
from app.services.errors import ServiceError
from app.store import store


class RecheckService(BaseModuleService):
    MODULE = "recheck"
    ENTITY = "测土复查单"
    OPERATION_TERM = "复核通过"
    ACTION_HOLD = None
    LIST_FIELDS = ["复核单号", "田块编号", "原采用单号", "原采用氮值", "复测登记编号", "复测氮值", "复核线", "处理", "实际施肥范围", "采用依据", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["田块编号", "原采用单号", "复测氮值"]
    STATUS_ORDER = ["待复核", "复核中", "已复核", "已驳回"]
    ACTION_RULES = {"复核通过": "已复核", "提交复核": "复核中", "驳回": "已驳回", "提交确认": "复核中", "撤回记录": "已驳回"}
    NEGATIVE_ACTIONS = ["驳回", "撤回记录"]

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = self.get_entry(entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action in ("复核通过", "驳回"):
            with store.edit_many(["recheck", "adoption", "adoptionlog"]):
                entry = store.find(self.MODULE, entry_id)
                adoption = soilflow.adoption_by_no(entry.get("原采用单号"))
                if adoption is None:
                    return None, f"复查单关联的原采用单 {entry.get('原采用单号')} 不存在"
                if action == "复核通过":
                    measured = soilflow.number(entry.get("复测氮值"))
                    line = soilflow.number(entry.get("复核线")) or soilflow.REVIEW_LINE_DEFAULT
                    if measured is None:
                        return None, "缺少复测氮值，无法复核"
                    if measured <= line:
                        entry["处理"] = "复测在复核线内，放行"
                    elif adoption.get("status") == "已施用":
                        entry["处理"] = "原单已按旧值施完，历史用量留档；新申请按复测执行"
                    else:
                        entry["处理"] = "收回原资格，按复测值重开采用"
                    entry["status"] = "已复核"
                    entry["pending"] = False
                    entry["abnormal"] = False
                    adoption["复核启用"] = "已复核"
                    if adoption.get("status") == "已暂停":
                        adoption["status"] = "已复核"
                        adoption["pending"] = False
                    entry["采用单号"] = soilflow.text(adoption.get("采用单号"))
                    entry["采用依据"] = soilflow.text(adoption.get("采用依据"))
                    soilflow.add_log(
                        adoption, "复核通过",
                        f"复查单 {soilflow.text(entry.get('复核单号'))}，复测 {measured:g} / 线 {line:g}",
                    )
                    return entry, "复核已通过，采用单与复查台账同步"
                entry["status"] = "已驳回"
                entry["pending"] = False
                entry["处理"] = "复核驳回，维持原采用"
                soilflow.add_log(adoption, "复核驳回", f"复查单 {soilflow.text(entry.get('复核单号'))}")
                return entry, "复查单已驳回"
        return super()._run_action(entry_id, action)


class AdoptionLogService(BaseModuleService):
    MODULE = "adoptionlog"
    ENTITY = "采用履历"
    OPERATION_TERM = "留档"
    ACTION_HOLD = None
    LIST_FIELDS = ["采用单号", "动作", "原采用依据", "时间", "操作人", "结果", "登记编号", "负责人", "生效版本", "备注说明"]
    REQUIRED_FIELDS = ["采用单号", "动作"]
    STATUS_ORDER = ["已留档"]
    ACTION_RULES = {"留档": "已留档"}
