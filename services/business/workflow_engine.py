"""
Main workflow orchestration engine with agentic loop.
Routes intents to appropriate business handlers.
"""

import logging
from typing import Dict, Any
from services.agent.agent_loop import get_agent, map_intent_to_action, ConversationState
from services.business.invoice_handler import (
    handle_invoice,
    confirm_invoice,
    cancel_invoice,
    get_pending_invoice,
    get_invoice,
    get_invoice_by_customer_phone,
)
from services.business.payment_tracker import (
    record_payment,
    get_payment_status,
    get_outstanding_invoices
)
from services.business.customer_manager import get_customer_by_phone
from services.messaging.whatsapp_service import send_message

logger = logging.getLogger(__name__)

def execute_workflow(intent: str, entities: dict, conversation_id: str) -> dict:
    """
    Execute business workflow with agentic state management.
    
    Args:
        intent: Detected user intent
        entities: Extracted entities
        conversation_id: WhatsApp conversation ID
    
    Returns:
        dict: Workflow execution result
    """
    try:
        # Get agent instance
        agent = get_agent()
        
        # Map intent to action
        action = map_intent_to_action(intent)
        
        if not action:
            logger.warning(f"No action mapping for intent: {intent}")
            return _handle_unknown_intent(intent, conversation_id)
        
        # Check if action is allowed in current state
        result = agent.execute_action(conversation_id, action, intent, entities)
        
        if result["status"] == "ACTION_REJECTED":
            # Action not allowed in current state
            logger.warning(f"Action rejected: {result}")
            
            send_message(
                conversation_id,
                f"⚠️ Cannot perform this action right now.\n\n"
                f"Current status: {result['current_state']}\n"
                f"Please complete or cancel your current task first."
            )
            
            return result
        
        # Action accepted, execute the workflow
        logger.info(f"Executing workflow: {intent} (action: {action.value})")
        
        # Route to appropriate handler
        workflow_result = _route_to_handler(intent, entities, conversation_id, agent)
        
        # Update state based on result
        _update_state_from_result(workflow_result, conversation_id, agent)
        
        return workflow_result
    
    except Exception as e:
        logger.error(f"Workflow execution error: {e}", exc_info=True)
        
        # Record error in agent
        agent = get_agent()
        agent.record_error(conversation_id, str(e))
        
        send_message(
            conversation_id,
            "❌ Sorry, something went wrong. Please try again."
        )
        
        return {"status": "ERROR", "error": str(e)}

def _route_to_handler(
    intent: str,
    entities: dict,
    conversation_id: str,
    agent
) -> dict:
    """Route to the appropriate business logic handler."""
    
    if intent == "create_invoice":
        result = handle_invoice(entities, conversation_id)
        
        # Store pending invoice data in agent context
        if result.get("status") == "AWAITING_CONFIRMATION":
            agent.store_pending_data(
                conversation_id,
                "pending_invoice",
                result
            )
        
        return result
    
    elif intent in ["confirmation_yes", "confirm"]:
        result = confirm_invoice(conversation_id)
        
        # Clear pending data after confirmation
        if result.get("status") == "INVOICE_SENT":
            agent.clear_pending_data(conversation_id)
            agent.transition_to(
                conversation_id,
                ConversationState.IDLE,
                "Invoice sent successfully"
            )
        
        return result
    
    elif intent in ["confirmation_no", "cancel"]:
        result = cancel_invoice(conversation_id)
        
        # Clear pending data and reset to idle
        agent.clear_pending_data(conversation_id)
        agent.transition_to(
            conversation_id,
            ConversationState.IDLE,
            "Invoice cancelled"
        )
        
        return result
    
    elif intent == "check_payment_status":
        return _handle_check_payment_status(entities, conversation_id)
    
    elif intent == "record_payment":
        return _handle_record_payment(entities, conversation_id, agent)
    
    elif intent == "view_invoices":
        return _handle_view_invoices(conversation_id)
    
    elif intent == "get_invoice_details":
        return _handle_get_invoice_details(entities, conversation_id)
    
    elif intent == "outstanding_invoices":
        return _handle_outstanding_invoices(conversation_id)
    
    elif intent == "greeting":
        return _handle_greeting(conversation_id, agent)
    
    elif intent == "help":
        return _handle_help(conversation_id, agent)
    
    else:
        return _handle_unknown_intent(intent, conversation_id)

def _update_state_from_result(result: dict, conversation_id: str, agent):
    """Update agent state based on workflow result."""
    
    status = result.get("status")
    
    if status == "ERROR":
        agent.record_error(conversation_id, result.get("error", "Unknown error"))
    
    elif status == "INVOICE_SENT":
        agent.transition_to(conversation_id, ConversationState.IDLE, "Invoice completed")
    
    elif status == "PAYMENT_RECORDED":
        agent.transition_to(conversation_id, ConversationState.IDLE, "Payment completed")

# ===== HANDLER FUNCTIONS =====

def _handle_check_payment_status(entities: dict, conversation_id: str) -> dict:
    """Handle payment status check."""
    invoice_number = entities.get("invoice_number")
    
    if not invoice_number:
        send_message(
            conversation_id,
            "❌ Please provide an invoice number.\n\n"
            "Example: 'Check payment for INV-20260130-1234'"
        )
        return {"status": "ERROR", "error": "missing_invoice_number"}
    
    try:
        status = get_payment_status(invoice_number)
        
        if status.get("status") == "ERROR":
            send_message(conversation_id, f"❌ Invoice #{invoice_number} not found.")
            return status
        
        msg = (
            f"💳 *Payment Status*\n\n"
            f"Invoice: #{status['invoice_number']}\n"
            f"Total: ₹{status['total']:,.2f}\n"
            f"Paid: ₹{status['paid']:,.2f}\n"
            f"Outstanding: ₹{status['outstanding']:,.2f}\n"
            f"Status: {status['status'].upper()}"
        )
        
        send_message(conversation_id, msg)
        return status
    
    except Exception as e:
        logger.error(f"Error checking payment status: {e}", exc_info=True)
        send_message(conversation_id, "❌ Error checking payment status.")
        return {"status": "ERROR", "error": str(e)}

def _handle_record_payment(entities: dict, conversation_id: str, agent) -> dict:
    """Handle payment recording."""
    invoice_number = entities.get("invoice_number")
    amount = entities.get("amount")
    
    if not invoice_number or not amount:
        # Ask for missing info
        agent.transition_to(
            conversation_id,
            ConversationState.AWAITING_INFO,
            "Missing payment information"
        )
        
        send_message(
            conversation_id,
            "❌ Please provide invoice number and amount.\n\n"
            "Example: 'Payment of 5000 for INV-20260130-1234'"
        )
        return {"status": "ERROR", "error": "missing_invoice_or_amount"}
    
    try:
        if isinstance(amount, str):
            amount = float(amount.replace(",", "").replace("₹", "").strip())
        
        payment_method = entities.get("payment_method", "Not specified")
        transaction_id = entities.get("transaction_id")
        
        result = record_payment(
            invoice_number=invoice_number,
            amount=amount,
            payment_method=payment_method,
            transaction_id=transaction_id
        )
        
        if result["status"] == "SUCCESS":
            send_message(
                conversation_id,
                f"✅ Payment recorded successfully!\n\n"
                f"Amount: ₹{amount:,.2f}\n"
                f"Invoice: #{invoice_number}\n"
                f"Payment ID: {result['payment_id']}"
            )
            
            agent.transition_to(
                conversation_id,
                ConversationState.IDLE,
                "Payment recorded"
            )
        else:
            send_message(
                conversation_id,
                f"❌ Failed to record payment: {result.get('error', 'Unknown error')}"
            )
        
        return result
    
    except Exception as e:
        logger.error(f"Error recording payment: {e}", exc_info=True)
        send_message(conversation_id, "❌ Error recording payment.")
        return {"status": "ERROR", "error": str(e)}

def _handle_view_invoices(conversation_id: str) -> dict:
    """Handle view invoices request."""
    try:
        invoices = get_invoice_by_customer_phone(conversation_id)
        
        if not invoices:
            send_message(
                conversation_id,
                "📄 You don't have any invoices yet.\n\n"
                "Create one by saying: 'Create invoice for 5000'"
            )
            return {"status": "NO_INVOICES"}
        
        msg = f"📄 *Your Recent Invoices*\n\n"
        
        for invoice in invoices[:5]:
            status_emoji = "✅" if invoice.status.value == "paid" else "⏳"
            msg += (
                f"{status_emoji} #{invoice.invoice_number}\n"
                f"   Amount: ₹{invoice.total:,.2f}\n"
                f"   Date: {invoice.created_at.strftime('%d %b %Y')}\n"
                f"   Status: {invoice.status.value.upper()}\n\n"
            )
        
        if len(invoices) > 5:
            msg += f"_...and {len(invoices) - 5} more_"
        
        send_message(conversation_id, msg)
        
        return {"status": "INVOICES_SENT", "invoice_count": len(invoices)}
    
    except Exception as e:
        logger.error(f"Error viewing invoices: {e}", exc_info=True)
        send_message(conversation_id, "❌ Error retrieving invoices.")
        return {"status": "ERROR", "error": str(e)}

def _handle_get_invoice_details(entities: dict, conversation_id: str) -> dict:
    """Handle invoice details request - simplified without GST."""
    invoice_number = entities.get("invoice_number")
    
    if not invoice_number:
        send_message(
            conversation_id,
            "❌ Please provide an invoice number.\n\n"
            "Example: 'Details for INV-20260130-1234'"
        )
        return {"status": "ERROR", "error": "missing_invoice_number"}
    
    try:
        invoice = get_invoice(invoice_number)
        
        if not invoice:
            send_message(conversation_id, f"❌ Invoice #{invoice_number} not found.")
            return {"status": "ERROR", "error": "invoice_not_found"}
        
        msg = (
            f"📄 *Invoice Details*\n\n"
            f"Invoice #: {invoice.invoice_number}\n"
            f"Customer: {invoice.customer_name}\n"
            f"Date: {invoice.created_at.strftime('%d %b %Y')}\n"
            f"Due Date: {invoice.due_date.strftime('%d %b %Y') if invoice.due_date else 'N/A'}\n\n"
            f"*Items:*\n"
        )
        
        for item in invoice.items:
            msg += f"• {item.description} (x{item.quantity}): ₹{item.unit_price:,.2f}\n"
        
        msg += (
            f"\n{'─' * 25}\n"
            f"*Total: ₹{invoice.total:,.2f}*\n\n"
            f"Status: {invoice.status.value.upper()}"
        )
        
        if invoice.pdf_url:
            msg += f"\n\n📎 PDF: {invoice.pdf_url}"
        
        send_message(conversation_id, msg)
        
        return {"status": "DETAILS_SENT", "invoice_number": invoice_number}
    
    except Exception as e:
        logger.error(f"Error getting invoice details: {e}", exc_info=True)
        send_message(conversation_id, "❌ Error retrieving invoice details.")
        return {"status": "ERROR", "error": str(e)}

def _handle_outstanding_invoices(conversation_id: str) -> dict:
    """Handle outstanding invoices request."""
    try:
        phone = conversation_id.replace("whatsapp:", "")
        customer = get_customer_by_phone(phone)
        
        if not customer:
            send_message(conversation_id, "📄 No customer record found.")
            return {"status": "NO_CUSTOMER"}
        
        outstanding = get_outstanding_invoices(customer.customer_id)
        
        if not outstanding:
            send_message(
                conversation_id,
                "✅ Great! You have no outstanding invoices.\n\n"
                "All payments are up to date."
            )
            return {"status": "NO_OUTSTANDING"}
        
        msg = f"⏳ *Outstanding Invoices*\n\n"
        total_outstanding = 0
        
        for inv_dict in outstanding:
            invoice = get_invoice(inv_dict['invoice_number'])
            if invoice:
                total_outstanding += invoice.total
                msg += (
                    f"#{invoice.invoice_number}\n"
                    f"   Amount: ₹{invoice.total:,.2f}\n"
                    f"   Due: {invoice.due_date.strftime('%d %b %Y') if invoice.due_date else 'N/A'}\n\n"
                )
        
        msg += f"{'─' * 25}\n*Total Outstanding: ₹{total_outstanding:,.2f}*"
        
        send_message(conversation_id, msg)
        
        return {
            "status": "OUTSTANDING_SENT",
            "count": len(outstanding),
            "total": total_outstanding
        }
    
    except Exception as e:
        logger.error(f"Error getting outstanding invoices: {e}", exc_info=True)
        send_message(conversation_id, "❌ Error retrieving outstanding invoices.")
        return {"status": "ERROR", "error": str(e)}

def _handle_greeting(conversation_id: str, agent) -> dict:
    """Handle greeting."""
    # Get current state for personalized greeting
    state = agent.get_current_state(conversation_id)
    
    if state != ConversationState.IDLE:
        summary = agent.get_conversation_summary(conversation_id)
        send_message(
            conversation_id,
            f"👋 Hello! I see you have an ongoing task.\n\n"
            f"Current status: {summary['current_state']}\n\n"
            f"Would you like to continue or start something new?"
        )
    else:
        send_message(
            conversation_id,
            "👋 Hello! Welcome to our invoice system.\n\n"
            "I can help you with:\n"
            "• 📄 Creating invoices\n"
            "• 💳 Checking payment status\n"
            "• 💰 Recording payments\n"
            "• 📊 Viewing your invoices\n\n"
            "What would you like to do today?"
        )
    
    return {"status": "GREETING_SENT"}

def _handle_help(conversation_id: str, agent) -> dict:
    """Handle help request."""
    # Provide context-aware help based on current state
    summary = agent.get_conversation_summary(conversation_id)
    
    base_help = (
        "ℹ️ *How to Use*\n\n"
        "*Create Invoice:*\n"
        "• 'Create invoice for 5000'\n\n"
        "*Check Status:*\n"
        "• 'Check payment for INV-001'\n\n"
        "*Record Payment:*\n"
        "• 'Payment of 5000 for INV-001'\n\n"
        "*View Invoices:*\n"
        "• 'Show my invoices'\n\n"
    )
    
    # Add state-specific help
    if summary['current_state'] == 'invoice_creating':
        base_help += "\n*Current:* You're creating an invoice. Reply YES to confirm or NO to cancel."
    
    send_message(conversation_id, base_help)
    
    return {"status": "HELP_SENT"}

def _handle_unknown_intent(intent: str, conversation_id: str) -> dict:
    """Handle unknown intent."""
    send_message(
        conversation_id,
        "🤔 I didn't quite understand that.\n\n"
        "Try:\n"
        "• 'Create invoice for 5000'\n"
        "• 'Check payment for INV-001'\n"
        "• 'Show my invoices'\n"
        "• 'Help'"
    )
    
    return {"status": "UNKNOWN_INTENT", "intent": intent}

