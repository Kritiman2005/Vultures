"""
Message Handler - Entry point for Twilio webhooks and FastAPI server.

This module provides:
1. Twilio WhatsApp webhook endpoint
2. REST API endpoints for frontend
"""

import os
import logging
from typing import Dict, Any
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from services.nlp.intent_classifier import extract_intent
from services.business.workflow_engine import execute_workflow
from app.api.v1.router import router as api_v1_router

logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="Vultures Invoice Bot",
    version="1.0.0",
    description="WhatsApp invoice management bot with REST API for frontend"
)

# Add CORS middleware for frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class WebhookResponse(BaseModel):
    status: str
    message: str


# ===== Health Check =====

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "service": "vultures-invoice-bot"}


@app.get("/")
async def root():
    """Root endpoint with API info."""
    return {
        "service": "Vultures Invoice Bot",
        "version": "1.0.0",
        "endpoints": {
            "whatsapp_webhook": "POST /webhook/whatsapp",
            "voice_webhook": "POST /webhook/voice",
            "api_v1": "GET/POST /api/v1/*"
        }
    }


# ===== Twilio Webhooks =====

@app.post("/webhook/whatsapp")
async def whatsapp_webhook(request: Request):
    """
    Twilio WhatsApp webhook endpoint.
    
    Receives incoming messages from Twilio and processes them
    through the intent classifier and workflow engine.
    """
    try:
        # Get form data from Twilio
        form_data = await request.form()
        
        # Extract message details
        from_number = form_data.get("From", "")
        message_body = form_data.get("Body", "")
        message_sid = form_data.get("MessageSid", "")
        
        # Validate we have required data
        if not from_number or not message_body:
            logger.warning("Missing From or Body in webhook request")
            return {"status": "ignored", "reason": "missing_data"}
        
        # Clean conversation ID
        conversation_id = from_number.strip()
        
        logger.info(f"Received message from {conversation_id}: {message_body[:100]}")
        
        # Step 1: Extract intent and entities using NLP
        try:
            nlp_result = extract_intent(message_body)
            
            if "error" in nlp_result:
                logger.error(f"NLP error: {nlp_result}")
                # Fallback to unknown intent
                intent = "unknown"
                entities = {}
            else:
                intent = nlp_result.get("intent", "unknown")
                entities = nlp_result.get("entities", {})
                
        except Exception as e:
            logger.error(f"Error in NLP processing: {e}")
            intent = "unknown"
            entities = {}
        
        # Step 2: Execute workflow
        try:
            result = execute_workflow(intent, entities, conversation_id)
            logger.info(f"Workflow result: {result.get('status')}")
            return {"status": "processed", "result": result}
            
        except Exception as e:
            logger.error(f"Workflow execution error: {e}", exc_info=True)
            return {"status": "error", "error": str(e)}
    
    except Exception as e:
        logger.error(f"Webhook error: {e}", exc_info=True)
        return {"status": "error", "error": str(e)}


@app.post("/webhook/voice")
async def voice_webhook(request: Request):
    """
    Handle incoming voice messages (audio notes from WhatsApp).
    
    Twilio sends audio as a media URL that needs to be downloaded
    and processed through speech-to-text.
    """
    try:
        form_data = await request.form()
        
        from_number = form_data.get("From", "")
        media_url = form_data.get("MediaUrl0", "")
        
        if not from_number:
            return {"status": "ignored", "reason": "missing_number"}
        
        if not media_url:
            # No audio, treat as regular message
            return await whatsapp_webhook(request)
        
        conversation_id = from_number.strip()
        
        logger.info(f"Received voice message from {conversation_id}")
        
        # For now, log that voice processing would happen here
        # In production, this would:
        # 1. Download audio from media_url
        # 2. Call speech_to_text.transcribe_audio()
        # 3. Process the transcribed text through intent extraction
        # 4. Execute workflow
        
        return {
            "status": "received",
            "message": "Voice message received. Processing not yet implemented."
        }
    
    except Exception as e:
        logger.error(f"Voice webhook error: {e}", exc_info=True)
        return {"status": "error", "error": str(e)}


# ===== Frontend API Routes =====

# Include the v1 API router
app.include_router(api_v1_router)


# ===== CLI Entry Point =====

if __name__ == "__main__":
    import uvicorn
    
    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # Run server
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)

