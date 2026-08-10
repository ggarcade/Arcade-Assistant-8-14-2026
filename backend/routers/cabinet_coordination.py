"""Neutral API namespace for Controller Chuck and LED Blinky coordination."""

from fastapi import APIRouter

from .controller import (
    CoordinationApplyRequest,
    CoordinationPreviewRequest,
    CoordinationRevertRequest,
    cabinet_coordination_apply,
    cabinet_coordination_preview,
    cabinet_coordination_revert,
    cabinet_coordination_status,
)


router = APIRouter()
router.add_api_route(
    "/status",
    cabinet_coordination_status,
    methods=["GET"],
)
router.add_api_route(
    "/layout/preview",
    cabinet_coordination_preview,
    methods=["POST"],
    response_model=None,
)
router.add_api_route(
    "/layout/apply",
    cabinet_coordination_apply,
    methods=["POST"],
    response_model=None,
)
router.add_api_route(
    "/layout/revert",
    cabinet_coordination_revert,
    methods=["POST"],
    response_model=None,
)

# Keep request models visible in generated OpenAPI and easy to import without
# treating this neutral router as a new hardware authority.
__all__ = [
    "CoordinationApplyRequest",
    "CoordinationPreviewRequest",
    "CoordinationRevertRequest",
    "router",
]
