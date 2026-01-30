"""
API v1 Router - Combines all v1 endpoint routers.
"""

from fastapi import APIRouter
from app.api.v1.invoices import router as invoices_router
from app.api.v1.customers import router as customers_router
from app.api.v1.payments import router as payments_router
from app.api.v1.conversations import router as conversations_router

router = APIRouter(prefix="/api/v1", tags=["API v1"])

# Include all routers
router.include_router(invoices_router)
router.include_router(customers_router)
router.include_router(payments_router)
router.include_router(conversations_router)

