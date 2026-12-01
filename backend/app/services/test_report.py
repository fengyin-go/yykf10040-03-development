"""检测报告领域服务：签发、撤回和签收，分区归属决定它能挂在哪个交接材料上。

A区 T1 撤回后，B区同名的 T1 草稿不能拿来顶替；新签发的 T3 要带“替代原编号=T1”，
且原件交付、审核员签收以后才算这份材料可用的文件。
"""
from __future__ import annotations

from typing import Any

from app.services import handover
from app.services.base import BaseModuleService
from app.store import store


class TestReportService(BaseModuleService):
    MODULE = "test_report"
    ENTITY = "检测报告"
    OPERATION_TERM = "提交报告"
    ACTION_HOLD = None
    LIST_FIELDS = ["报告编号", "检测项目", "检测结果", "检测日期", "登记编号", "负责人", "附注"]
    REQUIRED_FIELDS = ["报告编号", "检测项目", "检测结果"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交报告": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _create_entry(
        self, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, list[str]]:
        """登记报告时保留分区和替代关系；B区同名草稿能存在，但不等于 A区的材料。"""
        entry, missing = super()._create_entry(values)
        if entry is None:
            return entry, missing
        entry["分区"] = values.get("分区")
        if values.get("替代原编号"):
            entry["替代原编号"] = values.get("替代原编号")
        return entry, missing

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        if action == "提交报告":
            if not str(entry.get("分区") or "").strip():
                return None, "缺少分区，报告不能签发"
            if not str(entry.get("检测结果") or "").strip():
                return None, "缺少检测结果，报告不能签发"
            entry["版本"] = (
                f"{entry.get('分区')}-{entry.get('报告编号')}-"
                f"{entry.get('登记编号') or entry.get('id')}"
            )
        if action == "撤回记录":
            entry["撤回日"] = handover.today()
            entry["签收人"] = ""
            entry["签收日期"] = ""
        return super()._run_action(entry_id, action)

    def sign(
        self, report_id: int, *, auditor: str = "审核员"
    ) -> tuple[dict[str, Any] | None, str]:
        """审核员签收一份检测报告；未签发或已撤回的文件不能签收。"""
        with store.edit(self.MODULE):
            report = store.find(self.MODULE, report_id)
            if report is None:
                return None, f"检测报告 {report_id} 不存在"
            if report.get("status") != "已确认" or report.get("撤回日"):
                return None, f"「{report.get('报告编号')}」未签发或已撤回，不能签收"
            report["签收人"] = auditor
            report["签收日期"] = handover.today()
            return report, f"{report.get('报告编号')} 已签收"
