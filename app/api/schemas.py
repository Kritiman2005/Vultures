"""
API Schemas - Pydantic models for request/response validation.
"""

from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field
from enum import Enum


# ===== Enums =====

class InvoiceStatusEnum(str, Enum):
    DRAFT = "draft"
    PENDING = "pending"
    SENT = "sent"
    PAID = "paid"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"


class PaymentStatusEnum(str, Enum):
    PENDING = "pending"
    PARTIAL = "partial"
    PAID = "paid"
    FAILED = "failed"


# ===== Invoice Schemas =====

class InvoiceItemCreate(BaseModel):
    """Schema for creating an invoice item."""
    description: str = Field(..., min_length=1, max_length=500)
    quantity: float = Field(..., ge=0)
    unit_price: float = Field(..., ge=0)


class InvoiceItemResponse(BaseModel):
    """Schema for invoice item in response."""
    description: str
    quantity: float
    unit_price: float
    total: float

    class Config:
        from_attributes = True


class InvoiceCreate(BaseModel):
    """Schema for creating an invoice via API."""
    customer_name: str = Field(..., min_length=1, max_length=200)
    customer_phone: str = Field(..., min_length=10, max_length=20)
    customer_email: Optional[str] = None
    customer_address: Optional[str] = None
    amount: float = Field(..., ge=0)
    items: Optional[List[InvoiceItemCreate]] = None
    due_date: Optional[datetime] = None
    notes: Optional[str] = None


class InvoiceResponse(BaseModel):
    """Schema for invoice response."""
    invoice_number: str
    customer_id: str
    customer_name: str
    customer_phone: str
    items: List[InvoiceItemResponse]
    total: float
    status: str
    created_at: datetime
    due_date: Optional[datetime]
    paid_date: Optional[datetime]
    pdf_url: Optional[str]
    notes: Optional[str]

    class Config:
        from_attributes = True


class InvoiceListResponse(BaseModel):
    """Schema for invoice list response."""
    invoices: List[InvoiceResponse]
    total: int
    limit: int


# ===== Customer Schemas =====

class CustomerCreate(BaseModel):
    """Schema for creating a customer via API."""
    name: str = Field(..., min_length=1, max_length=200)
    phone: str = Field(..., min_length=10, max_length=20)
    email: Optional[str] = None
    address: Optional[str] = None


class CustomerResponse(BaseModel):
    """Schema for customer response."""
    customer_id: str
    name: str
    phone: str
    email: Optional[str]
    address: Optional[str]
    created_at: datetime
    total_invoices: int
    total_revenue: float

    class Config:
        from_attributes = True


class CustomerListResponse(BaseModel):
    """Schema for customer list response."""
    customers: List[CustomerResponse]
    total: int


# ===== Payment Schemas =====

class PaymentCreate(BaseModel):
    """Schema for creating a payment via API."""
    invoice_number: str = Field(..., min_length=1)
    amount: float = Field(..., gt=0)
    payment_method: str = Field(..., min_length=1)
    transaction_id: Optional[str] = None
    notes: Optional[str] = None


class PaymentResponse(BaseModel):
    """Schema for payment response."""
    payment_id: str
    invoice_number: str
    amount: float
    payment_method: str
    status: str
    transaction_id: Optional[str]
    created_at: datetime
    notes: Optional[str]

    class Config:
        from_attributes = True


class PaymentStatusResponse(BaseModel):
    """Schema for payment status response."""
    invoice_number: str
    total: float
    paid: float
    outstanding: float
    status: str
    payments: List[PaymentResponse]


class PaymentListResponse(BaseModel):
    """Schema for payment list response."""
    payments: List[PaymentResponse]
    total: int


# ===== Conversation Schemas =====

class ConversationStateEnum(str, Enum):
    IDLE = "idle"
    INVOICE_CREATING = "invoice_creating"
    INVOICE_CONFIRMED = "invoice_confirmed"
    PAYMENT_RECORDING = "payment_recording"
    AWAITING_INFO = "awaiting_info"
    ERROR = "error"


class ActionHistoryItem(BaseModel):
    """Schema for action history item."""
    timestamp: datetime
    action: str
    state: str
    details: dict


class ConversationResponse(BaseModel):
    """Schema for conversation response."""
    conversation_id: str
    current_state: str
    previous_state: Optional[str]
    current_intent: Optional[str]
    pending_data: dict
    allowed_actions: List[str]
    history_count: int
    error_count: int
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    """Schema for conversation list response."""
    conversations: List[ConversationResponse]
    total: int


# ===== Error Schemas =====

class ErrorResponse(BaseModel):
    """Schema for error response."""
    error: str
    detail: Optional[str] = None
    status_code: int

