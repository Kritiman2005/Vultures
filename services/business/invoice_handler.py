import logging
import random
from typing import Dict, Optional, List
from datetime import datetime, timedelta
from services.business.models import Invoice, InvoiceItem, InvoiceStatus
from services.business.invoice_generator import generate_invoice_pdf
from services.messaging.whatsapp_service import send_message, send_invoice_document
from services.business.customer_manager import get_or_create_customer

logger = logging.getLogger(__name__)

pending_invoices: Dict[str, dict] = {}
invoices_db: Dict[str, Invoice] = {}

def handle_invoice(entities:dict, conversation_id: str) -> dict:
    """
    Handle invoice creation request from chat.
    
    Args:
        entities: {
            "amount": float,
            "customer_name": str (optional),
            "items": list (optional),
        }
        conversation_id: WhatsApp conversation ID (e.g., "whatsapp:+919876543210")
    
    Returns:
        dict: {
            "status": "AWAITING_CONFIRMATION" | "ERROR",
            "invoice_number": "INV-20260130-1234",
            "total": 5900.00
        }
    """

    try:
        # Validate amount
        if "amount" not in entities:
            send_message(conversation_id, "❌ Please specify the invoice amount.")
            return {"status": "ERROR", "error": "missing_amount"}
        
        amount = parse_amount(entities["amount"])
        if amount is None or amount <= 0:
            send_message(
                conversation_id,
                "❌ Invalid amount. Please provide a valid number.\n\n"
                "Example: 'Create invoice for 5000'"
            )
            return {"status": "ERROR", "error": "invalid_amount"}

        customer_name = entities.get("customer_name","Customer")
        items = entities.get("items", [])
        
        invoice_number = generate_invoice_number()
        
        confirmation_msg = create_confirmation_message(
            invoice_number=invoice_number,
            customer_name=customer_name,
            amount=amount,
            items=items
        )

        result = send_message(conversation_id, confirmation_msg)

        if result.get("status") != "sent":
            logger.error(f"Failed to send confirmation: {result}")
            return {"status": "ERROR", "error": "message_send_failed"}
        
        # Store pending invoice
        pending_invoices[conversation_id] = {
            "invoice_number": invoice_number,
            "customer_name": customer_name,
            "customer_phone": conversation_id.replace("whatsapp:", ""),
            "items": items if items else [{"description": "Service", "quantity": 1, "unit_price": amount}],
            "total": amount,
            "created_at": datetime.now(),
            "expires_at": datetime.now() + timedelta(minutes=5)
        }
        
        logger.info(f"Invoice {invoice_number} pending confirmation for {conversation_id}")
        
        return {
            "status": "AWAITING_CONFIRMATION",
            "invoice_number": invoice_number,
            "total": amount,
            "expires_in_seconds": 300
        }

    except Exception as e:
        logger.error(f"Error handling invoice: {e}", exc_info=True)
        send_message(
            conversation_id,
            "❌ Error processing your request. Please try again."
        )
        return {"status": "ERROR", "error": str(e)}   

def confirm_invoice(conversation_id: str) -> dict:
    """
    Confirm and generate invoice when user replies YES.
    
    Args:
        conversation_id: WhatsApp conversation ID
    
    Returns:
        dict: {
            "status": "INVOICE_SENT" | "ERROR",
            "invoice_number": "INV-20260130-1234",
            "pdf_url": "https://...",
            "message_id": "SM123..."
        }
    """
    try:
        if conversation_id not in pending_invoices:
            send_message(conversation_id, "❌ No pending invoice found.")
            return {"status": "ERROR", "error": "no_pending_invoice"}
        
        invoice_data = pending_invoices[conversation_id]
        
        # Check expiration
        if datetime.now() > invoice_data["expires_at"]:
            del pending_invoices[conversation_id]
            send_message(conversation_id, "⏱️ Invoice expired. Please create a new one.")
            return {"status": "ERROR", "error": "expired"}
        
        # Send "Generating..." message
        send_message(conversation_id, "⏳ Generating your invoice PDF...")
        
        # Create invoice object
        invoice_items = [
            InvoiceItem(
                description=item.get("description", "Item"),
                quantity=item.get("quantity", 1),
                unit_price=item.get("unit_price", 0)
            )
            for item in invoice_data["items"]
        ]
        
        # Get or create customer
        customer = get_or_create_customer(
            phone=invoice_data["customer_phone"],
            name=invoice_data["customer_name"]
        )
        
        invoice = Invoice(
            invoice_number=invoice_data["invoice_number"],
            customer_id=customer.customer_id,
            customer_name=customer.name,
            customer_phone=customer.phone,
            items=invoice_items,
            total=invoice_data["total"],
            status=InvoiceStatus.SENT,
            due_date=datetime.now() + timedelta(days=30)
        )
        
        # Generate PDF
        pdf_url = generate_invoice_pdf(invoice)
        
        if not pdf_url:
            send_message(conversation_id, "❌ Failed to generate invoice PDF.")
            return {"status": "ERROR", "error": "pdf_generation_failed"}
        
        invoice.pdf_url = pdf_url
        
        # Save invoice to database
        invoices_db[invoice.invoice_number] = invoice
        
        # Update customer statistics
        customer.total_invoices += 1
        customer.total_revenue += invoice.total
        
        # Send invoice document
        result = send_invoice_document(
            conversation_id=conversation_id,
            pdf_url=pdf_url,
            invoice_number=invoice.invoice_number,
            amount=invoice.total
        )
        
        if result.get("status") == "sent":
            # Clean up pending invoice
            del pending_invoices[conversation_id]
            
            logger.info(f"Invoice {invoice.invoice_number} sent successfully to {conversation_id}")
            
            return {
                "status": "INVOICE_SENT",
                "invoice_number": invoice.invoice_number,
                "pdf_url": pdf_url,
                "message_id": result.get("message_id"),
                "customer_id": customer.customer_id
            }
        else:
            send_message(conversation_id, "❌ Failed to send invoice. Please try again.")
            return {"status": "ERROR", "error": "send_failed", "details": result}
    
    except Exception as e:
        logger.error(f"Error confirming invoice: {e}", exc_info=True)
        send_message(conversation_id, "❌ Error generating invoice. Please contact support.")
        return {"status": "ERROR", "error": str(e)}

def cancel_invoice(conversation_id: str) -> dict:
    """
    Cancel pending invoice when user replies NO.
    
    Args:
        conversation_id: WhatsApp conversation ID
    
    Returns:
        dict: {"status": "CANCELLED" | "ERROR", "invoice_number": "..."}
    """
    try:
        if conversation_id in pending_invoices:
            invoice_number = pending_invoices[conversation_id]["invoice_number"]
            del pending_invoices[conversation_id]
            
            send_message(
                conversation_id,
                f"✅ Invoice #{invoice_number} cancelled.\n\n"
                "You can create a new invoice anytime."
            )
            
            logger.info(f"Invoice {invoice_number} cancelled by {conversation_id}")
            
            return {"status": "CANCELLED", "invoice_number": invoice_number}
        else:
            send_message(conversation_id, "❌ No pending invoice to cancel.")
            return {"status": "ERROR", "error": "no_pending_invoice"}
    
    except Exception as e:
        logger.error(f"Error cancelling invoice: {e}", exc_info=True)
        return {"status": "ERROR", "error": str(e)}

def get_pending_invoice(conversation_id: str) -> Optional[dict]:
    """
    Get pending invoice data for a conversation.
    
    Args:
        conversation_id: WhatsApp conversation ID
    
    Returns:
        dict or None: Pending invoice data if exists
    """
    return pending_invoices.get(conversation_id)

def get_invoice(invoice_number: str) -> Optional[Invoice]:
    """
    Get invoice by invoice number.
    
    Args:
        invoice_number: Invoice number (e.g., "INV-20260130-1234")
    
    Returns:
        Invoice or None: Invoice object if found
    """
    return invoices_db.get(invoice_number)

def get_invoice_by_customer_phone(phone: str) -> List[Invoice]:
    """
    Get all invoices for a customer by phone number.
    
    Args:
        phone: Customer phone number
    
    Returns:
        list: List of Invoice objects
    """
    normalized_phone = phone.replace("whatsapp:", "").replace("+", "").strip()
    
    invoices = []
    for invoice in invoices_db.values():
        invoice_phone = invoice.customer_phone.replace("+", "").strip()
        if invoice_phone == normalized_phone:
            invoices.append(invoice)
    
    # Sort by created_at descending (newest first)
    invoices.sort(key=lambda x: x.created_at, reverse=True)
    
    return invoices

def list_invoices(
    customer_id: Optional[str] = None,
    status: Optional[InvoiceStatus] = None,
    limit: int = 10
) -> List[Invoice]:
    """
    List invoices with optional filters.
    
    Args:
        customer_id: Filter by customer ID
        status: Filter by invoice status
        limit: Maximum number of invoices to return
    
    Returns:
        list: List of Invoice objects
    """
    invoices = list(invoices_db.values())
    
    if customer_id:
        invoices = [inv for inv in invoices if inv.customer_id == customer_id]
    
    if status:
        invoices = [inv for inv in invoices if inv.status == status]
    
    # Sort by created_at descending (newest first)
    invoices.sort(key=lambda x: x.created_at, reverse=True)
    
    return invoices[:limit]

def cleanup_expired_invoices() -> int:
    """
    Remove expired pending invoices.
    Should be called periodically (e.g., every 5 minutes via scheduler).
    
    Returns:
        int: Number of expired invoices cleaned up
    """
    now = datetime.now()
    expired = [
        conv_id for conv_id, data in pending_invoices.items()
        if now > data["expires_at"]
    ]
    
    for conv_id in expired:
        invoice_number = pending_invoices[conv_id]["invoice_number"]
        logger.info(f"Cleaning up expired invoice {invoice_number} for {conv_id}")
        del pending_invoices[conv_id]
    
    if expired:
        logger.info(f"Cleaned up {len(expired)} expired pending invoices")
    
    return len(expired)

def parse_amount(amount) -> Optional[float]:
    """
    Parse amount from various formats.
    
    Handles:
    - Numbers: 5000, 5000.50
    - Strings: "5000", "5,000", "₹5000"
    
    Args:
        amount: Amount in various formats
    
    Returns:
        float or None: Parsed amount or None if invalid
    """
    try:
        if isinstance(amount, (int, float)):
            return float(amount)
        
        # Remove currency symbols and commas
        amount_str = str(amount).replace(",", "").replace("₹", "").strip()
        return float(amount_str)
    
    except (ValueError, TypeError):
        logger.warning(f"Could not parse amount: {amount}")
        return None

def generate_invoice_number() -> str:
    """
    Generate unique invoice number.
    
    Format: INV-YYYYMMDD-XXXX
    Example: INV-20260130-4523
    
    Returns:
        str: Generated invoice number
    """
    date_part = datetime.now().strftime("%Y%m%d")
    random_part = random.randint(1000, 9999)
    return f"INV-{date_part}-{random_part}"

def create_confirmation_message(invoice_number: str, customer_name: str, amount: float, items: list) -> str:
    """
    Create invoice confirmation message for WhatsApp - simplified without GST.
    
    Args:
        invoice_number: Generated invoice number
        customer_name: Customer name
        amount: Total amount (no GST)
        items: List of invoice items
    
    Returns:
        str: Formatted WhatsApp message
    """
    msg = (
        f"📄 *Invoice Summary*\n\n"
        f"Invoice #: {invoice_number}\n"
        f"Customer: {customer_name}\n\n"
    )
    
    # Add items if present
    if items:
        msg += "*Items:*\n"
        for item in items:
            qty = item.get('quantity', 1)
            price = item.get('unit_price', 0)
            desc = item.get('description', 'Item')
            msg += f"• {desc} (x{qty}): ₹{price:,.2f}\n"
        msg += "\n"
    
    msg += (
        f"{'─' * 25}\n"
        f"*Total: ₹{amount:,.2f}*\n\n"
        f"Reply *YES* to confirm and generate invoice.\n"
        f"Reply *NO* to cancel.\n\n"
        f"⏱️ This request expires in 5 minutes."
    )
    
    return msg

