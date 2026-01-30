"""
Invoices API v1 - CRUD operations for invoices.
"""

import logging
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Query
from datetime import datetime

from app.api.schemas import (
    InvoiceCreate,
    InvoiceResponse,
    InvoiceListResponse,
    ErrorResponse
)
from services.business.models import Invoice, InvoiceItem, InvoiceStatus
from services.business.invoice_handler import (
    get_invoice,
    get_invoice_by_customer_phone,
    list_invoices,
    invoices_db
)
from services.business.customer_manager import get_or_create_customer

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/invoices", tags=["Invoices"])


@router.get("", response_model=InvoiceListResponse)
async def list_invoices_api(
    customer_id: Optional[str] = Query(None, description="Filter by customer ID"),
    status: Optional[str] = Query(None, description="Filter by status (draft, pending, sent, paid, overdue, cancelled)"),
    limit: int = Query(10, ge=1, le=100, description="Maximum results to return")
):
    """
    List all invoices with optional filters.
    
    - **customer_id**: Filter invoices for a specific customer
    - **status**: Filter by invoice status
    - **limit**: Maximum number of invoices to return (default 10, max 100)
    """
    try:
        # Convert status string to enum
        invoice_status = None
        if status:
            try:
                invoice_status = InvoiceStatus(status)
            except ValueError:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid status '{status}'. Valid values: draft, pending, sent, paid, overdue, cancelled"
                )
        
        # Call existing business logic
        invoices = list_invoices(
            customer_id=customer_id,
            status=invoice_status,
            limit=limit
        )
        
        # Convert to response format
        invoice_responses = []
        for inv in invoices:
            invoice_responses.append(_invoice_to_response(inv))
        
        return {
            "invoices": invoice_responses,
            "total": len(invoice_responses),
            "limit": limit
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error listing invoices: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to list invoices")


@router.get("/{invoice_id}", response_model=InvoiceResponse)
async def get_invoice_api(invoice_id: str):
    """
    Get invoice details by invoice number.
    
    - **invoice_id**: The invoice number (e.g., INV-20260130-1234)
    """
    try:
        invoice = get_invoice(invoice_id)
        
        if not invoice:
            raise HTTPException(
                status_code=404,
                detail=f"Invoice '{invoice_id}' not found"
            )
        
        return _invoice_to_response(invoice)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting invoice {invoice_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get invoice")


@router.post("", response_model=InvoiceResponse, status_code=201)
async def create_invoice_api(data: InvoiceCreate):
    """
    Create a new invoice manually via API.
    
    - **customer_name**: Name of the customer
    - **customer_phone**: Customer's phone number
    - **customer_email**: Optional email address
    - **customer_address**: Optional address
    - **amount**: Total invoice amount
    - **items**: Optional list of line items
    - **due_date**: Optional due date
    - **notes**: Optional notes
    """
    try:
        # Get or create customer
        customer = get_or_create_customer(
            phone=data.customer_phone,
            name=data.customer_name
        )
        
        # Build items
        if data.items:
            invoice_items = [
                InvoiceItem(
                    description=item.description,
                    quantity=item.quantity,
                    unit_price=item.unit_price
                )
                for item in data.items
            ]
            # Calculate total from items
            total = sum(item.total for item in invoice_items)
        else:
            # Single item with amount
            invoice_items = [
                InvoiceItem(
                    description="Invoice",
                    quantity=1,
                    unit_price=data.amount
                )
            ]
            total = data.amount
        
        # Create invoice object
        invoice = Invoice(
            invoice_number=_generate_invoice_number(),
            customer_id=customer.customer_id,
            customer_name=customer.name,
            customer_phone=customer.phone,
            items=invoice_items,
            total=total,
            status=InvoiceStatus.DRAFT,
            due_date=data.due_date,
            notes=data.notes
        )
        
        # Save to database
        invoices_db[invoice.invoice_number] = invoice
        
        logger.info(f"Created invoice {invoice.invoice_number} via API")
        
        return _invoice_to_response(invoice)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating invoice: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create invoice")


@router.get("/customer/{phone}", response_model=List[InvoiceResponse])
async def get_invoices_by_customer_api(phone: str):
    """
    Get all invoices for a customer by phone number.
    
    - **phone**: Customer's phone number
    """
    try:
        invoices = get_invoice_by_customer_phone(phone)
        
        if not invoices:
            return []
        
        return [_invoice_to_response(inv) for inv in invoices]
    
    except Exception as e:
        logger.error(f"Error getting invoices for customer {phone}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get customer invoices")


# ===== Helper Functions =====

def _invoice_to_response(invoice: Invoice) -> dict:
    """Convert Invoice object to response dict."""
    return {
        "invoice_number": invoice.invoice_number,
        "customer_id": invoice.customer_id,
        "customer_name": invoice.customer_name,
        "customer_phone": invoice.customer_phone,
        "items": [
            {
                "description": item.description,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "total": item.total
            }
            for item in invoice.items
        ],
        "total": invoice.total,
        "status": invoice.status.value,
        "created_at": invoice.created_at.isoformat(),
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "paid_date": invoice.paid_date.isoformat() if invoice.paid_date else None,
        "pdf_url": invoice.pdf_url,
        "notes": invoice.notes
    }


def _generate_invoice_number() -> str:
    """Generate unique invoice number."""
    import random
    date_part = datetime.now().strftime("%Y%m%d")
    random_part = random.randint(1000, 9999)
    return f"INV-{date_part}-{random_part}"

