"""
Utility functions for text processing, validation, and formatting
"""
import re
from typing import Optional, Dict, Any


def clean_text(text: str) -> str:
    """Remove extra whitespace and special characters"""
    text = re.sub(r'\s+', ' ', text.strip())
    return re.sub(r'[\u200b\u200c\u200d]', '', text)  # Remove zero-width spaces

def is_valid_email(email: str) -> bool:
    """Validate email format"""
    email_regex = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(email_regex, email))

def is_valid_aadhaar(aadhaar: str) -> bool:
    """Validate Aadhaar number format"""
    aadhaar_pattern = r'^\d{12}$'
    return bool(re.match(aadhaar_pattern, aadhaar))

def extract_phone_number(text: str) -> Optional[str]:
    """Extract Indian phone numbers from text"""
    phone_pattern = r'(?:\+91\s*|0)?[6-9]\d{9}'
    matches = re.findall(phone_pattern, text)
    return matches[0] if matches else None

def validate_indian_postal_code(postal_code: str) -> bool:
    """Validate Indian postal code format (6 digits)"""
    return bool(re.match(r'^\d{6}$', postal_code))

def extract_aadhaar(text: str) -> Optional[str]:
    """Extract Aadhaar number from text"""
    pattern = r'\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b'
    matches = re.findall(pattern, text)
    return pattern if matches else None