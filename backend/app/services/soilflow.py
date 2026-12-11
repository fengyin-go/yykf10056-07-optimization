"""测土筛选 → 配方采用 → 实际施肥 → 复查回写的共享链路。

几个约定：
- 田块、样本、历史用量都按“田块编号 + 采样日期 + 登记编号”定位，不做名称模糊匹配；
- 同名田块是两条独立的田块登记，必须靠 id / 备注分清；
- 采用单是施肥岗唯一可追查的凭据，采用依据一经受理就固定，后续复测只走复查台账。
"""
from __future__ import annotations

from typing import Any

from app.services.errors import ServiceError
from app.store import store

REVIEW_LINE_DEFAULT = 20.0
ACTIVE_RECHECK = ("待复核", "复核中")
FERTILIZE_DONE = ("待确认", "已确认")
# 按亩锁定用量（公斤/亩），示例口径，方便从原采用单直接带出锁定用量。
DEFAULT_KG_PER_MU = 14.0


def text(value: Any) -> str:
    return str(value if value is not None else "").strip()


def number(value: Any) -> float | None:
    try:
        return float(text(value))
    except (TypeError, ValueError):
        return None


def next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def evidence(soil: dict[str, Any]) -> str:
    """实际采用依据的统一表述：采用单与复查台账引用同一个字符串。"""
    return f"{text(soil.get('登记编号'))} / 氮{text(soil.get('氮含量'))}"


def field_registrations(field_code: str) -> list[dict[str, Any]]:
    code = text(field_code).casefold()
    return [
        row for row in store.rows("field")
        if text(row.get("田块编号")).casefold() == code
    ]


def soil_rows(field_code: str, sample_date: str | None = None) -> list[dict[str, Any]]:
    code = text(field_code).casefold()
    rows = [
        row for row in store.rows("soil")
        if text(row.get("田块编号")).casefold() == code
    ]
    if sample_date:
        rows = [row for row in rows if text(row.get("采样日期")) == text(sample_date)]
    return sorted(rows, key=lambda row: (text(row.get("采样日期")), int(row.get("id", 0))))


def adoption_rows() -> list[dict[str, Any]]:
    return list(store.rows("adoption"))


def adoption_by_no(value: Any) -> dict[str, Any] | None:
    key = text(value)
    if not key:
        return None
    for row in adoption_rows():
        if key in (text(row.get("采用单号")), text(row.get("登记编号"))):
            return row
    return None


def recheck_rows(
    field_code: str | None = None,
    adoption_no: str | None = None,
    statuses: tuple[str, ...] | None = None,
) -> list[dict[str, Any]]:
    rows = list(store.rows("recheck"))
    if field_code:
        code = text(field_code).casefold()
        rows = [row for row in rows if text(row.get("田块编号")).casefold() == code]
    if adoption_no:
        rows = [row for row in rows if text(row.get("原采用单号")) == text(adoption_no)]
    if statuses:
        rows = [row for row in rows if row.get("status") in statuses]
    return sorted(rows, key=lambda row: (text(row.get("登记编号")), int(row.get("id", 0))))


def conflicting_recheck(field_code: str) -> dict[str, Any] | None:
    """复测值超过复核线且尚未复核完的复查单，是“新申请先复核”的拦截依据。"""
    for row in recheck_rows(field_code=field_code, statuses=ACTIVE_RECHECK):
        measured = number(row.get("复测氮值"))
        line = number(row.get("复核线")) or REVIEW_LINE_DEFAULT
        if measured is not None and measured > line:
            return row
    return None


def completed_recheck(field_code: str) -> dict[str, Any] | None:
    rows = recheck_rows(field_code=field_code, statuses=("已复核",))
    rows = [row for row in rows if number(row.get("复测氮值")) is not None]
    return rows[-1] if rows else None


def history_usage(field_code: str) -> dict[str, Any]:
    """历史用量单独核实：每笔带采用单号和配方氮值，不把未知结果混进已施用合计。"""
    code = text(field_code).casefold()
    records = [
        row for row in store.rows("fertilize")
        if text(row.get("田块编号")).casefold() == code
    ]
    confirmed = [row for row in records if row.get("status") == "已确认"]
    pending = [row for row in records if row.get("status") == "待确认"]
    return {
        "records": records,
        "confirmed_count": len(confirmed),
        "pending_count": len(pending),
        "confirmed_kg": round(sum(number(row.get("用量公斤")) or 0 for row in confirmed), 2),
        "pending_kg": round(sum(number(row.get("用量公斤")) or 0 for row in pending), 2),
    }


def sample_units(soils: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按样本编号分组：同一采样点位的初测与迟到复测要分别列出来。"""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in soils:
        key = text(row.get("样本编号")) or text(row.get("登记编号")) or f"soil-{row.get('id')}"
        grouped.setdefault(key, []).append(row)
    return [
        {
            "样本编号": key,
            "采样次数": len(rows),
            "氮值序列": [text(row.get("氮含量")) for row in rows],
            "samples": rows,
        }
        for key, rows in grouped.items()
    ]


def candidate_bundle(
    field_code: str,
    sample_date: str | None = None,
    field_id: int | None = None,
) -> dict[str, Any]:
    regs = field_registrations(field_code)
    if not regs:
        raise ServiceError(f"田块编号 {text(field_code) or '（空）'} 未登记")
    selected = regs
    if field_id is not None:
        selected = [row for row in regs if int(row.get("id", 0)) == int(field_id)]
        if not selected:
            raise ServiceError(f"田块登记 {field_id} 与田块编号 {field_code} 不匹配")
    soils = soil_rows(field_code, sample_date)
    conflict = conflicting_recheck(field_code)
    review = completed_recheck(field_code)
    usage = history_usage(field_code)
    return {
        "ok": True,
        "田块编号": text(field_code),
        "采样日期": text(sample_date) or None,
        "田块登记": selected,
        "同名田块数": len(regs),
        "同名田块提示": (
            f"田块编号 {text(field_code)} 有 {len(regs)} 条同名登记，请按登记 id 和备注分别核实"
            if len(regs) > 1 else "田块编号唯一"
        ),
        "候选测土": soils,
        "候选测土数": len(soils),
        "样本": sample_units(soils),
        "历史用量": usage,
        "复查冲突": conflict,
        "已完成复核": review,
        "可开具采用单": bool(soils) and conflict is None,
    }


def _scope_of(field: dict[str, Any], field_code: str) -> str:
    note = text(field.get("备注说明"))
    area = text(field.get("面积亩"))
    label = note.split("，")[0] if note else "本登记地块"
    return f"{field_code} {label} {area} 亩".strip()


def issue_adoption(values: dict[str, Any]) -> dict[str, Any]:
    """按田块 + 采样日期开采用单；复测冲突时先拦住新申请。"""
    field_code = text(values.get("田块编号"))
    sample_date = text(values.get("采样日期"))
    soil_no = text(values.get("测土登记编号") or values.get("登记编号"))
    if not field_code:
        raise ServiceError("开具采用单必须指定田块编号")
    regs = field_registrations(field_code)
    if not regs:
        raise ServiceError(f"田块编号 {field_code} 未登记")
    field_id = values.get("田块登记id") or values.get("田块id")
    if field_id is not None and text(field_id):
        regs = [row for row in regs if str(row.get("id")) == text(field_id)]
        if not regs:
            raise ServiceError(f"田块登记 {field_id} 不属于田块 {field_code}")
    if len(regs) > 1:
        raise ServiceError(
            f"田块编号 {field_code} 有 {len(regs)} 条同名登记，请先指定田块登记 id"
        )
    field = regs[0]
    soils = soil_rows(field_code, sample_date)
    if soil_no:
        soils = [row for row in soils if text(row.get("登记编号")) == soil_no]
    if not soils:
        raise ServiceError(f"田块 {field_code} 在采样日期 {sample_date or '（未指定）'} 没有测土记录")
    if len(soils) > 1:
        raise ServiceError(
            f"田块 {field_code} 在 {sample_date} 有 {len(soils)} 条测土记录，请指定测土登记编号"
        )
    soil = soils[0]

    active = conflicting_recheck(field_code)
    if active:
        raise ServiceError(
            f"田块 {field_code} 复测氮值 {text(active.get('复测氮值'))} 超过复核线 "
            f"{text(active.get('复核线'))}，新申请须先完成复核（{text(active.get('复核单号'))}），"
            f"不得再借用旧值 {text(active.get('原采用氮值'))}"
        )
    review = completed_recheck(field_code)
    if review:
        latest = soil_rows(field_code)[-1]
        if text(soil.get("登记编号")) != text(latest.get("登记编号")):
            raise ServiceError(
                f"复测 {text(review.get('复测氮值'))} 已生效，不得再采用旧采样值 "
                f"{text(soil.get('氮含量'))}（{text(soil.get('登记编号'))}）"
            )
        nitrogen = text(latest.get("氮含量"))
        basis = f"{evidence(latest)}（复核 {text(review.get('复核单号'))}）"
        soil_used = latest
    else:
        nitrogen = text(soil.get("氮含量"))
        basis = evidence(soil)
        soil_used = soil

    for row in adoption_rows():
        if (
            text(row.get("田块编号")).casefold() == field_code.casefold()
            and text(row.get("测土登记编号")) == text(soil_used.get("登记编号"))
            and row.get("status") in ("已受理", "已施用")
        ):
            raise ServiceError(
                f"该采样已有采用单 {text(row.get('采用单号'))}（{row.get('status')}），请直接沿用"
            )

    # 必须取仓内可写的列表本身，list(...) 拷贝会让新单落不了盘。
    rows = store.rows("adoption")
    sequence = len([row for row in rows if text(row.get("田块编号")) == field_code]) + 1
    adoption_no = f"ADOPT-{field_code}-{sequence:03d}"
    area = number(field.get("面积亩")) or 0
    locked = text(values.get("锁定用量公斤"))
    if not locked:
        locked = f"{area * DEFAULT_KG_PER_MU:.0f}" if area else ""
    scope = text(values.get("采用范围")) or _scope_of(field, field_code)
    row = {
        "id": next_id(rows),
        "status": "已受理",
        "pending": True,
        "abnormal": False,
        "采用单号": adoption_no,
        "田块编号": field_code,
        "田块登记id": field.get("id"),
        "测土登记编号": text(soil_used.get("登记编号")),
        "采样日期": text(soil_used.get("采样日期")),
        "采用氮值": nitrogen,
        "采用依据": basis,
        "配方": f"{field_code} 采样{text(soil_used.get('采样日期'))}配方（氮{nitrogen}）",
        "采用范围": scope,
        "锁定用量公斤": locked,
        "复核启用": "否",
        "复核线": text(values.get("复核线")) or f"{REVIEW_LINE_DEFAULT:.0f}",
        "岗位": text(values.get("岗位")) or "施肥岗",
        "登记编号": adoption_no,
        "负责人": text(values.get("负责人")) or text(field.get("负责人")),
        "生效版本": "v1",
        "备注说明": text(values.get("备注说明")) or "按测土候选开具",
    }
    rows.append(row)
    add_log(row, "开具采用单", f"采用依据 {basis}，锁定用量 {locked or '—'} 公斤")
    return row


def _pick_recheck(adoption: dict[str, Any]) -> dict[str, Any] | None:
    rows = recheck_rows(adoption_no=text(adoption.get("采用单号")))
    active = [row for row in rows if row.get("status") in ACTIVE_RECHECK]
    if active:
        return active[-1]
    return rows[-1] if rows else None


def add_log(
    adoption: dict[str, Any],
    action: str,
    result: str,
    operator: str | None = None,
) -> dict[str, Any]:
    rows = store.rows("adoptionlog")
    row = {
        "id": next_id(rows),
        "status": action,
        "pending": False,
        "abnormal": False,
        "采用单号": text(adoption.get("采用单号")),
        "动作": action,
        "原采用依据": text(adoption.get("采用依据")),
        "时间": "2026-12-11 09:00",
        "操作人": operator or text(adoption.get("负责人")) or "农技员",
        "结果": result,
        "登记编号": f"ALOG-{next_id(rows):04d}",
        "负责人": text(adoption.get("负责人")),
        "生效版本": "v1",
        "备注说明": "",
    }
    rows.append(row)
    return row


def start_recheck(adoption: dict[str, Any]) -> dict[str, Any]:
    """从原采用单真正发起复核；已有未完结复查单则复用。"""
    existing = _pick_recheck(adoption)
    if existing and existing.get("status") in ACTIVE_RECHECK:
        return existing
    field_code = text(adoption.get("田块编号"))
    latest = soil_rows(field_code)[-1] if soil_rows(field_code) else None
    if not latest:
        raise ServiceError(f"田块 {field_code} 没有可复核的测土记录")
    rows = store.rows("recheck")
    sequence = len([row for row in rows if text(row.get("田块编号")) == field_code]) + 1
    row = {
        "id": next_id(rows),
        "status": "待复核",
        "pending": True,
        "abnormal": True,
        "复核单号": f"RECHECK-{field_code}-{sequence:03d}",
        "田块编号": field_code,
        "原采用单号": text(adoption.get("采用单号")),
        "原采用氮值": text(adoption.get("采用氮值")),
        "原采用依据": text(adoption.get("采用依据")),
        "复测登记编号": text(latest.get("登记编号")),
        "复测氮值": text(latest.get("氮含量")),
        "复核线": text(adoption.get("复核线")) or f"{REVIEW_LINE_DEFAULT:.0f}",
        "触发原因": "现场确认未施用、料袋已交回，暂停原资格后重核",
        "处理": "原资格暂停，待复核放行",
        "登记编号": f"RECHECK-{field_code}-{sequence:03d}",
        "负责人": text(adoption.get("负责人")),
        "生效版本": "v1",
        "备注说明": "",
    }
    rows.append(row)
    add_log(adoption, "暂停原资格并发起复核", f"复查单 {row['复核单号']}，复测 {row['复测氮值']}")
    return row


def scope_matches(adoption: dict[str, Any], scope: str) -> bool:
    original = text(adoption.get("采用范围"))
    return not scope or scope == original


def submit_fertilize(
    adoption_no: str,
    values: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], bool, dict[str, Any]]:
    """从施肥记录实际提交用肥；同一采用单只保留一笔，应答中断后按原编号恢复。"""
    values = values or {}
    adoption = adoption_by_no(adoption_no)
    if adoption is None:
        raise ServiceError(f"采用单 {text(adoption_no)} 不存在")
    if adoption.get("status") == "已暂停":
        raise ServiceError(
            f"采用单 {text(adoption.get('采用单号'))} 已暂停，实际用肥已拦截；请先完成复核"
        )
    if adoption.get("status") == "已复核":
        raise ServiceError(
            f"采用单 {text(adoption.get('采用单号'))} 原资格已收回，不能再实际施用"
        )

    field_code = text(adoption.get("田块编号"))
    requested_field = text(values.get("田块编号"))
    if requested_field and requested_field.casefold() != field_code.casefold():
        raise ServiceError(
            f"本次施肥入口只办理采用单对应田块 {field_code}，不能顺带办理 {requested_field}"
        )
    scope = text(values.get("田块范围")) or text(adoption.get("采用范围"))
    if not scope_matches(adoption, scope):
        raise ServiceError(
            f"施肥范围「{scope}」超出原采用范围「{text(adoption.get('采用范围'))}」，不能办理"
        )
    locked = number(adoption.get("锁定用量公斤"))
    if locked is None:
        # 老采用单没有单独列锁定用量时，从“锁定用量 175 公斤”之类的结果里取。
        import re
        found = re.search(r"锁定用量\s*(\d+(?:\.\d+)?)", text(adoption.get("备注说明")) + text(adoption.get("结果")))
        locked = float(found.group(1)) if found else None
    # 施肥入口只提交实际用肥信息；用量缺省时从原采用单带出锁定用量。
    amount = number(values.get("用量公斤")) if text(values.get("用量公斤")) else locked
    if amount is None:
        raise ServiceError("缺少用量公斤，无法办理")
    if locked is not None and amount > locked:
        raise ServiceError(f"用量 {amount:g} 公斤超过原采用单锁定用量 {locked:g} 公斤")

    rows = store.rows("fertilize")
    existing = [
        row for row in rows
        if text(row.get("采用单号")) == text(adoption.get("采用单号"))
        and row.get("status") in FERTILIZE_DONE
    ]
    replayed = bool(existing)
    if existing:
        fertilize = existing[0]
        if fertilize.get("status") == "待确认":
            fertilize["status"] = "已确认"
            fertilize["pending"] = False
    else:
        sequence = len([
            row for row in rows if text(row.get("田块编号")) == field_code
        ]) + 1
        fertilize = {
            "id": next_id(rows),
            "status": "已确认",
            "pending": False,
            "abnormal": False,
            "施肥日期": text(values.get("施肥日期")) or "2026-12-11",
            "肥料种类": text(values.get("肥料种类")) or "尿素",
            "用量公斤": f"{amount:g}",
            "施用方式": text(values.get("施用方式")) or "撒施",
            "田块编号": field_code,
            "采用单号": text(adoption.get("采用单号")),
            "配方氮值": text(adoption.get("采用氮值")),
            "田块范围": scope,
            "采用依据": text(adoption.get("采用依据")),
            "登记编号": f"FERT-{field_code}-{sequence:02d}",
            "负责人": text(adoption.get("负责人")),
            "生效版本": "v1",
            "备注说明": "按原采用单提交",
        }
        rows.append(fertilize)

    if not text(fertilize.get("采用依据")):
        fertilize["采用依据"] = text(adoption.get("采用依据"))
    adoption["status"] = "已施用"
    adoption["pending"] = False
    adoption["实际施肥登记编号"] = text(fertilize.get("登记编号"))
    adoption["实际施肥范围"] = text(fertilize.get("田块范围"))
    adoption["实际用量公斤"] = text(fertilize.get("用量公斤"))
    _writeback_recheck(adoption, fertilize)
    add_log(
        adoption,
        "按原采用单施用",
        f"{text(fertilize.get('登记编号'))} 范围 {text(fertilize.get('田块范围'))}，"
        f"用量 {text(fertilize.get('用量公斤'))} 公斤"
        + ("（按原编号恢复）" if replayed else ""),
    )
    return fertilize, replayed, adoption


def fertilize_entry(adoption_key: str, values: dict[str, Any]) -> tuple[dict[str, Any], bool, dict[str, Any]]:
    """施肥入口总闸：按采用单号办理，结果未知时按原编号恢复同一笔。"""
    key = text(adoption_key)
    if not key:
        raise ServiceError("施肥入口必须带原采用单号或施肥登记编号")
    adoption = adoption_by_no(key)
    if adoption is None:
        raise ServiceError(f"采用单 {key} 不存在")
    if text(adoption.get("测土登记编号")) and not text(values.get("采用单号")):
        values = {**values, "采用单号": key}
    return submit_fertilize(key, values)


def _writeback_recheck(adoption: dict[str, Any], fertilize: dict[str, Any]) -> dict[str, Any]:
    """施肥确认回写复查台账，采用单和复查单引用同一份实际采用依据。"""
    rows = store.rows("recheck")
    recheck = _pick_recheck(adoption)
    if recheck is None:
        field_code = text(adoption.get("田块编号"))
        sequence = len([row for row in rows if text(row.get("田块编号")) == field_code]) + 1
        recheck = {
            "id": next_id(rows),
            "status": "已复核",
            "pending": False,
            "abnormal": False,
            "复核单号": f"RECHECK-{field_code}-{sequence:03d}",
            "田块编号": field_code,
            "原采用单号": text(adoption.get("采用单号")),
            "原采用氮值": text(adoption.get("采用氮值")),
            "复测登记编号": "—",
            "复测氮值": "—",
            "复核线": text(adoption.get("复核线")),
            "触发原因": "施肥确认留档",
            "处理": "已按原配方施用",
            "登记编号": f"RECHECK-{field_code}-{sequence:03d}",
            "负责人": text(adoption.get("负责人")),
            "生效版本": "v1",
            "备注说明": "",
        }
        rows.append(recheck)
    recheck["采用单号"] = text(adoption.get("采用单号"))
    recheck["采用依据"] = text(adoption.get("采用依据"))
    recheck["实际施肥登记编号"] = text(fertilize.get("登记编号"))
    recheck["实际施肥范围"] = text(fertilize.get("田块范围"))
    recheck["实际用量公斤"] = text(fertilize.get("用量公斤"))
    if recheck.get("status") in ACTIVE_RECHECK:
        recheck["处理"] = "原单已按旧值在原范围办完；新申请须待复核"
    return recheck


def result_bundle(key: Any) -> dict[str, Any]:
    """按原编号恢复：原采用凭据、实际施肥范围、需要复核的新结果分开展示。"""
    adoption = adoption_by_no(key)
    if adoption is None:
        # 也允许直接传施肥登记编号。
        for row in store.rows("fertilize"):
            if text(row.get("登记编号")) == text(key):
                adoption = adoption_by_no(row.get("采用单号"))
                break
    if adoption is None:
        raise ServiceError(f"采用单或施肥登记编号 {text(key)} 不存在")
    fertilizes = [
        row for row in store.rows("fertilize")
        if text(row.get("采用单号")) == text(adoption.get("采用单号"))
    ]
    recheck = _pick_recheck(adoption)
    return {
        "ok": True,
        "采用单号": text(adoption.get("采用单号")),
        "原采用凭据": {
            "采用单号": text(adoption.get("采用单号")),
            "采用依据": text(adoption.get("采用依据")),
            "测土登记编号": text(adoption.get("测土登记编号")),
            "采样日期": text(adoption.get("采样日期")),
            "采用氮值": text(adoption.get("采用氮值")),
            "复核线": text(adoption.get("复核线")),
            "采用范围": text(adoption.get("采用范围")),
            "锁定用量公斤": text(adoption.get("锁定用量公斤")),
        },
        "实际施肥范围": {
            "登记编号": text(fertilizes[0].get("登记编号")) if fertilizes else "",
            "状态": fertilizes[0].get("status") if fertilizes else "未提交",
            "田块范围": text(fertilizes[0].get("田块范围")) if fertilizes else "",
            "用量公斤": text(fertilizes[0].get("用量公斤")) if fertilizes else "",
            "配方氮值": text(fertilizes[0].get("配方氮值")) if fertilizes else "",
            "采用依据": (
                text(fertilizes[0].get("采用依据")) or text(adoption.get("采用依据"))
            ) if fertilizes else "",
        },
        "需要复核的新结果": {
            "复核单号": text(recheck.get("复核单号")),
            "状态": recheck.get("status"),
            "复测登记编号": text(recheck.get("复测登记编号")),
            "复测氮值": text(recheck.get("复测氮值")),
            "复核线": text(recheck.get("复核线")),
            "处理": text(recheck.get("处理")),
            "实际施肥范围": text(recheck.get("实际施肥范围")),
            "采用依据": text(recheck.get("采用依据")),
        } if recheck else None,
        "同一采用单号施肥笔数": len(fertilizes),
        "采用单状态": adoption.get("status"),
    }


def _writable(adoption: dict[str, Any]) -> dict[str, Any]:
    """事务内重新取仓内那一行，避免改到事务外的旧副本。"""
    current = adoption_by_no(adoption.get("采用单号"))
    return current if current is not None else adoption


def check_suspendable(adoption: dict[str, Any], values: dict[str, Any]) -> None:
    if adoption.get("status") != "已受理":
        raise ServiceError(f"采用单当前状态为 {adoption.get('status')}，不能暂停")
    if text(values.get("未施用确认")) not in ("是", "true", "True", "1"):
        raise ServiceError("暂停前须由现场确认未施用")
    if text(values.get("料袋交回")) not in ("是", "true", "True", "1"):
        raise ServiceError("暂停前须确认料袋已交回")
    if any(
        row for row in store.rows("fertilize")
        if text(row.get("采用单号")) == text(adoption.get("采用单号"))
        and row.get("status") == "已确认"
    ):
        raise ServiceError("该采用单已有已确认施肥，不能暂停原资格")


def suspend(adoption: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    adoption = _writable(adoption)
    check_suspendable(adoption, values)
    adoption["status"] = "已暂停"
    adoption["pending"] = True
    adoption["abnormal"] = True
    adoption["复核启用"] = "是"
    adoption["未施用确认"] = "是"
    adoption["料袋交回"] = "是"
    recheck = start_recheck(adoption)
    return recheck


def continue_original(adoption: dict[str, Any]) -> None:
    adoption = _writable(adoption)
    if adoption.get("status") != "已受理":
        raise ServiceError(f"采用单当前状态为 {adoption.get('status')}，不能放行")
    adoption["复核启用"] = "原单放行"
    adoption["pending"] = False
    add_log(adoption, "主管放行原单", "原单及现场实物在原采用范围内办完")
