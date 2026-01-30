"""
Agentic Loop - State Management and Action Orchestration.

This module implements a state machine that:
1. Tracks conversation state
2. Validates allowed transitions
3. Decides next possible actions
4. Maintains context across interactions
"""

import logging
from typing import Dict, List, Optional, Any
from enum import Enum
from datetime import datetime, timedelta
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

# ===== STATE DEFINITIONS =====

class ConversationState(Enum):
    """Possible conversation states."""
    IDLE = "idle"                           # Initial state, no active workflow
    INVOICE_CREATING = "invoice_creating"   # Creating invoice, awaiting confirmation
    INVOICE_CONFIRMED = "invoice_confirmed" # Invoice confirmed, processing
    PAYMENT_RECORDING = "payment_recording" # Recording payment
    AWAITING_INFO = "awaiting_info"         # Waiting for additional information
    ERROR = "error"                         # Error state

class ActionType(Enum):
    """Possible actions the agent can take."""
    CREATE_INVOICE = "create_invoice"
    CONFIRM_INVOICE = "confirm_invoice"
    CANCEL_INVOICE = "cancel_invoice"
    RECORD_PAYMENT = "record_payment"
    CHECK_STATUS = "check_status"
    VIEW_INVOICES = "view_invoices"
    PROVIDE_INFO = "provide_info"
    GREET = "greet"
    HELP = "help"
    RESET = "reset"

# ===== STATE TRANSITIONS =====

# Define allowed state transitions
STATE_TRANSITIONS = {
    ConversationState.IDLE: [
        ConversationState.INVOICE_CREATING,
        ConversationState.PAYMENT_RECORDING,
        ConversationState.AWAITING_INFO,
        ConversationState.IDLE  # Can stay idle
    ],
    ConversationState.INVOICE_CREATING: [
        ConversationState.INVOICE_CONFIRMED,
        ConversationState.IDLE,  # Cancel
        ConversationState.ERROR
    ],
    ConversationState.INVOICE_CONFIRMED: [
        ConversationState.IDLE,  # Complete
        ConversationState.ERROR
    ],
    ConversationState.PAYMENT_RECORDING: [
        ConversationState.IDLE,  # Complete
        ConversationState.ERROR
    ],
    ConversationState.AWAITING_INFO: [
        ConversationState.INVOICE_CREATING,
        ConversationState.PAYMENT_RECORDING,
        ConversationState.IDLE,
        ConversationState.ERROR
    ],
    ConversationState.ERROR: [
        ConversationState.IDLE  # Reset after error
    ]
}

# Define allowed actions per state
ALLOWED_ACTIONS = {
    ConversationState.IDLE: [
        ActionType.CREATE_INVOICE,
        ActionType.RECORD_PAYMENT,
        ActionType.CHECK_STATUS,
        ActionType.VIEW_INVOICES,
        ActionType.GREET,
        ActionType.HELP
    ],
    ConversationState.INVOICE_CREATING: [
        ActionType.CONFIRM_INVOICE,
        ActionType.CANCEL_INVOICE,
        ActionType.HELP
    ],
    ConversationState.INVOICE_CONFIRMED: [
        # Limited actions while processing
        ActionType.HELP
    ],
    ConversationState.PAYMENT_RECORDING: [
        ActionType.PROVIDE_INFO,
        ActionType.CANCEL_INVOICE,  # Cancel payment
        ActionType.HELP
    ],
    ConversationState.AWAITING_INFO: [
        ActionType.PROVIDE_INFO,
        ActionType.CANCEL_INVOICE,
        ActionType.HELP
    ],
    ConversationState.ERROR: [
        ActionType.RESET,
        ActionType.HELP
    ]
}

# ===== CONTEXT DATACLASS =====

@dataclass
class ConversationContext:
    """Context tracking for a conversation."""
    conversation_id: str
    state: ConversationState = ConversationState.IDLE
    previous_state: Optional[ConversationState] = None
    current_intent: Optional[str] = None
    pending_data: Dict[str, Any] = field(default_factory=dict)
    history: List[Dict[str, Any]] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    error_count: int = 0
    
    def add_to_history(self, action: str, details: Dict[str, Any]):
        """Add an action to conversation history."""
        self.history.append({
            "timestamp": datetime.now(),
            "action": action,
            "state": self.state.value,
            "details": details
        })
        self.updated_at = datetime.now()

# ===== AGENT LOOP CLASS =====

class AgentLoop:
    """
    Main agentic loop for managing conversation state and actions.
    
    Responsibilities:
    - Track conversation state per user
    - Validate state transitions
    - Determine allowed actions
    - Maintain conversation context
    - Reject illegal operations
    """
    
    def __init__(self):
        """Initialize the agent loop."""
        self.contexts: Dict[str, ConversationContext] = {}
        logger.info("AgentLoop initialized")
    
    def get_or_create_context(self, conversation_id: str) -> ConversationContext:
        """
        Get existing context or create new one.
        
        Args:
            conversation_id: WhatsApp conversation ID
            
        Returns:
            ConversationContext: Context for this conversation
        """
        if conversation_id not in self.contexts:
            self.contexts[conversation_id] = ConversationContext(
                conversation_id=conversation_id
            )
            logger.info(f"Created new context for {conversation_id}")
        
        return self.contexts[conversation_id]
    
    def get_current_state(self, conversation_id: str) -> ConversationState:
        """Get current state for a conversation."""
        context = self.get_or_create_context(conversation_id)
        return context.state
    
    def is_action_allowed(
        self,
        conversation_id: str,
        action: ActionType
    ) -> bool:
        """
        Check if an action is allowed in the current state.
        
        Args:
            conversation_id: WhatsApp conversation ID
            action: Action to check
            
        Returns:
            bool: True if action is allowed
        """
        context = self.get_or_create_context(conversation_id)
        allowed = ALLOWED_ACTIONS.get(context.state, [])
        
        is_allowed = action in allowed
        
        if not is_allowed:
            logger.warning(
                f"Action {action.value} not allowed in state {context.state.value} "
                f"for {conversation_id}"
            )
        
        return is_allowed
    
    def transition_to(
        self,
        conversation_id: str,
        new_state: ConversationState,
        reason: str = ""
    ) -> bool:
        """
        Attempt to transition to a new state.
        
        Args:
            conversation_id: WhatsApp conversation ID
            new_state: Target state
            reason: Reason for transition (for logging)
            
        Returns:
            bool: True if transition was successful
        """
        context = self.get_or_create_context(conversation_id)
        current_state = context.state
        
        # Check if transition is allowed
        allowed_transitions = STATE_TRANSITIONS.get(current_state, [])
        
        if new_state not in allowed_transitions:
            logger.error(
                f"Invalid transition from {current_state.value} to {new_state.value} "
                f"for {conversation_id}. Reason: {reason}"
            )
            return False
        
        # Perform transition
        context.previous_state = current_state
        context.state = new_state
        context.updated_at = datetime.now()
        
        context.add_to_history("state_transition", {
            "from": current_state.value,
            "to": new_state.value,
            "reason": reason
        })
        
        logger.info(
            f"Transitioned {conversation_id} from {current_state.value} to "
            f"{new_state.value}. Reason: {reason}"
        )
        
        return True
    
    def execute_action(
        self,
        conversation_id: str,
        action: ActionType,
        intent: str,
        entities: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Execute an action if allowed in current state.
        
        Args:
            conversation_id: WhatsApp conversation ID
            action: Action to execute
            intent: User intent
            entities: Extracted entities
            
        Returns:
            dict: Result with status and next steps
        """
        context = self.get_or_create_context(conversation_id)
        
        # Check if action is allowed
        if not self.is_action_allowed(conversation_id, action):
            return {
                "status": "ACTION_REJECTED",
                "error": f"Action {action.value} not allowed in state {context.state.value}",
                "allowed_actions": [a.value for a in ALLOWED_ACTIONS.get(context.state, [])],
                "current_state": context.state.value
            }
        
        # Update context
        context.current_intent = intent
        context.add_to_history("action_executed", {
            "action": action.value,
            "intent": intent,
            "entities": entities
        })
        
        # Determine next state based on action
        next_state = self._determine_next_state(action, context.state)
        
        if next_state:
            self.transition_to(conversation_id, next_state, f"Action: {action.value}")
        
        return {
            "status": "ACTION_ACCEPTED",
            "action": action.value,
            "current_state": context.state.value,
            "allowed_next_actions": [a.value for a in ALLOWED_ACTIONS.get(context.state, [])]
        }
    
    def store_pending_data(
        self,
        conversation_id: str,
        key: str,
        value: Any
    ):
        """
        Store data in conversation context.
        
        Args:
            conversation_id: WhatsApp conversation ID
            key: Data key
            value: Data value
        """
        context = self.get_or_create_context(conversation_id)
        context.pending_data[key] = value
        context.updated_at = datetime.now()
        
        logger.debug(f"Stored pending data for {conversation_id}: {key}")
    
    def get_pending_data(
        self,
        conversation_id: str,
        key: str
    ) -> Optional[Any]:
        """
        Retrieve pending data from context.
        
        Args:
            conversation_id: WhatsApp conversation ID
            key: Data key
            
        Returns:
            Any: Stored value or None
        """
        context = self.get_or_create_context(conversation_id)
        return context.pending_data.get(key)
    
    def clear_pending_data(self, conversation_id: str):
        """Clear all pending data for a conversation."""
        context = self.get_or_create_context(conversation_id)
        context.pending_data.clear()
        context.updated_at = datetime.now()
        
        logger.debug(f"Cleared pending data for {conversation_id}")
    
    def reset_conversation(self, conversation_id: str):
        """
        Reset conversation to IDLE state.
        
        Args:
            conversation_id: WhatsApp conversation ID
        """
        context = self.get_or_create_context(conversation_id)
        
        context.add_to_history("reset", {
            "previous_state": context.state.value
        })
        
        context.state = ConversationState.IDLE
        context.current_intent = None
        context.pending_data.clear()
        context.error_count = 0
        context.updated_at = datetime.now()
        
        logger.info(f"Reset conversation for {conversation_id}")
    
    def record_error(self, conversation_id: str, error: str):
        """
        Record an error and transition to error state if needed.
        
        Args:
            conversation_id: WhatsApp conversation ID
            error: Error description
        """
        context = self.get_or_create_context(conversation_id)
        context.error_count += 1
        
        context.add_to_history("error", {
            "error": error,
            "error_count": context.error_count
        })
        
        # Transition to error state if too many errors
        if context.error_count >= 3:
            self.transition_to(
                conversation_id,
                ConversationState.ERROR,
                f"Too many errors: {context.error_count}"
            )
        
        logger.warning(f"Error recorded for {conversation_id}: {error}")
    
    def get_conversation_summary(self, conversation_id: str) -> Dict[str, Any]:
        """
        Get summary of conversation state.
        
        Args:
            conversation_id: WhatsApp conversation ID
            
        Returns:
            dict: Conversation summary
        """
        context = self.get_or_create_context(conversation_id)
        
        return {
            "conversation_id": conversation_id,
            "current_state": context.state.value,
            "previous_state": context.previous_state.value if context.previous_state else None,
            "current_intent": context.current_intent,
            "pending_data": context.pending_data,
            "allowed_actions": [a.value for a in ALLOWED_ACTIONS.get(context.state, [])],
            "history_count": len(context.history),
            "error_count": context.error_count,
            "created_at": context.created_at.isoformat(),
            "updated_at": context.updated_at.isoformat()
        }
    
    def cleanup_old_contexts(self, max_age_hours: int = 24):
        """
        Remove contexts older than specified age.
        
        Args:
            max_age_hours: Maximum age in hours
            
        Returns:
            int: Number of contexts removed
        """
        cutoff = datetime.now() - timedelta(hours=max_age_hours)
        to_remove = [
            conv_id for conv_id, ctx in self.contexts.items()
            if ctx.updated_at < cutoff and ctx.state == ConversationState.IDLE
        ]
        
        for conv_id in to_remove:
            del self.contexts[conv_id]
        
        if to_remove:
            logger.info(f"Cleaned up {len(to_remove)} old contexts")
        
        return len(to_remove)
    
    def _determine_next_state(
        self,
        action: ActionType,
        current_state: ConversationState
    ) -> Optional[ConversationState]:
        """
        Determine next state based on action and current state.
        
        Args:
            action: Action being executed
            current_state: Current conversation state
            
        Returns:
            ConversationState or None: Next state, or None if no transition
        """
        # Define state transitions based on actions
        action_state_map = {
            ActionType.CREATE_INVOICE: ConversationState.INVOICE_CREATING,
            ActionType.CONFIRM_INVOICE: ConversationState.INVOICE_CONFIRMED,
            ActionType.CANCEL_INVOICE: ConversationState.IDLE,
            ActionType.RECORD_PAYMENT: ConversationState.PAYMENT_RECORDING,
            ActionType.RESET: ConversationState.IDLE,
        }
        
        return action_state_map.get(action)

# ===== GLOBAL AGENT INSTANCE =====

# Create global agent instance
agent = AgentLoop()

# ===== CONVENIENCE FUNCTIONS =====

def get_agent() -> AgentLoop:
    """Get the global agent instance."""
    return agent

def map_intent_to_action(intent: str) -> Optional[ActionType]:
    """
    Map user intent to action type.
    
    Args:
        intent: User intent from NLP
        
    Returns:
        ActionType or None: Corresponding action
    """
    intent_action_map = {
        "create_invoice": ActionType.CREATE_INVOICE,
        "confirmation_yes": ActionType.CONFIRM_INVOICE,
        "confirm": ActionType.CONFIRM_INVOICE,
        "confirmation_no": ActionType.CANCEL_INVOICE,
        "cancel": ActionType.CANCEL_INVOICE,
        "record_payment": ActionType.RECORD_PAYMENT,
        "check_payment_status": ActionType.CHECK_STATUS,
        "view_invoices": ActionType.VIEW_INVOICES,
        "get_invoice_details": ActionType.CHECK_STATUS,
        "outstanding_invoices": ActionType.VIEW_INVOICES,
        "greeting": ActionType.GREET,
        "help": ActionType.HELP,
    }
    
    return intent_action_map.get(intent)