"""交接归档共用逻辑：文件有效性、材料状态、报告版本和核验记录。

材料能否核验，取决于同分区同编号的报告是否真的签发并被审核员签收，加上原件
是否已经交到；正式送审只采用核验记录里的版本，后来补签的 T3 不能顶替已撤回的 T1。
"""
from __future__ import annotations

from typing import Any

from app.store import store

HANDOVER_MODULE = "completion_handover"
GAP_MODULE = "handover_gap"
INSPECTION_MODULE = "handover_inspection"
REPORT_MODULE = "test_report"


def today(stamp: str | None = None) -> str:
    return stamp or "2026-12-01"


def next_id(rows: list[dict[str, Any]], start: int = 1) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=start - 1) + 1


def is_signed(report: dict[str, Any]) -> bool:
    """审核员签收、报告已签发且没有撤回，才算能用于核验的有效文件。"""
    return (
        bool(report.get("签收人"))
        and report.get("status") == "已确认"
        and not report.get("撤回日")
    )


def material_number(material: dict[str, Any]) -> str:
    return str(material.get("补件报告编号") or material.get("验收材料编号") or "")


def material_reports(material: dict[str, Any]) -> list[dict[str, Any]]:
    """同一分区、同一编号的报告；替代件（T3 替 T1）靠“替代原编号”挂回同一份材料。

    B区同名的 T1 报告分区对不上，不算 A区 H1 的材料；撤回件也不会自动复活。
    """
    number = material_number(material)
    partition = str(material.get("分区") or "")
    origin = str(material.get("验收材料编号", ""))
    return [
        row for row in store.rows(REPORT_MODULE)
        if str(row.get("分区", "")) == partition
        and (
            str(row.get("报告编号", "")) == number
            or str(row.get("替代原编号", "")) == origin
        )
    ]


def usable_report(material: dict[str, Any]) -> dict[str, Any] | None:
    """取这份材料上真正能用的一份报告：已签发、已签收、未撤回。

    优先使用已经核验过的那一版；否则按签发先后取最早签收的一版，
    后来补签的 T3 不会把已办回执里的版本顶掉。
    """
    candidates = [
        row for row in material_reports(material)
        if is_signed(row) and not row.get("撤回日")
    ]
    if not candidates:
        return None
    verified = material.get("核验版本")
    if verified:
        match = next(
            (
                row for row in candidates
                if report_version(row) == str(verified)
            ),
            None,
        )
        if match is not None:
            return match
    return min(
        candidates,
        key=lambda row: (
            str(row.get("签收日期") or "9999-12-31"),
            int(row.get("id", 0)),
        ),
    )


def report_version(report: dict[str, Any]) -> str:
    return str(report.get("版本") or report.get("id"))


def original_matches(material: dict[str, Any]) -> bool:
    """原件是否对应当前可用的那一版文件。

    T1 撤回后，之前交来的 T1 原件不能再当 T3 的原件用；T3 的原件要单独签收，
    签收后才会把“原件报告编号”换成 T3 的版本。
    """
    report = usable_report(material)
    if report is None or not material.get("原件收到日"):
        return False
    received = str(material.get("原件报告编号") or "")
    return bool(received) and received == report_version(report)


def material_state(material: dict[str, Any]) -> str:
    """交接视图的三类状态。核验等原件，报告签收但原件没到仍是“待原件”。"""
    if material.get("status") == "已核验":
        return "已收"
    if original_matches(material):
        return "可核验"
    return "待原件"


def blocker(material: dict[str, Any]) -> str:
    """给出不能核验的原因，看板直接展示。"""
    number = material.get("验收材料编号")
    issued = [
        row for row in material_reports(material)
        if row.get("status") == "已确认" and not row.get("撤回日")
    ]
    if not issued:
        return f"{number} 报告尚未签发"
    signed = [row for row in issued if is_signed(row)]
    if not signed:
        pending = max(issued, key=lambda row: int(row.get("id", 0))
                      if str(row.get("id", "")).isdigit() else 0)
        return f"{pending.get('报告编号')} 待签收，原件未交"
    if not material.get("原件收到日"):
        return f"{number} 仍待原件"
    if not original_matches(material):
        # 已经签收过旧版本，但原件对应的是那一版；替代件要单独签收才算原件到馆。
        return f"{number} 原件仍是旧版，待单独签收替代件"
    return ""


def material_ready(material: dict[str, Any]) -> bool:
    """能进入核验：这一版文件已签发签收，且原件对应的就是这一版。"""
    return (
        material.get("status") in ("已核验", "已关闭")
        or original_matches(material)
    )


def find_gap(material_id: int | None) -> dict[str, Any] | None:
    return next(
        (
            row for row in store.rows(GAP_MODULE)
            if row.get("交接事项") == material_id
            and row.get("缺口状态") != "已关闭"
        ),
        None,
    )


def save_receipt(gap: dict[str, Any], receipt: dict[str, Any]) -> bool:
    """同一份补件只留一次回执，按报告编号和报告版本去重；有新版本才追加。"""
    receipts = gap.setdefault("补件回执", [])
    duplicate = next(
        (
            item for item in receipts
            if item.get("报告编号") == receipt["报告编号"]
            and item.get("报告版本") == receipt["报告版本"]
        ),
        None,
    )
    if duplicate is not None:
        return False
    receipts.append(receipt)
    return True


def verify_material(
    material: dict[str, Any], *, mode: str, auditor: str, stamp: str | None = None
) -> dict[str, Any]:
    """把材料记成已核验并写一条核验记录；版本取该次实际核验的文件，不是最新签发件。"""
    report = usable_report(material)
    version = (
        report_version(report) if report
        else str(material.get("补件报告编号") or material.get("验收材料编号"))
    )
    material["status"] = "已核验"
    material["pending"] = False
    material["核验日期"] = today(stamp)
    material["核验人"] = auditor
    material["核验方式"] = mode
    material["核验版本"] = version
    gap = find_gap(material.get("id"))
    if gap is not None:
        gap["缺口状态"] = "已关闭"
        gap["status"] = "已关闭"
        gap["pending"] = False
        gap["关闭日期"] = material["核验日期"]
    return {
        "验收材料编号": material.get("验收材料编号"),
        "报告编号": (report or {}).get("报告编号") or material.get("验收材料编号"),
        "报告版本": version,
        "核验方式": mode,
        "核验人": auditor,
        "核验日期": material["核验日期"],
    }
