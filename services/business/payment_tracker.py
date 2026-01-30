"""
Payment tracking and management.
"""

import logging
from typing import List, Optional
from datetime import datetime
from services.business.models import Payment, PaymentStatus, InvoiceStatus
from services.business.invoice_handler import get_invoice

logger = logging.getLogger(__name__)

# In-memory storage
payments_db: dict[str, Payment] = {}

def record_payment(
    invoice_number: str,
    amount: float,
    payment_method: str,
    transaction_id: Optional[str] = None
) -> dict:
    """
    Record a payment for an invoice.
    
    Args:
        invoice_number: Invoice number
        amount: Payment amount
        payment_method: Payment method (UPI, Cash, Card, etc.)
        transaction_id: Optional transaction reference
    
    Returns:
        dict: Payment status
    """
    try:
        import uuid
        
        invoice = get_invoice(invoice_number)
        
        if not invoice:
            return {"status": "ERROR", "error": "invoice_not_found"}
        
        payment_id = f"PAY-{uuid.uuid4().hex[:8].upper()}"
        
        payment = Payment(
            payment_id=payment_id,
            invoice_number=invoice_number,
            amount=amount,
            payment_method=payment_method,
            status=PaymentStatus.PAID,
            transaction_id=transaction_id
        )
        
        payments_db[payment_id] = payment
        
        # Update invoice status
        if amount >= invoice.total:
            invoice.status = InvoiceStatus.PAID
            invoice.paid_date = datetime.now()
        
        logger.info(f"Payment {payment_id} recorded for invoice {invoice_number}")
        
        return {
            "status": "SUCCESS",
            "payment_id": payment_id,
            "amount": amount
        }
    
    except Exception as e:
        logger.error(f"Error recording payment: {e}", exc_info=True)
        return {"status": "ERROR", "error": str(e)}

def get_payment_status(invoice_number: str) -> dict:
    """Get payment status for an invoice."""
    payments = [p for p in payments_db.values() if p.invoice_number == invoice_number]
    
    total_paid = sum(p.amount for p in payments if p.status == PaymentStatus.PAID)
    
    invoice = get_invoice(invoice_number)
    
    if not invoice:
        return {"status": "ERROR", "error": "invoice_not_found"}
    
    return {
        "invoice_number": invoice_number,
        "total": invoice.total,
        "paid": total_paid,
        "outstanding": invoice.total - total_paid,
        "status": invoice.status.value,
        "payments": [p.to_dict() for p in payments]
    }

def get_outstanding_invoices(customer_id: Optional[str] = None) -> List[dict]:
    """Get list of unpaid/partially paid invoices."""
    from services.business.invoice_handler import list_invoices
    
    unpaid = list_invoices(
        customer_id=customer_id,
        status=InvoiceStatus.SENT
    )
    
    return [inv.to_dict() for inv in unpaid]