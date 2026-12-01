"""业务路由汇总：固定路径的交接接口必须先于通用资源路由注册。

通用资源路由用 /api/{module}/{entry_id} 动态匹配，如果把交接路由排在它后面，
/api/completion/handover 会被当成 entry_id 去校验而返回 422。
"""
from __future__ import annotations

from app.routers import completion, resource

ROUTERS = [completion, resource]
