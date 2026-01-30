from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional
from enum import Enum

class InvoiceStatus(Enum):
    DRAFT = "draft"
    PENDING = "pending"
    SENT = "sent"
    PAID = "paid"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"

class PaymentStatus(Enum):
    PENDING = "pending"
    PARTIAL = "partial"
    PAID = "paid"
    FAILED = "failed"

@dataclass
class InvoiceItem:
    """Single line item in an invoice."""
    description: str
    quantity: float
    unit_price: float
    total: float = field(init=False)
    
    def __post_init__(self):
        self.total = self.quantity * self.unit_price


@dataclass
class Invoice:
    """Invoice data model."""
    invoice_number: str
    customer_id: str
    customer_name: str
    customer_phone: str
    items: List[InvoiceItem]
    total: float
    status: InvoiceStatus = InvoiceStatus.DRAFT
    created_at: datetime = field(default_factory=datetime.now)
    due_date: Optional[datetime] = None
    paid_date: Optional[datetime] = None
    pdf_url: Optional[str] = None
    notes: Optional[str] = None
    
    def to_dict(self) -> dict:
        return {
            "invoice_number": self.invoice_number,
            "customer_id": self.customer_id,
            "customer_name": self.customer_name,
            "customer_phone": self.customer_phone,
            "items": [
                {
                    "description": item.description,
                    "quantity": item.quantity,
                    "unit_price": item.unit_price,
                    "total": item.total
                }
                for item in self.items
            ],
            "total": self.total,
            "status": self.status.value,
            "created_at": self.created_at.isoformat(),
            "due_date": self.due_date.isoformat() if self.due_date else None,
            "paid_date": self.paid_date.isoformat() if self.paid_date else None,
            "pdf_url": self.pdf_url,
            "notes": self.notes
        }

@dataclass
class Customer:
    """Customer data model."""
    customer_id: str
    name: str
    phone: str
    email: Optional[str] = None
    address: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    total_invoices: int = 0
    total_revenue: float = 0.0
    
    def to_dict(self) -> dict:
        return {
            "customer_id": self.customer_id,
            "name": self.name,
            "phone": self.phone,
            "email": self.email,
            "address": self.address,
            "created_at": self.created_at.isoformat(),
            "total_invoices": self.total_invoices,
            "total_revenue": self.total_revenue
        }

@dataclass
class Payment:
    """Payment record."""
    payment_id: str
    invoice_number: str
    amount: float
    payment_method: str
    status: PaymentStatus
    transaction_id: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.now)
    notes: Optional[str] = None
    
    def to_dict(self) -> dict:
        return {
            "payment_id": self.payment_id,
            "invoice_number": self.invoice_number,
            "amount": self.amount,
            "payment_method": self.payment_method,
            "status": self.status.value,
            "transaction_id": self.transaction_id,
            "created_at": self.created_at.isoformat(),
            "notes": self.notes
        }
