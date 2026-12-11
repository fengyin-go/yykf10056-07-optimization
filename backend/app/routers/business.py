"""跨模块业务链路 API：串联多个农事领域服务。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.schemas import ActionResult, FertilizePayload, ValuesPayload
from app.services import SERVICES, soilflow
from app.services.errors import ServiceError
from app.store import store

router = APIRouter(prefix="/api/business", tags=["跨模块业务"])


# ---- 测土筛选 → 配方采用 → 实际施肥 → 复查回写 -------------------------------

@router.get("/soil-candidates")
def soil_candidates(
    field_code: str = Query(..., description="田块编号，精确匹配"),
    sample_date: str | None = Query(default=None, description="采样日期，YYYY-MM-DD"),
    field_id: int | None = Query(default=None, description="同名田块时指定田块登记 id"),
):
    """按田块编号 + 采样日期列出候选测土、样本与历史用量。"""
    svc = SERVICES.get("soil")
    result = svc.candidates(field_code, sample_date, field_id)
    if not result.get("ok"):
        raise HTTPException(404, result.get("error", "测土筛选失败"))
    return result


@router.get("/soil-revision")
def soil_revision(
    field_code: str = Query(..., description="田块编号"),
    sample_date: str | None = Query(default=None, description="采样日期"),
):
    """复测回来后的版本判断：采用哪一版、原采用单是否仍有效。"""
    svc = SERVICES.get("soil")
    result = svc.revision_summary(field_code, sample_date)
    if not result.get("ok"):
        raise HTTPException(404, result.get("error", "复查判断失败"))
    return result


@router.post("/soil-adoption")
def issue_adoption(payload: ValuesPayload):
    """从测土候选开具施肥岗可追查的配方采用单。"""
    entry, missing = SERVICES["adoption"].create_entry(payload.values)
    if entry is None:
        return ActionResult(ok=False, message="；".join(missing))
    return ActionResult(ok=True, message=f"配方采用单 {entry.get('采用单号')} 已开具", entry=entry)


@router.post("/soil-adoption/{adoption_no}/suspend")
def suspend_adoption(adoption_no: str, payload: ValuesPayload):
    """现场确认未施用、交回料袋后暂停原资格并真正发起复核。"""
    adoption = soilflow.adoption_by_no(adoption_no)
    if adoption is None:
        raise HTTPException(404, f"采用单 {adoption_no} 不存在")
    with store.edit_many(["adoption", "recheck", "adoptionlog"]):
        adoption = soilflow.adoption_by_no(adoption_no)
        try:
            recheck = soilflow.suspend(adoption, payload.values)
        except ServiceError as error:
            return ActionResult(ok=False, message=str(error), entry=dict(adoption))
    return ActionResult(
        ok=True,
        message=f"原资格已暂停，复查单 {recheck.get('复核单号')} 已建立",
        entry={"采用单": dict(adoption), "复查单": recheck},
    )


@router.post("/soil-adoption/{adoption_no}/continue")
def continue_adoption(adoption_no: str):
    """主管放行：已受理的原单及现场实物在原范围内办完。"""
    adoption = soilflow.adoption_by_no(adoption_no)
    if adoption is None:
        raise HTTPException(404, f"采用单 {adoption_no} 不存在")
    with store.edit_many(["adoption", "adoptionlog"]):
        adoption = soilflow.adoption_by_no(adoption_no)
        try:
            soilflow.continue_original(adoption)
        except ServiceError as error:
            return ActionResult(ok=False, message=str(error), entry=dict(adoption))
    return ActionResult(ok=True, message="原采用单已获准在原范围内办完", entry=dict(adoption))


@router.post("/fertilize-submit")
def fertilize_submit(payload: FertilizePayload):
    """真正的施肥入口：只办采用单对应田块，同一采用单不重启另一笔用肥。"""
    with store.edit_many(["adoption", "fertilize", "recheck", "adoptionlog"]):
        try:
            fertilize, replayed, adoption = soilflow.fertilize_entry(
                payload.adoption_key, payload.values
            )
        except ServiceError as error:
            raise HTTPException(409, str(error))
    message = "按原采用单恢复用肥，未新增第二笔" if replayed else "已按原采用单提交用肥"
    return ActionResult(
        ok=True, message=message, entry={"施肥记录": fertilize, "采用单": adoption}
    )


@router.get("/soil-trace/{key}")
def soil_trace(key: str):
    """按原编号恢复：原采用凭据、实际施肥范围、需要复核的新结果分别返回。"""
    svc = SERVICES.get("adoption")
    try:
        return svc.trace(key)
    except ServiceError as error:
        raise HTTPException(404, str(error))


@router.get("/soil-recheck-ledger")
def soil_recheck_ledger(field_code: str | None = Query(default=None)):
    """复查台账：每条都挂原采用单，实际采用依据与采用单同源。"""
    rows = soilflow.recheck_rows(field_code=field_code)
    return {
        "ok": True,
        "count": len(rows),
        "items": rows,
        "message": "采用单与复查台账引用同一份实际采用依据"
        if all(row.get("采用依据") for row in rows) else "尚有复查单未回写采用依据",
    }


@router.get("/field-soil/{field_id}")
def field_to_soil(field_id: int, sample_date: str | None = Query(default=None)):
    """地块登记 → 土壤检测匹配"""
    svc = SERVICES.get("field")
    if not svc:
        raise HTTPException(500, "field 服务未就绪")
    result = svc.match_soil_data(field_id, sample_date)
    if not result.get("ok"):
        raise HTTPException(404, result.get("error", "匹配失败"))
    return result


@router.get("/field-water/{field_id}")
def field_water_sources(field_id: int):
    """地块 → 灌溉水源匹配"""
    svc = SERVICES.get("field")
    if not svc:
        raise HTTPException(500, "field 服务未就绪")
    result = svc.match_water_sources(field_id)
    if not result.get("ok"):
        raise HTTPException(404, result.get("error", "匹配失败"))
    return result


@router.get("/seed-seaplan/{seed_id}")
def seed_to_seasonplan(seed_id: int):
    """种子选型 → 种植计划关联"""
    svc = SERVICES.get("seed")
    if not svc:
        raise HTTPException(500, "seed 服务未就绪")
    result = svc.relate_seasonplan(seed_id)
    if not result.get("ok"):
        raise HTTPException(404, result.get("error", "关联失败"))
    return result


@router.get("/fertilize-quality/{fertilize_id}")
def fertilize_to_quality(fertilize_id: int):
    """施肥执行 → 质检建议"""
    svc = SERVICES.get("fertilize")
    if not svc:
        raise HTTPException(500, "fertilize 服务未就绪")
    result = svc.suggest_quality_check(fertilize_id)
    if not result.get("ok"):
        raise HTTPException(404, result.get("error", "生成失败"))
    return result


@router.get("/pesticide-quality/{pesticide_id}")
def pesticide_to_quality(pesticide_id: int):
    """农药喷洒 → 药残检测建议"""
    svc = SERVICES.get("pesticide")
    if not svc:
        raise HTTPException(500, "pesticide 服务未就绪")
    result = svc.suggest_residue_check(pesticide_id)
    if not result.get("ok"):
        raise HTTPException(404, result.get("error", "生成失败"))
    return result


@router.get("/harvest-storage/{harvest_id}")
def harvest_to_storage(harvest_id: int):
    """收割完成 → 仓储入库建议"""
    svc = SERVICES.get("harvest")
    if not svc:
        raise HTTPException(500, "harvest 服务未就绪")
    result = svc.to_storage_entry(harvest_id)
    if not result.get("ok"):
        raise HTTPException(404, result.get("error", "生成失败"))
    return result


@router.get("/drying-quality/{batch_id}")
def drying_to_quality(batch_id: int):
    """烘干完成 → 水分质检建议"""
    svc = SERVICES.get("drying")
    if not svc:
        raise HTTPException(500, "drying 服务未就绪")
    result = svc.suggest_moisture_check(batch_id)
    if not result.get("ok"):
        raise HTTPException(404, result.get("error", "生成失败"))
    return result


@router.get("/task-machine/{task_id}")
def task_to_machine(task_id: int):
    """任务调度 → 农机调配"""
    svc = SERVICES.get("task")
    if not svc:
        raise HTTPException(500, "task 服务未就绪")
    result = svc.match_machine(task_id)
    if not result.get("ok"):
        raise HTTPException(404, result.get("error", "匹配失败"))
    return result


@router.get("/change-hold-plan")
def change_hold_plan():
    """变更签收 → 种植计划 action_hold 阻塞检查"""
    svc = SERVICES.get("change")
    if not svc:
        raise HTTPException(500, "change 服务未就绪")
    return svc.check_hold_plan()


@router.get("/progress-dashboard")
def progress_dashboard():
    """进度看板 → 汇总所有模块状态"""
    svc = SERVICES.get("progress")
    if not svc:
        raise HTTPException(500, "progress 服务未就绪")
    return svc.aggregate_all_modules()


@router.get("/handover-freeze")
def handover_freeze():
    """农事交接 → 冻结未完成项"""
    svc = SERVICES.get("handover")
    if not svc:
        raise HTTPException(500, "handover 服务未就绪")
    return svc.freeze_incomplete()