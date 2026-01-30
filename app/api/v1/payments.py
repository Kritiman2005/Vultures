"""
Payments API v1 - Payment tracking endpoints.
"""

import logging
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Query

from app.api.schemas import (
    PaymentCreate,
    PaymentResponse,
    PaymentStatusResponse,
    PaymentListResponse
)
from services.business.payment_tracker import (
    record_payment,
    get_payment_status,
    get_outstanding_invoices,
    payments_db
)
from services.business.invoice_handler import get_invoice

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/payments", tags=["Payments"])


@router.get("", response_model=PaymentListResponse)
async def list_payments_api(
    invoice_number: Optional[str] = Query(None, description="Filter by invoice number"),
    limit: int = Query(50, ge=1, le=200, description="Maximum results to return")
):
    """
    List all payments with optional filters.
    
    - **invoice_number**: Filter payments for a specific invoice
    - **limit**: Maximum number of payments to return (default 50, max 200)
    """
    try:
        all_payments = list(payments_db.values())
        
        # Filter by invoice if specified
        if invoice_number:
            all_payments = [p for p in all_payments if p.invoice_number == invoice_number]
        
        # Sort by created_at descending (newest first)
        all_payments.sort(key=lambda p: p.created_at, reverse=True)
        
        payments = all_payments[:limit]
        
        payment_responses = [_payment_to_response(p) for p in payments]
        
        return {
            "payments": payment_responses,
            "total": len(payment_responses)
        }
    
    except Exception as e:
        logger.error(f"Error listing payments: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to list payments")


@router.get("/invoice/{invoice_number}", response_model=PaymentStatusResponse)
async def get_payment_status_api(invoice_number: str):
    """
    Get payment status for an invoice.
    
    - **invoice_number**: The invoice number
    """
    try:
        status_result = get_payment_status(invoice_number)
        
        if status_result.get("status") == "ERROR":
            raise HTTPException(
                status_code=404,
                detail=status_result.get("error", "Invoice not found")
            )
        
        # Convert payments to response format
        payments = [
            _payment_to_response(p)
            for p in payments_db.values()
            if p.invoice_number == invoice_number
        ]
        
        return {
            "invoice_number": status_result["invoice_number"],
            "total": status_result["total"],
            "paid": status_result["paid"],
            "outstanding": status_result["outstanding"],
            "status": status_result["status"],
            "payments": payments
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting payment status for {invoice_number}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get payment status")


@router.post("", response_model=PaymentResponse, status_code=201)
async def create_payment_api(data: PaymentCreate):
    """
    Record a payment for an invoice.
    
    - **invoice_number**: The invoice number to pay
    - **amount**: Payment amount
    - **payment_method**: Payment method (UPI, Cash, Card, Bank Transfer, etc.)
    - **transaction_id**: Optional transaction reference
    - **notes**: Optional notes
    """
    try:
        # Validate invoice exists
        invoice = get_invoice(data.invoice_number)
        if not invoice:
            raise HTTPException(
                status_code=404,
                detail=f"Invoice '{data.invoice_number}' not found"
            )
        
        # Record payment using existing business logic
        result = record_payment(
            invoice_number=data.invoice_number,
            amount=data.amount,
            payment_method=data.payment_method,
            transaction_id=data.transaction_id
        )
        
        if result["status"] == "ERROR":
            raise HTTPException(
                status_code=400,
                detail=result.get("error", "Failed to record payment")
            )
        
        # Get the created payment
        payment_id = result["payment_id"]
        payment = payments_db.get(payment_id)
        
        if not payment:
            raise HTTPException(status_code=500, detail="Payment not found after creation")
        
        logger.info(f"Created payment {payment_id} for invoice {data.invoice_number} via API")
        
        return _payment_to_response(payment)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating payment: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to record payment")


@router.get("/outstanding", response_model=List[dict])
async def get_outstanding_api(
    customer_id: Optional[str] = Query(None, description="Filter by customer ID")
):
    """
    Get list of outstanding (unpaid) invoices.
    
    - **customer_id**: Optional filter by customer
    """
    try:
        outstanding = get_outstanding_invoices(customer_id)
        return outstanding
    
    except Exception as e:
        logger.error(f"Error getting outstanding invoices: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get outstanding invoices")


# ===== Helper Functions =====

def _payment_to_response(payment) -> dict:
    """Convert Payment object to response dict."""
    return {
        "payment_id": payment.payment_id,
        "invoice_number": payment.invoice_number,
        "amount": payment.amount,
        "payment_method": payment.payment_method,
        "status": payment.status.value,
        "transaction_id": payment.transaction_id,
        "created_at": payment.created_at.isoformat(),
        "notes": payment.notes
    }

