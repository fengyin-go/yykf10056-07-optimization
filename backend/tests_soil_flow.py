"""测土筛选 → 配方采用 → 实际施肥 → 复查回写 的链路验收脚本。

用法（后端不要另起，脚本自己用临时库）：
    WORKBENCH_DB=/tmp/soil-flow.sqlite3 .venv/bin/python tests_soil_flow.py
"""
from __future__ import annotations

import json
import os
import sys

os.environ.setdefault("WORKBENCH_DB", "/tmp/soil-flow-test.sqlite3")
if os.path.exists(os.environ["WORKBENCH_DB"]):
    os.remove(os.environ["WORKBENCH_DB"])

from app.services import SERVICES, soilflow  # noqa: E402
from app.services.errors import ServiceError  # noqa: E402
from app.store import store  # noqa: E402

PASS = 0


def check(label: str, condition: bool, detail: str = "") -> None:
    global PASS
    if not condition:
        print(f"FAIL {label} {detail}")
        raise SystemExit(1)
    PASS += 1
    print(f"ok   {label}{('  ' + detail) if detail else ''}")


def issue(field_code: str, date: str, soil_no: str, field_id: int | None = None):
    with store.edit_many(["adoption", "adoptionlog"]):
        return soilflow.issue_adoption(
            {"田块编号": field_code, "采样日期": date, "测土登记编号": soil_no,
             "田块登记id": field_id}
        )


def fertilize(key: str, **values):
    with store.edit_many(["adoption", "fertilize", "recheck", "adoptionlog"]):
        return soilflow.fertilize_entry(key, values)


def main() -> None:
    # 1. 按田块 + 采样日期筛选，同名田块分别核实
    bundle = SERVICES["soil"].candidates("B6")
    check("B6 同名田块 2 条", bundle["同名田块数"] == 2, bundle["同名田块提示"])
    check("B6 候选测土 2 条", bundle["候选测土数"] == 2)
    check("迟到复测 22 超过复核线 20", bundle["复查冲突"]["复测氮值"] == "22")
    check("冲突时不可开具采用单", bundle["可开具采用单"] is False)
    exact = SERVICES["soil"].candidates("B6", "2026-09-02")
    check("按采样日期精确到初测", [s["氮含量"] for s in exact["候选测土"]] == ["18"])
    field_match = SERVICES["field"].match_soil_data(4)
    check("田块登记按编号定位而非土壤类型", field_match["matched_soil_count"] == 2)
    check("样本区分同名采样", exact["样本"][0]["氮值序列"] == ["18"])

    # 2. 复测冲突时新申请被拦，不得借用旧值
    try:
        issue("B6", "2026-09-02", "SOIL-B6-0902", 4)
        check("冲突下新申请被拒", False)
    except ServiceError as error:
        check("冲突下新申请被拒", "不得再借用旧值 18" in str(error), str(error))

    # 3. 主管放行已受理原单 → 从施肥入口按原采用单实际提交
    adoption = soilflow.adoption_by_no("ADOPT-B6-001")
    with store.edit_many(["adoption", "adoptionlog"]):
        soilflow.continue_original(adoption)
    record, replayed, _ = fertilize("ADOPT-B6-001", 用量公斤="175", 田块范围="B6 北片 12.5 亩")
    check("按 18 办完保持旧来源", record["配方氮值"] == "18")
    check("采用依据写进施肥记录", record["采用依据"] == "SOIL-B6-0902 / 氮18")

    # 4. 应答中断后按原编号恢复：不新起第二笔
    again, replayed_again, _ = fertilize("ADOPT-B6-001")
    check("恢复返回同一笔", again["id"] == record["id"], f"id={again['id']}")
    check("恢复标记为重放", replayed_again is True)
    trace = soilflow.result_bundle("ADOPT-B6-001")
    check("同一采用单只一笔施肥", trace["同一采用单号施肥笔数"] == 1)
    check("追溯原采用凭据为 18", trace["原采用凭据"]["采用氮值"] == "18")
    check("追溯实际施肥范围", trace["实际施肥范围"]["田块范围"] == "B6 北片 12.5 亩")
    check("追溯新结果需要复核", trace["需要复核的新结果"]["复测氮值"] == "22")
    check("实际采用依据与采用单同源",
          trace["需要复核的新结果"]["采用依据"] == trace["原采用凭据"]["采用依据"])

    # 5. 已施用地块沿用历史配方，从原凭据看当时的 18
    b7 = soilflow.result_bundle("ADOPT-B7-001")
    check("B7 历史氮值 18", b7["原采用凭据"]["采用氮值"] == "18")
    check("B7 无复查冲突", b7["需要复核的新结果"] is None)

    # 6. 按 18 办完后复查仍未完成：新请求继续被拦，直到复核通过
    try:
        issue("B6", "2026-10-12", "SOIL-B6-1012", 4)
        check("办完旧单后新请求仍不准借旧值", False)
    except ServiceError as error:
        check("办完旧单后新请求仍不准借旧值", "先完成复核" in str(error), str(error))
    with store.edit_many(["recheck", "adoption", "adoptionlog"]):
        _, message = SERVICES["recheck"].run_action(1, "复核通过")
    check("历史用量复核通过", "复核已通过" in message, message)

    # 7. 暂停分支：现场确认未施用、交回料袋 → 收回资格并真正发起复核
    pair = issue("B6", "2026-10-12", "SOIL-B6-1012", 4)
    check("复核后可按新值重开", pair["采用氮值"] == "22")
    fresh = soilflow.adoption_by_no(pair["采用单号"])
    try:
        with store.edit_many(["adoption", "recheck", "adoptionlog"]):
            soilflow.suspend(fresh, {})
        check("未确认未施用不得暂停", False)
    except ServiceError:
        check("未确认未施用不得暂停", True)
    with store.edit_many(["adoption", "recheck", "adoptionlog"]):
        recheck = soilflow.suspend(fresh, {"未施用确认": "是", "料袋交回": "是"})
    check("暂停后从原单发起复核", recheck["原采用单号"] == pair["采用单号"])
    try:
        fertilize(pair["采用单号"])
        check("暂停后实际用肥被拦", False)
    except ServiceError as error:
        check("暂停后实际用肥被拦", "已暂停" in str(error), str(error))

    with store.edit_many(["recheck", "adoption", "adoptionlog"]):
        _, message = SERVICES["recheck"].run_action(recheck["id"], "复核通过")
    check("复核通过收回原资格", "复核已通过" in message, message)
    check("采用单进入已复核",
          soilflow.adoption_by_no(pair["采用单号"])["status"] == "已复核")
    ledger = soilflow.recheck_rows(field_code="B6")
    check("复查台账挂原采用单", any(r["原采用单号"] == "ADOPT-B6-001" for r in ledger))

    # 8. 非本单田块不得顺带办理，范围不得超出
    try:
        fertilize("ADOPT-B7-001", 田块编号="B6")
        check("不跨到 B6 办理", False)
    except ServiceError:
        check("不跨到 B6 办理", True)
    try:
        fertilize("ADOPT-B7-001", 田块范围="B6 北片 12.5 亩")
        check("不超出原采用范围", False)
    except ServiceError:
        check("不超出原采用范围", True)

    # 9. 采样历史和用量分开核实
    usage = soilflow.history_usage("B6")
    check("历史用量逐笔带采用单号",
          all(r.get("采用单号") for r in usage["records"]))
    # 恢复后原待确认那笔转为已确认，不再重复计入“结果未知”。
    check("结果未知不混入已确认合计",
          usage["confirmed_count"] == 1 and usage["pending_count"] == 0
          and usage["confirmed_kg"] == 175)

    print(f"\n{PASS} checks passed")


if __name__ == "__main__":
    main()
