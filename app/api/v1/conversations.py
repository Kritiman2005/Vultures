"""
Conversations API v1 - Read-only conversation state access.
"""

import logging
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Query

from app.api.schemas import (
    ConversationResponse,
    ConversationListResponse
)
from services.agent.agent_loop import get_agent

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/conversations", tags=["Conversations"])


@router.get("", response_model=ConversationListResponse)
async def list_conversations_api(
    state: Optional[str] = Query(None, description="Filter by conversation state"),
    limit: int = Query(50, ge=1, le=200, description="Maximum results to return")
):
    """
    List all active conversations.
    
    - **state**: Filter by conversation state (idle, invoice_creating, payment_recording, etc.)
    - **limit**: Maximum number of conversations to return (default 50, max 200)
    """
    try:
        agent = get_agent()
        all_contexts = list(agent.contexts.values())
        
        # Filter by state if specified
        if state:
            all_contexts = [c for c in all_contexts if c.state.value == state]
        
        # Sort by updated_at descending (most recently active first)
        all_contexts.sort(key=lambda c: c.updated_at, reverse=True)
        
        conversations = all_contexts[:limit]
        
        conversation_responses = [_context_to_response(c) for c in conversations]
        
        return {
            "conversations": conversation_responses,
            "total": len(conversation_responses)
        }
    
    except Exception as e:
        logger.error(f"Error listing conversations: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to list conversations")


@router.get("/{conversation_id}", response_model=ConversationResponse)
async def get_conversation_api(conversation_id: str):
    """
    Get conversation details by conversation ID.
    
    - **conversation_id**: The WhatsApp conversation ID (e.g., whatsapp:+919876543210)
    """
    try:
        agent = get_agent()
        context = agent.get_or_create_context(conversation_id)
        
        return _context_to_response(context)
    
    except Exception as e:
        logger.error(f"Error getting conversation {conversation_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get conversation")


@router.get("/{conversation_id}/history", response_model=List[dict])
async def get_conversation_history_api(conversation_id: str):
    """
    Get conversation action history.
    
    - **conversation_id**: The WhatsApp conversation ID
    """
    try:
        agent = get_agent()
        summary = agent.get_conversation_summary(conversation_id)
        
        return summary.get("history", [])
    
    except Exception as e:
        logger.error(f"Error getting conversation history {conversation_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get conversation history")


@router.post("/{conversation_id}/reset", response_model=ConversationResponse)
async def reset_conversation_api(conversation_id: str):
    """
    Reset a conversation to idle state.
    
    - **conversation_id**: The WhatsApp conversation ID
    """
    try:
        agent = get_agent()
        agent.reset_conversation(conversation_id)
        
        context = agent.get_or_create_context(conversation_id)
        
        logger.info(f"Reset conversation {conversation_id} via API")
        
        return _context_to_response(context)
    
    except Exception as e:
        logger.error(f"Error resetting conversation {conversation_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to reset conversation")


# ===== Helper Functions =====

def _context_to_response(context) -> dict:
    """Convert ConversationContext to response dict."""
    from services.agent.agent_loop import ALLOWED_ACTIONS
    
    allowed_actions = ALLOWED_ACTIONS.get(context.state, [])
    
    return {
        "conversation_id": context.conversation_id,
        "current_state": context.state.value,
        "previous_state": context.previous_state.value if context.previous_state else None,
        "current_intent": context.current_intent,
        "pending_data": context.pending_data,
        "allowed_actions": [a.value for a in allowed_actions],
        "history_count": len(context.history),
        "error_count": context.error_count,
        "created_at": context.created_at.isoformat(),
        "updated_at": context.updated_at.isoformat()
    }

