"""竣工移交路由：项目就绪检查、分区交接看板、缺口领取和核验送审。

通用资源路由继续按模块 key 分派；这里补上需要多字段查询或跨模块动作的入口，
业务判断仍然全部落在 CompletionService 里，路由只做参数绑定和错误码。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query

from app.schemas import ActionResult, EntryPayload
from app.services import service_for

router = APIRouter(prefix="/api/completion", tags=["竣工移交"])


def _service():
    service = service_for("completion")
    if service is None:  # pragma: no cover - 注册表固定包含该模块
        raise HTTPException(status_code=404, detail="竣工移交服务未注册")
    return service


@router.get("/project-summary")
def project_summary() -> dict[str, Any]:
    """项目就绪检查：全项目各模块验收汇总。"""
    return _service().project_summary()


@router.get("/handover")
def handover_board(handover_no: str = Query(min_length=1)) -> dict[str, Any]:
    """分区交接视图：按交接单编号分开展示待补和已领，并给出已收/可核验/待原件。"""
    return _service().handover_board(handover_no)


@router.get("/gaps")
def handover_gaps(handover_no: str | None = Query(default=None)) -> dict[str, Any]:
    return _service().handover_gaps(handover_no)


@router.get("/inspections")
def inspections() -> dict[str, Any]:
    return _service().inspection_entries()


@router.get("/inspections/{inspection_id}")
def inspection_receipt(inspection_id: str) -> dict[str, Any]:
    """按原编号打开核验回执，展示实际核验的版本。"""
    receipt = _service().inspection_receipt(inspection_id)
    if receipt is None:
        raise HTTPException(status_code=404, detail=f"核验单 {inspection_id} 不存在")
    return receipt


@router.post("/handover/{material_id}/claim-gap", response_model=ActionResult)
def claim_gap(material_id: int, payload: EntryPayload) -> ActionResult:
    """档案员把待补事项领成分区证据缺口处理单。"""
    entry, message = _service().claim_gap(
        material_id, handler=str(payload.values.get("领用人") or "档案员")
    )
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/gaps/{gap_id}/replacement", response_model=ActionResult)
def submit_replacement(gap_id: int, payload: EntryPayload) -> ActionResult:
    """检测报告凭缺口单提交补件，同步到交接视图。"""
    receipt, message = _service().submit_replacement(
        gap_id, payload.values,
        reporter=str(payload.values.get("补件人") or "检测员"),
    )
    return ActionResult(ok=receipt is not None, message=message, entry=receipt)


@router.post("/handover/{material_id}/deliver-original", response_model=ActionResult)
def deliver_original(material_id: int) -> ActionResult:
    entry, message = _service().deliver_original(material_id)
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/handover/{material_id}/sign", response_model=ActionResult)
def sign_handover_material(material_id: int, payload: EntryPayload) -> ActionResult:
    """审核员签收一份交接材料。"""
    entry, message = _service().sign_handover_material(
        material_id, auditor=str(payload.values.get("签收人") or "审核员")
    )
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/handover/{material_id}/sign-report/{report_id}", response_model=ActionResult)
def sign_report_for_material(material_id: int, report_id: int, payload: EntryPayload) -> ActionResult:
    """单独签收替代报告（如 T3），原件同时到馆。"""
    entry, message = _service().sign_report_for_material(
        material_id, report_id,
        auditor=str(payload.values.get("签收人") or "审核员"),
    )
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/handover/{handover_no}/inspections", response_model=ActionResult)
def submit_inspection(handover_no: str, payload: EntryPayload) -> ActionResult:
    """审核员从交接看板按原单提交材料核验；mode 取 single 或 whole。"""
    mode = str(payload.values.get("核验方式") or payload.values.get("mode") or "single")
    entry, message = _service().submit_inspection(
        handover_no, mode=mode,
        auditor=str(payload.values.get("申请人") or "审核员"),
    )
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.post("/inspections/{inspection_id}/continue", response_model=ActionResult)
def continue_inspection(inspection_id: int, payload: EntryPayload) -> ActionResult:
    """T3 原件单独签收后，从原核验单续办剩余材料。"""
    entry, message = _service().continue_inspection(
        inspection_id, auditor=str(payload.values.get("审核员") or "审核员")
    )
    return ActionResult(ok=entry is not None, message=message, entry=entry)


@router.get("/handover/{handover_no}/submission")
def handover_submission(handover_no: str) -> dict[str, Any]:
    """正式送审清单：只采用审核员实际签收且核验通过的文件。"""
    return _service().handover_submission(handover_no)
