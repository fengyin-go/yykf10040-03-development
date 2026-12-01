"""竣工移交领域服务：分区交接视图、分区证据缺口处理和正式送审。

交接视图只展示某张移交申请下的验收材料，分开展示“待补”和“已领”，
每条材料再归入“已收 / 可核验 / 仍待原件”。档案员把待补事项领成分区证据缺口
处理单，检测报告凭单补件，审核员从看板申请核验，核验完成后按实际采用的文件送审。
"""
from __future__ import annotations

from typing import Any

from app.services import handover
from app.services.base import BaseModuleService
from app.services.handover import (
    GAP_MODULE,
    HANDOVER_MODULE,
    INSPECTION_MODULE,
    REPORT_MODULE,
    blocker,
    material_ready,
    material_state,
    next_id,
    today,
)
from app.store import store


# 缺口只能由同分区、已签发且未被撤回的报告关闭：报告编号要等于缺口材料编号，
# 或者是明确挂在这份材料上的替代件。B区同名草稿、未签发文件都顶不掉 A区缺口。
def _closes_gap(report: dict[str, Any], gap: dict[str, Any], report_no: str) -> bool:
    origin = str(gap.get("验收材料编号", ""))
    return (
        report.get("status") == "已确认"
        and not report.get("撤回日")
        and str(report.get("分区", "")) == str(gap.get("分区", ""))
        and str(report.get("报告编号", "")) == report_no
        and (
            str(report.get("报告编号", "")) == origin
            or str(report.get("替代原编号", "")) == origin
        )
    )


class CompletionService(BaseModuleService):
    MODULE = "completion"
    ENTITY = "竣工移交"
    OPERATION_TERM = "确认移交"
    LIST_FIELDS = ["移交项目", "移交日期", "接收单位", "移交状态", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["移交项目", "移交日期", "接收单位"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"确认移交": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def project_summary(self) -> dict[str, Any]:
        """汇总全项目各模块状态。"""
        modules = [
            ("inspection", "工序验收"), ("test_report", "检测报告"),
            ("change_order", "变更签证"), ("rectify", "整改记录"),
            ("concrete", "砼浇筑"), ("rebar", "钢筋验收"),
        ]
        items = []
        for mod_key, mod_name in modules:
            rows = store.rows(mod_key)
            total = len(rows)
            confirmed = sum(1 for r in rows if r.get("status") == "已确认")
            abnormal = sum(1 for r in rows if r.get("abnormal"))
            items.append({
                "module": mod_name, "total": total,
                "confirmed": confirmed, "abnormal": abnormal,
                "ready": total > 0 and abnormal == 0 and confirmed == total,
            })
        all_ready = all(item["ready"] for item in items if item["total"] > 0)
        return {
            "items": items,
            "all_ready": all_ready,
            "message": "全部验收通过，可移交" if all_ready
            else "存在异常或未完成项，暂不可移交",
        }

    # ---------- 分区交接视图 ----------

    def handover_board(self, handover_no: str) -> dict[str, Any]:
        """按交接单编号拆成“待补”和“已领”两栏，并给出已收/可核验/仍待原件。"""
        materials = [
            row for row in store.rows(HANDOVER_MODULE)
            if str(row.get("交接单编号", "")) == handover_no
        ]
        if not materials:
            return {
                "handover_no": handover_no, "items": [], "pending": [],
                "claimed": [], "receipts": [], "counts": {},
            }
        gaps = [
            gap for gap in store.rows(GAP_MODULE)
            if str(gap.get("交接单编号", "")) == handover_no
        ]
        gap_by_material = {int(gap.get("交接事项") or 0): gap for gap in gaps}
        pending, claimed, items = [], [], []
        for material in materials:
            gap = gap_by_material.get(int(material.get("id") or 0))
            state = material_state(material)
            card = {
                **material,
                "交接状态": state,
                "仍待原件": state == "待原件",
                "可核验": state == "可核验",
                "核验提示": blocker(material) if state != "已收" else "",
                "缺口": {
                    "id": gap.get("id"),
                    "缺口单号": gap.get("缺口单号"),
                    "缺口状态": gap.get("缺口状态"),
                    "领取日期": gap.get("领取日期"),
                    "补件回执": gap.get("补件回执", []),
                } if gap else None,
            }
            items.append(card)
            if gap is None and material.get("status") in ("待补材料", "已领缺口"):
                pending.append(card)
            elif gap is not None:
                claimed.append(card)
        return {
            "handover_no": handover_no,
            "partition": materials[0].get("分区"),
            "application": materials[0].get("移交申请"),
            "items": items,
            "pending": pending,
            "claimed": claimed,
            "receipts": [
                {
                    "缺口单号": gap.get("缺口单号"),
                    "验收材料编号": gap.get("验收材料编号"),
                    "回执": gap.get("补件回执", []),
                }
                for gap in gaps
            ],
            "counts": {
                "已收": sum(1 for item in items if item["交接状态"] == "已收"),
                "可核验": sum(1 for item in items if item["交接状态"] == "可核验"),
                "待原件": sum(1 for item in items if item["交接状态"] == "待原件"),
            },
        }

    def handover_gaps(self, handover_no: str | None = None) -> dict[str, Any]:
        gaps = list(store.rows(GAP_MODULE))
        if handover_no:
            gaps = [gap for gap in gaps if str(gap.get("交接单编号")) == handover_no]
        return {"items": gaps}

    # ---------- 档案员领缺口 / 检测报告补件 / 原件与签收 ----------

    def claim_gap(
        self, material_id: int, *, handler: str = "档案员"
    ) -> tuple[dict[str, Any] | None, str]:
        """把一条待补事项领成分区证据缺口处理单。"""
        with store.edit_many([HANDOVER_MODULE, GAP_MODULE]):
            material = store.find(HANDOVER_MODULE, material_id)
            if material is None:
                return None, f"交接事项 {material_id} 不存在"
            if material.get("status") != "待补材料":
                return None, (
                    f"「{material.get('验收材料编号')}」当前为{material.get('status')}，无需领取缺口"
                )
            if handover.find_gap(material_id) is not None:
                return None, f"该事项已领「{material.get('缺口单号')}」，请直接补件"
            gaps = store.rows(GAP_MODULE)
            gap = {
                "id": next_id(gaps),
                "status": "待补件",
                "pending": True,
                "abnormal": False,
                "分区": material.get("分区"),
                "交接单编号": material.get("交接单编号"),
                "移交申请": material.get("移交申请"),
                "验收材料编号": material.get("验收材料编号"),
                "交接事项": material_id,
                "缺口单号": f"GAP-{material.get('分区', '')}-{len(gaps) + 1:03d}",
                "缺口状态": "待补件",
                "领用人": handler,
                "领取日期": today(),
                "补件回执": [],
                "原报告编号": "",
            }
            gaps.append(gap)
            material["status"] = "已领缺口"
            material["pending"] = True
            material["缺口单号"] = gap["缺口单号"]
            material["领用状态"] = "已领取"
            return material, f"已领取 {gap['缺口单号']}，可凭单补件"

    def submit_replacement(
        self, gap_id: int, values: dict[str, Any], *, reporter: str = "检测员"
    ) -> tuple[dict[str, Any] | None, str]:
        """检测报告凭缺口单提交补件并同步到交接视图。

        只认同分区、同编号、已签发且未撤回的报告：B区同名报告、草稿或未签发文件
        都不能关闭缺口。补件到位后原件若还没交，视图仍显示“待原件”。
        """
        with store.edit_many([GAP_MODULE, REPORT_MODULE, HANDOVER_MODULE]):
            gap = store.find(GAP_MODULE, gap_id)
            if gap is None:
                return None, f"缺口处理单 {gap_id} 不存在"
            if gap.get("缺口状态") == "已关闭":
                return None, f"{gap.get('缺口单号')} 已关闭，不能再补件"
            report_no = str(values.get("报告编号") or "").strip()
            if not report_no:
                return None, "缺少报告编号，无法补件"
            report = next(
                (row for row in store.rows(REPORT_MODULE) if _closes_gap(row, gap, report_no)),
                None,
            )
            if report is None:
                return None, (
                    f"未找到{gap.get('分区')}已签发的「{report_no}」，不能关闭缺口"
                )
            material = store.find(HANDOVER_MODULE, int(gap.get("交接事项") or 0))
            if material is None:
                return None, f"交接视图里找不到「{gap.get('验收材料编号')}」"
            receipt = {
                "缺口单号": gap.get("缺口单号"),
                "材料编号": gap.get("验收材料编号"),
                "报告编号": report_no,
                "报告版本": str(report.get("版本") or report.get("id")),
                "补件人": reporter,
                "补件日期": today(),
            }
            handover.save_receipt(gap, receipt)
            gap["原报告编号"] = report_no
            gap["缺口状态"] = "已补件"
            gap["status"] = "已补件"
            material["补件报告编号"] = report_no
            if material.get("status") in ("已领缺口", "待补材料"):
                material["status"] = "已收材料"
                material["pending"] = True
            return receipt, f"{report_no} 补件已登记；原件到位并签收后可核验"

    def deliver_original(
        self, material_id: int
    ) -> tuple[dict[str, Any] | None, str]:
        """原件交付登记。原件没到之前，视图不会给出“可核验”。"""
        with store.edit(HANDOVER_MODULE):
            material = store.find(HANDOVER_MODULE, material_id)
            if material is None:
                return None, f"交接事项 {material_id} 不存在"
            material["原件收到日"] = today()
            report = handover.usable_report(material)
            if report is not None:
                material["原件报告编号"] = handover.report_version(report)
            if material.get("status") in ("待补材料", "已领缺口", "已收材料"):
                material["status"] = "已收材料"
                material["pending"] = True
            return material, f"{material.get('验收材料编号')} 原件已登记交付"

    def sign_handover_material(
        self, material_id: int, *, auditor: str = "审核员"
    ) -> tuple[dict[str, Any] | None, str]:
        """审核员签收交接材料；签收即原件到馆，签收的是这一份材料本身。"""
        with store.edit_many([HANDOVER_MODULE, REPORT_MODULE]):
            material = store.find(HANDOVER_MODULE, material_id)
            if material is None:
                return None, f"交接事项 {material_id} 不存在"
            if material.get("status") in ("已核验", "已关闭", "已撤回"):
                return None, (
                    f"{material.get('验收材料编号')} 当前为{material.get('status')}，不能重复签收"
                )
            material["签收人"] = auditor
            material["签收日期"] = today()
            material["原件收到日"] = material.get("原件收到日") or today()
            if material.get("status") in ("待补材料", "已领缺口"):
                material["补件报告编号"] = (
                    material.get("补件报告编号") or material.get("验收材料编号")
                )
                material["status"] = "已收材料"
            # 材料签收也把对应已签发报告记上签收人，并记下原件对应的是哪一版文件。
            for report in handover.material_reports(material):
                if report.get("status") == "已确认" and not report.get("撤回日"):
                    report["签收人"] = report.get("签收人") or auditor
                    report["签收日期"] = report.get("签收日期") or today()
            report = handover.usable_report(material)
            if report is not None:
                material["原件报告编号"] = handover.report_version(report)
            return material, f"{material.get('验收材料编号')} 已签收"

    def sign_report_for_material(
        self, material_id: int, report_id: int, *, auditor: str = "审核员"
    ) -> tuple[dict[str, Any] | None, str]:
        """单独签收替代报告（如 T3），只认这一份材料分区内的这一版文件。"""
        with store.edit_many([HANDOVER_MODULE, REPORT_MODULE]):
            material = store.find(HANDOVER_MODULE, material_id)
            if material is None:
                return None, f"交接事项 {material_id} 不存在"
            report = store.find(REPORT_MODULE, report_id)
            if report is None:
                return None, f"检测报告 {report_id} 不存在"
            if str(report.get("分区", "")) != str(material.get("分区", "")):
                return None, "报告分区与交接材料不一致，不能签收"
            if report.get("status") != "已确认" or report.get("撤回日"):
                return None, f"「{report.get('报告编号')}」未签发或已撤回，不能签收"
            if str(report.get("替代原编号", "")) != str(material.get("验收材料编号", "")):
                return None, "该报告不是这份材料的替代件，不能签收"
            report["签收人"] = auditor
            report["签收日期"] = today()
            material["签收人"] = auditor
            material["签收日期"] = today()
            material["原件收到日"] = today()
            material["原件报告编号"] = handover.report_version(report)
            material["补件报告编号"] = str(report.get("报告编号"))
            return report, f"{report.get('报告编号')} 已单独签收，原件已到馆"

    # ---------- 审核员核验 ----------

    def submit_inspection(
        self, handover_no: str, *, mode: str, auditor: str = "审核员"
    ) -> tuple[dict[str, Any] | None, str]:
        """审核员从交接看板按原单申请一次材料核验。

        没指定方式时默认分开核验：先把已签收的单项（如 T2）办完，整单送审仍等其余
        材料收齐并核验通过。等齐合办则一次性核验整单，少开一轮复核。
        同一张交接单重复提交只沿用原核验单，不重复开核验记录和复核轮次。
        """
        if not [
            row for row in store.rows(HANDOVER_MODULE)
            if str(row.get("交接单编号", "")) == handover_no
        ]:
            return None, f"交接单 {handover_no} 不存在"
        if mode not in ("single", "whole"):
            return None, "核验方式只能选「分开核验」或「等齐合办」"
        with store.edit_many([INSPECTION_MODULE, HANDOVER_MODULE, REPORT_MODULE, GAP_MODULE]):
            materials = [
                row for row in store.rows(HANDOVER_MODULE)
                if str(row.get("交接单编号", "")) == handover_no
            ]
            inspections = store.rows(INSPECTION_MODULE)
            existing = next(
                (
                    row for row in inspections
                    if str(row.get("交接单编号")) == handover_no
                    and row.get("核验状态") != "已撤回"
                ),
                None,
            )
            blocked = [row for row in materials if not material_ready(row)]
            if mode == "whole":
                if blocked:
                    return None, "等齐合办要先等" + "、".join(
                        blocker(row) for row in blocked
                    )
            waiting = [
                row.get("验收材料编号") for row in blocked
                if row.get("status") != "已核验"
            ]
            scope = [
                row for row in materials
                if row.get("status") == "已核验" or material_ready(row)
            ]
            if not scope:
                return None, "没有可核验的材料：" + "；".join(
                    blocker(row) for row in materials
                )
            inspection = existing or {
                "id": next_id(inspections),
                "status": "待复核",
                "pending": True,
                "abnormal": False,
                "交接单编号": handover_no,
                "分区": materials[0].get("分区"),
                "移交申请": materials[0].get("移交申请"),
                "核验方式": mode,
                "核验状态": "进行中",
                "申请人": auditor,
                "申请日期": today(),
                "覆盖材料": [],
                "核验记录": [],
                "采用文件": [],
            }
            if existing is None:
                inspections.append(inspection)
            inspection["核验方式"] = mode
            if mode == "whole":
                inspection["核验状态"] = "进行中"
            for row in scope:
                if row.get("status") != "已核验":
                    record = handover.verify_material(row, mode=mode, auditor=auditor)
                    if row.get("id") not in inspection["覆盖材料"]:
                        inspection["覆盖材料"].append(row.get("id"))
                        inspection["核验记录"].append(record)
            all_verified = all(row.get("status") == "已核验" for row in materials)
            inspection["核验状态"] = "已核验" if all_verified else "部分核验"
            inspection["status"] = "已确认" if all_verified else "待确认"
            inspection["pending"] = not all_verified
            inspection["采用文件"] = [
                record["报告编号"] for record in inspection["核验记录"]
            ]
            return inspection, (
                f"已按{'分开核验' if mode == 'single' else '等齐合办'}受理 {handover_no}，"
                f"本次覆盖 {len(inspection['覆盖材料'])} 项材料"
                + (f"；{'、'.join(str(no) for no in waiting)} 仍待原件，整单待收齐" if waiting else "")
            )

    def continue_inspection(
        self, inspection_id: int, *, auditor: str = "审核员"
    ) -> tuple[dict[str, Any] | None, str]:
        """T3 原件单独签收后，从原核验单续办剩余材料。"""
        with store.edit_many([INSPECTION_MODULE, HANDOVER_MODULE, REPORT_MODULE, GAP_MODULE]):
            inspection = store.find(INSPECTION_MODULE, inspection_id)
            if inspection is None:
                return None, f"核验单 {inspection_id} 不存在"
            if inspection.get("核验状态") == "已核验":
                return None, f"{inspection.get('交接单编号')} 已完成核验，无需续办"
            materials = [
                row for row in store.rows(HANDOVER_MODULE)
                if str(row.get("交接单编号")) == str(inspection.get("交接单编号"))
            ]
            pending_rows = [row for row in materials if row.get("status") != "已核验"]
            blocked = [row for row in pending_rows if not material_ready(row)]
            if blocked:
                return None, "；".join(
                    blocker(row) for row in blocked
                ) + "，不能续办核验"
            for row in pending_rows:
                record = handover.verify_material(
                    row, mode=inspection.get("核验方式") or "single", auditor=auditor
                )
                if row.get("id") not in inspection["覆盖材料"]:
                    inspection["覆盖材料"].append(row.get("id"))
                    inspection["核验记录"].append(record)
            inspection["核验状态"] = "已核验"
            inspection["status"] = "已确认"
            inspection["pending"] = False
            inspection["采用文件"] = [
                record["报告编号"] for record in inspection["核验记录"]
            ]
            return inspection, f"{inspection.get('交接单编号')} 剩余材料已续办核验"

    def inspection_receipt(self, inspection_id: int | str) -> dict[str, Any] | None:
        """按原编号打开核验回执，展示那次实际核验的版本，不跟随后来的签收。"""
        inspection = next(
            (
                row for row in store.rows(INSPECTION_MODULE)
                if str(row.get("id")) == str(inspection_id)
                or str(row.get("交接单编号")) == str(inspection_id)
            ),
            None,
        )
        if inspection is None:
            return None
        return {
            **inspection,
            "按原编号": inspection.get("交接单编号"),
            "实际核验版本": inspection.get("核验记录", []),
        }

    # ---------- 正式送审清单 ----------

    def handover_submission(self, handover_no: str) -> dict[str, Any]:
        """正式送审清单只采用审核员实际签收且核验通过的文件。

        T3 刚签发时不能顶替已经撤回的 T1；H2 未使用 T1，照常按自己的材料送审。
        """
        materials = [
            row for row in store.rows(HANDOVER_MODULE)
            if str(row.get("交接单编号", "")) == handover_no
        ]
        if not materials:
            return {"ok": False, "items": [], "message": f"交接单 {handover_no} 不存在"}
        inspection = next(
            (
                row for row in store.rows(INSPECTION_MODULE)
                if str(row.get("交接单编号")) == handover_no
                and row.get("核验状态") == "已核验"
            ),
            None,
        )
        if inspection is None:
            return {
                "ok": False, "items": [],
                "message": f"{handover_no} 尚未完成核验，暂不能送审",
            }
        verified = {
            str(record.get("验收材料编号")): record
            for record in inspection.get("核验记录", [])
        }
        items = [
            {
                "验收材料编号": row.get("验收材料编号"),
                "采用文件": verified.get(str(row.get("验收材料编号")), {}).get("报告编号"),
                "采用版本": verified.get(str(row.get("验收材料编号")), {}).get("报告版本"),
                "签收人": row.get("签收人"),
                "核验日期": row.get("核验日期"),
            }
            for row in materials
            if row.get("status") == "已核验"
            and str(row.get("验收材料编号")) in verified
        ]
        if not items:
            return {"ok": False, "items": [], "message": f"{handover_no} 没有核验通过的文件"}
        return {
            "ok": True,
            "application": inspection.get("移交申请"),
            "partition": inspection.get("分区"),
            "核验单": inspection.get("id"),
            "按原编号": handover_no,
            "items": items,
            "message": f"{handover_no} 送审清单共 {len(items)} 项",
        }

    # ---------- 看板之外的汇总 ----------

    def inspection_entries(self) -> dict[str, Any]:
        return {"items": list(store.rows(INSPECTION_MODULE))}
