import logging 
import uuid
from typing import Optional
from datetime import datetime
from services.business.models import Customer

logger = logging.getLogger(__name__)

# In-memory storage (replace with database)
customers_db: dict[str, Customer] = {}

def get_customer(customer_id: str) -> Optional[Customer]:
    """Get customer by ID."""
    return customers_db.get(customer_id)

def get_customer_by_phone(phone: str) -> Optional[Customer]:
    """Get customer by phone number."""
    # Normalize phone
    normalized = phone.replace("whatsapp:", "").replace("+", "").strip()
    
    for customer in customers_db.values():
        if customer.phone.replace("+", "") == normalized:
            return customer
    
    return None

def create_customer(name: str, phone: str, **kwargs) -> Customer:
    """Create new customer."""
    
    customer_id = f"CUST-{uuid.uuid4().hex[:8].upper()}"
    
    customer = Customer(
        customer_id=customer_id,
        name=name,
        phone=phone,
        email=kwargs.get("email"),
        address=kwargs.get("address")
    )
    
    customers_db[customer_id] = customer
    logger.info(f"Created customer {customer_id}: {name}")
    
    return customer  

def update_customer(customer_id: str, **kwargs) -> Optional[Customer]:
    """Update customer details."""
    customer = customers_db.get(customer_id)
    
    if not customer:
        return None
    
    for key, value in kwargs.items():
        if hasattr(customer, key) and value is not None:
            setattr(customer, key, value)
    
    logger.info(f"Updated customer {customer_id}")
    return customer

def get_or_create_customer(phone: str, name: str = "Customer") -> Customer:
    """Get existing customer or create new one."""
    customer = get_customer_by_phone(phone)
    
    if customer:
        return customer
    
    return create_customer(name=name, phone=phone)