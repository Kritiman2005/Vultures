"""
Customers API v1 - Customer management endpoints.
"""

import logging
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Query

from app.api.schemas import (
    CustomerCreate,
    CustomerResponse,
    CustomerListResponse
)
from services.business.customer_manager import (
    get_customer,
    get_customer_by_phone,
    get_or_create_customer,
    customers_db
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/customers", tags=["Customers"])


@router.get("", response_model=CustomerListResponse)
async def list_customers_api(
    limit: int = Query(50, ge=1, le=200, description="Maximum results to return")
):
    """
    List all customers.
    
    - **limit**: Maximum number of customers to return (default 50, max 200)
    """
    try:
        all_customers = list(customers_db.values())
        
        # Sort by created_at descending (newest first)
        all_customers.sort(key=lambda c: c.created_at, reverse=True)
        
        customers = all_customers[:limit]
        
        customer_responses = [_customer_to_response(c) for c in customers]
        
        return {
            "customers": customer_responses,
            "total": len(customer_responses)
        }
    
    except Exception as e:
        logger.error(f"Error listing customers: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to list customers")


@router.get("/{customer_id}", response_model=CustomerResponse)
async def get_customer_api(customer_id: str):
    """
    Get customer details by customer ID.
    
    - **customer_id**: The customer ID (e.g., CUST-ABC12345)
    """
    try:
        customer = get_customer(customer_id)
        
        if not customer:
            raise HTTPException(
                status_code=404,
                detail=f"Customer '{customer_id}' not found"
            )
        
        return _customer_to_response(customer)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting customer {customer_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get customer")


@router.get("/phone/{phone}", response_model=CustomerResponse)
async def get_customer_by_phone_api(phone: str):
    """
    Get customer by phone number.
    
    - **phone**: Customer's phone number
    """
    try:
        customer = get_customer_by_phone(phone)
        
        if not customer:
            raise HTTPException(
                status_code=404,
                detail=f"Customer with phone '{phone}' not found"
            )
        
        return _customer_to_response(customer)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error getting customer by phone {phone}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to get customer")


@router.post("", response_model=CustomerResponse, status_code=201)
async def create_customer_api(data: CustomerCreate):
    """
    Create a new customer via API.
    
    - **name**: Customer name
    - **phone**: Phone number
    - **email**: Optional email address
    - **address**: Optional address
    """
    try:
        # Check if customer already exists
        existing = get_customer_by_phone(data.phone)
        if existing:
            raise HTTPException(
                status_code=409,
                detail=f"Customer with phone '{data.phone}' already exists"
            )
        
        # Create new customer
        from services.business.customer_manager import create_customer
        customer = create_customer(
            name=data.name,
            phone=data.phone,
            email=data.email,
            address=data.address
        )
        
        logger.info(f"Created customer {customer.customer_id} via API")
        
        return _customer_to_response(customer)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error creating customer: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to create customer")


# ===== Helper Functions =====

def _customer_to_response(customer) -> dict:
    """Convert Customer object to response dict."""
    return {
        "customer_id": customer.customer_id,
        "name": customer.name,
        "phone": customer.phone,
        "email": customer.email,
        "address": customer.address,
        "created_at": customer.created_at.isoformat(),
        "total_invoices": customer.total_invoices,
        "total_revenue": customer.total_revenue
    }

