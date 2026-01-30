import logging 
import os
from typing import Optional
from datetime import datetime
from io import BytesIO
import boto3
from botocore.exceptions import ClientError
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import inch
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_RIGHT, TA_CENTER, TA_LEFT
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, Image
from reportlab.lib import colors
from services.business.models import Invoice

logger = logging.getLogger(__name__)

# S3 Configuration
S3_BUCKET = os.getenv('S3_BUCKET_NAME', 'your-invoice-bucket')
S3_REGION = os.getenv('AWS_REGION', 'ap-south-1')  # Mumbai region for India
S3_FOLDER = 'invoices'

# Company Details (configure these in environment or database)
COMPANY_NAME = os.getenv('COMPANY_NAME', 'Your Company Name')
COMPANY_ADDRESS = os.getenv('COMPANY_ADDRESS', '123 Business Street, Mumbai, India')
COMPANY_PHONE = os.getenv('COMPANY_PHONE', '+91 9876543210')
COMPANY_EMAIL = os.getenv('COMPANY_EMAIL', 'info@yourcompany.com')
COMPANY_GSTIN = os.getenv('COMPANY_GSTIN', '27AABCU9603R1ZM')
COMPANY_LOGO_URL = os.getenv('COMPANY_LOGO_URL', None)  # Optional logo URL

def generate_invoice_pdf(invoice: Invoice) -> Optional[str]:
    """
    Generate PDF invoice and upload to S3.
    
    Args:
        invoice: Invoice object with all details
    
    Returns:
        str: Public S3 URL of generated PDF, or None if failed
    """
    try:
        logger.info(f"Generating PDF for invoice {invoice.invoice_number}")
        
        # Create PDF in memory
        pdf_buffer = BytesIO()
        
        # Generate PDF content
        _create_pdf_content(pdf_buffer, invoice)
        
        # Upload to S3
        pdf_url = _upload_to_s3(pdf_buffer, invoice.invoice_number)
        
        if pdf_url:
            logger.info(f"Invoice PDF uploaded successfully: {pdf_url}")
            return pdf_url
        else:
            logger.error(f"Failed to upload PDF for {invoice.invoice_number}")
            return None
    
    except Exception as e:
        logger.error(f"Error generating invoice PDF: {e}", exc_info=True)
        return None
    
def _create_pdf_content(buffer: BytesIO, invoice: Invoice):
    """
    Create PDF content using ReportLab - simplified version without GST.
    """
    # Create document
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=0.5*inch,
        leftMargin=0.5*inch,
        topMargin=0.5*inch,
        bottomMargin=0.5*inch
    )
    
    # Container for elements
    elements = []
    
    # Styles
    styles = getSampleStyleSheet()
    
    # Custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        textColor=colors.HexColor('#1a1a1a'),
        spaceAfter=12,
        alignment=TA_CENTER
    )
    
    heading_style = ParagraphStyle(
        'CustomHeading',
        parent=styles['Heading2'],
        fontSize=12,
        textColor=colors.HexColor('#333333'),
        spaceAfter=6
    )
    
    normal_style = ParagraphStyle(
        'CustomNormal',
        parent=styles['Normal'],
        fontSize=10,
        textColor=colors.HexColor('#666666')
    )
    
    right_align_style = ParagraphStyle(
        'RightAlign',
        parent=normal_style,
        alignment=TA_RIGHT
    )
    
    # Add company logo (if available)
    if COMPANY_LOGO_URL:
        try:
            logo = Image(COMPANY_LOGO_URL, width=2*inch, height=1*inch)
            elements.append(logo)
            elements.append(Spacer(1, 0.2*inch))
        except:
            logger.warning("Could not load company logo")
    
    # Header - Company Details
    elements.append(Paragraph(COMPANY_NAME, title_style))
    elements.append(Paragraph(COMPANY_ADDRESS, normal_style))
    elements.append(Paragraph(f"Phone: {COMPANY_PHONE} | Email: {COMPANY_EMAIL}", normal_style))
    elements.append(Spacer(1, 0.3*inch))
    
    # Invoice title and number
    elements.append(Paragraph("INVOICE", title_style))
    elements.append(Spacer(1, 0.2*inch))
    
    # Invoice details table
    invoice_details = [
        [Paragraph(f"<b>Invoice Number:</b> {invoice.invoice_number}", normal_style),
         Paragraph(f"<b>Date:</b> {invoice.created_at.strftime('%d-%b-%Y')}", right_align_style)],
        [Paragraph(f"<b>Due Date:</b> {invoice.due_date.strftime('%d-%b-%Y') if invoice.due_date else 'N/A'}", normal_style),
         Paragraph(f"<b>Status:</b> {invoice.status.value.upper()}", right_align_style)]
    ]
    
    invoice_info_table = Table(invoice_details, colWidths=[3.5*inch, 3.5*inch])
    invoice_info_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
    ]))
    elements.append(invoice_info_table)
    elements.append(Spacer(1, 0.3*inch))
    
    # Bill to section
    elements.append(Paragraph("<b>Bill To:</b>", heading_style))
    elements.append(Paragraph(invoice.customer_name, normal_style))
    elements.append(Paragraph(f"Phone: {invoice.customer_phone}", normal_style))
    elements.append(Spacer(1, 0.3*inch))
    
    # Items table
    items_data = [
        [
            Paragraph('<b>Item Description</b>', normal_style),
            Paragraph('<b>Qty</b>', normal_style),
            Paragraph('<b>Rate</b>', normal_style),
            Paragraph('<b>Amount</b>', right_align_style)
        ]
    ]
    
    for item in invoice.items:
        items_data.append([
            Paragraph(item.description, normal_style),
            Paragraph(str(item.quantity), normal_style),
            Paragraph(f"₹{item.unit_price:,.2f}", normal_style),
            Paragraph(f"₹{item.total:,.2f}", right_align_style)
        ])
    
    items_table = Table(items_data, colWidths=[3.5*inch, 1*inch, 1.5*inch, 1.5*inch])
    items_table.setStyle(TableStyle([
        # Header
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#f0f0f0')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.HexColor('#333333')),
        ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 10),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('TOPPADDING', (0, 0), (-1, 0), 12),
        
        # Body
        ('ALIGN', (1, 1), (2, -1), 'CENTER'),
        ('ALIGN', (3, 1), (3, -1), 'RIGHT'),
        ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 1), (-1, -1), 9),
        ('TOPPADDING', (0, 1), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 8),
        
        # Grid
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cccccc')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    
    elements.append(items_table)
    elements.append(Spacer(1, 0.2*inch))
    
    # Total - no GST, just the total
    grand_total_data = [
        ['', '', Paragraph('<b>TOTAL:</b>', heading_style), Paragraph(f"<b>₹{invoice.total:,.2f}</b>", right_align_style)]
    ]
    
    grand_total_table = Table(grand_total_data, colWidths=[3.5*inch, 1*inch, 1.5*inch, 1.5*inch])
    grand_total_table.setStyle(TableStyle([
        ('BACKGROUND', (2, 0), (3, 0), colors.HexColor('#f0f0f0')),
        ('ALIGN', (2, 0), (2, 0), 'RIGHT'),
        ('ALIGN', (3, 0), (3, 0), 'RIGHT'),
        ('TOPPADDING', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 10),
        ('BOX', (2, 0), (3, 0), 1.5, colors.HexColor('#333333')),
    ]))
    
    elements.append(grand_total_table)
    elements.append(Spacer(1, 0.4*inch))
    
    # Notes (if any)
    if invoice.notes:
        elements.append(Paragraph("<b>Notes:</b>", heading_style))
        elements.append(Paragraph(invoice.notes, normal_style))
        elements.append(Spacer(1, 0.2*inch))
    
    # Terms and conditions
    elements.append(Spacer(1, 0.3*inch))
    elements.append(Paragraph("<b>Terms & Conditions:</b>", heading_style))
    terms = [
        "Payment is due within 30 days of invoice date.",
        "Please include invoice number with payment.",
        "For any queries, contact us at the above details."
    ]
    for term in terms:
        elements.append(Paragraph(f"• {term}", normal_style))
    
    # Footer
    elements.append(Spacer(1, 0.4*inch))
    footer_style = ParagraphStyle(
        'Footer',
        parent=normal_style,
        fontSize=8,
        textColor=colors.HexColor('#999999'),
        alignment=TA_CENTER
    )
    elements.append(Paragraph(f"This is a computer-generated invoice and does not require a signature.", footer_style))
    elements.append(Paragraph(f"Generated on {datetime.now().strftime('%d-%b-%Y %I:%M %p')}", footer_style))
    
    # Build PDF
    doc.build(elements)
    
    # Reset buffer position
    buffer.seek(0)

def upload_to_s3(pdf_buffer: BytesIO, invoice_number: str) -> Optional[str]:
    """
    Upload PDF to S3 and return public URL.
    
    Args:
        pdf_buffer: BytesIO buffer containing PDF
        invoice_number: Invoice number for filename
    
    Returns:
        str: Public S3 URL or None if failed
    """
    try:
        # Initialize S3 client
        s3_client = boto3.client(
            's3',
            aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
            aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY'),
            region_name=S3_REGION
        )
        
        # Generate S3 key
        timestamp = datetime.now().strftime('%Y%m%d')
        s3_key = f"{S3_FOLDER}/{timestamp}/{invoice_number}.pdf"
        
        # Upload to S3
        pdf_buffer.seek(0)
        s3_client.upload_fileobj(
            pdf_buffer,
            S3_BUCKET,
            s3_key,
            ExtraArgs={
                'ContentType': 'application/pdf',
                'ACL': 'public-read',  # Make file publicly accessible
                'CacheControl': 'max-age=31536000',  # Cache for 1 year
                'Metadata': {
                    'invoice-number': invoice_number,
                    'generated-at': datetime.now().isoformat()
                }
            }
        )
        
        # Generate public URL
        public_url = f"https://{S3_BUCKET}.s3.{S3_REGION}.amazonaws.com/{s3_key}"
        
        logger.info(f"PDF uploaded to S3: {public_url}")
        
        return public_url
    
    except ClientError as e:
        logger.error(f"S3 upload error: {e}", exc_info=True)
        return None
    
    except Exception as e:
        logger.error(f"Unexpected error uploading to S3: {e}", exc_info=True)
        return None

def delete_invoice_from_s3(invoice_number: str) -> bool:
    """
    Delete invoice PDF from S3.
    
    Args:
        invoice_number: Invoice number
    
    Returns:
        bool: True if deleted successfully
    """
    try:
        s3_client = boto3.client(
            's3',
            aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
            aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY'),
            region_name=S3_REGION
        )
        
        # List all objects with this invoice number
        response = s3_client.list_objects_v2(
            Bucket=S3_BUCKET,
            Prefix=f"{S3_FOLDER}/",
        )
        
        if 'Contents' not in response:
            logger.warning(f"No files found for invoice {invoice_number}")
            return False
        
        # Find and delete matching files
        deleted = False
        for obj in response['Contents']:
            if invoice_number in obj['Key']:
                s3_client.delete_object(Bucket=S3_BUCKET, Key=obj['Key'])
                logger.info(f"Deleted {obj['Key']} from S3")
                deleted = True
        
        return deleted
    
    except Exception as e:
        logger.error(f"Error deleting from S3: {e}", exc_info=True)
        return False

def get_invoice_url(invoice_number: str) -> Optional[str]:
    """
    Get S3 URL for an existing invoice.
    
    Args:
        invoice_number: Invoice number
    
    Returns:
        str: S3 URL or None if not found
    """
    try:
        s3_client = boto3.client(
            's3',
            aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
            aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY'),
            region_name=S3_REGION
        )
        
        # List objects
        response = s3_client.list_objects_v2(
            Bucket=S3_BUCKET,
            Prefix=f"{S3_FOLDER}/",
        )
        
        if 'Contents' not in response:
            return None
        
        # Find matching file
        for obj in response['Contents']:
            if invoice_number in obj['Key']:
                return f"https://{S3_BUCKET}.s3.{S3_REGION}.amazonaws.com/{obj['Key']}"
        
        return None
    
    except Exception as e:
        logger.error(f"Error getting invoice URL: {e}", exc_info=True)
        return None

def create_s3_bucket_if_not_exists():
    """
    Create S3 bucket if it doesn't exist.
    Call this during application startup.
    """
    try:
        s3_client = boto3.client(
            's3',
            aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
            aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY'),
            region_name=S3_REGION
        )
        
        # Check if bucket exists
        try:
            s3_client.head_bucket(Bucket=S3_BUCKET)
            logger.info(f"S3 bucket {S3_BUCKET} already exists")
        except ClientError as e:
            error_code = e.response['Error']['Code']
            if error_code == '404':
                # Bucket doesn't exist, create it
                if S3_REGION == 'us-east-1':
                    s3_client.create_bucket(Bucket=S3_BUCKET)
                else:
                    s3_client.create_bucket(
                        Bucket=S3_BUCKET,
                        CreateBucketConfiguration={'LocationConstraint': S3_REGION}
                    )
                
                # Set bucket policy for public read
                bucket_policy = {
                    "Version": "2012-10-17",
                    "Statement": [
                        {
                            "Sid": "PublicReadGetObject",
                            "Effect": "Allow",
                            "Principal": "*",
                            "Action": "s3:GetObject",
                            "Resource": f"arn:aws:s3:::{S3_BUCKET}/{S3_FOLDER}/*"
                        }
                    ]
                }
                
                s3_client.put_bucket_policy(
                    Bucket=S3_BUCKET,
                    Policy=str(bucket_policy).replace("'", '"')
                )
                
                logger.info(f"S3 bucket {S3_BUCKET} created successfully")
            else:
                raise
    
    except Exception as e:
        logger.error(f"Error creating S3 bucket: {e}", exc_info=True)    