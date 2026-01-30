import os 
import logging 
from typing import Optional 
from enum import Enum
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException

logger = logging.getLogger(__name__)

class MessageStatus(Enum):
    SENT = "sent"
    FAILED = "failed"
    QUEUED = "queued"

def get_twilio_client():
    """Get Twilio client with credentials."""
    account_sid = os.getenv("TWILIO_ACCOUNT_SID")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN")
    
    if not all([account_sid, auth_token]):
        raise ValueError("Missing Twilio credentials in environment variables")
    
    return Client(account_sid, auth_token)

def send_message(
    conversation_id: str,
    text: str,
    media_url: Optional[str] = None
) -> dict:
    """
    Send WhatsApp message via Twilio.
    
    Args:
        conversation_id: WhatsApp number (e.g., "whatsapp:+919876543210")
        text: Message text
        media_url: Optional URL for PDF/image attachment
    
    Returns:
        dict: {"status": "sent|failed", "message_id": "MSG123"}
    """
    try:
        # Validate inputs
        if not conversation_id or not text:
            logger.error("Missing conversation_id or text")
            return {
                "status": MessageStatus.FAILED.value,
                "error": "Missing required parameters"
            }
        
        # Get Twilio config
        from_number = os.getenv("TWILIO_WHATSAPP_NUMBER")
        if not from_number:
            logger.error("Missing TWILIO_WHATSAPP_NUMBER")
            return {
                "status": MessageStatus.FAILED.value,
                "error": "Missing Twilio phone number"
            }
        
        # Get client
        client = get_twilio_client()
        
        # Prepare message
        message_params = {
            "from_": from_number,
            "to": conversation_id,
            "body": text
        }
        
        if media_url:
            message_params["media_url"] = [media_url]
        
        # Send via Twilio
        message = client.messages.create(**message_params)
        
        logger.info(f"Message sent: {message.sid} to {conversation_id}")
        
        return {
            "status": MessageStatus.SENT.value,
            "message_id": message.sid
        }
    
    except TwilioRestException as e:
        logger.error(f"Twilio error: {e.msg} (Code: {e.code})")
        return {
            "status": MessageStatus.FAILED.value,
            "error": f"Twilio error: {e.msg}",
            "error_code": e.code
        }
    
    except Exception as e:
        logger.error(f"Error sending message: {e}", exc_info=True)
        return {
            "status": MessageStatus.FAILED.value,
            "error": str(e)
        }

def send_invoice_document(
    conversation_id: str,
    pdf_url: str,
    invoice_number: str,
    amount: float,
    caption: Optional[str] = None
) -> dict:
    """
    Send invoice PDF via WhatsApp.
    
    Args:
        conversation_id: WhatsApp number
        pdf_url: Public S3 URL of PDF
        invoice_number: Invoice number
        amount: Total amount
        caption: Optional custom caption
    
    Returns:
        dict: {"status": "sent|failed", "message_id": "..."}
    """
    if not caption:
        caption = (
            f"📄 *Invoice #{invoice_number}*\n\n"
            f"Total Amount: ₹{amount:,.2f}\n\n"
            f"Thank you for your business!\n"
            f"Payment is due within 30 days."
        )
    
    return send_message(
        conversation_id=conversation_id,
        text=caption,
        media_url=pdf_url
    )

def send_template_message(
    conversation_id: str,
    template_sid: str,
    variables: List[str]
) -> dict:
    """
    Send pre-approved WhatsApp template message via Twilio.
    
    Required for initiating conversations outside 24-hour window.
    
    Args:
        conversation_id: WhatsApp number
        template_sid: Twilio Content Template SID (e.g., "HXb5b62575e8e444e1d698e4c7c8e9f0b2a")
        variables: List of variable values for template placeholders
    
    Returns:
        dict: {"status": "sent|failed", "message_id": "..."}
    
    Example:
        send_template_message(
            "whatsapp:+919876543210",
            "HXb5b62575e8e444e1d698e4c7c8e9f0b2a",
            ["John Doe", "INV-001", "5900"]
        )
    """
    try:
        from_number = os.getenv("TWILIO_WHATSAPP_NUMBER")
        client = _get_twilio_client()
        
        # Build content variables
        # Twilio expects: {"1": "value1", "2": "value2"}
        content_variables = {str(i+1): var for i, var in enumerate(variables)}
        
        message = client.messages.create(
            from_=from_number,
            to=conversation_id,
            content_sid=template_sid,
            content_variables=str(content_variables)
        )
        
        logger.info(f"Template message sent: {message.sid}")
        
        return {
            "status": MessageStatus.SENT.value,
            "message_id": message.sid
        }
    
    except Exception as e:
        logger.error(f"Template message error: {e}", exc_info=True)
        return {
            "status": MessageStatus.FAILED.value,
            "error": str(e)
        }