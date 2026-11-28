"""
Configuration management for Rental Agreement Scanner
"""
import os
from typing import Optional
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # App settings
    APP_NAME: str = "Rental Agreement Red-Flag Scanner"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    
    # AWS Settings
    AWS_REGION: str = os.getenv("AWS_REGION", "ap-south-1")
    AWS_ACCESS_KEY_ID: Optional[str] = os.getenv("AWS_ACCESS_KEY_ID")
    AWS_SECRET_ACCESS_KEY: Optional[str] = os.getenv("AWS_SECRET_ACCESS_KEY")
    
    # S3 Settings
    S3_BUCKET_NAME: str = os.getenv("S3_BUCKET_NAME", "rental-scanner-documents")
    S3_DOCUMENTS_PREFIX: str = "documents/"
    S3_EXPORTS_PREFIX: str = "exports/"
    S3_PRESIGNED_URL_EXPIRY: int = 3600  # 1 hour
    
    # DynamoDB Settings
    DYNAMODB_TABLE_AGREEMENTS: str = os.getenv("DYNAMODB_TABLE_AGREEMENTS", "rental-agreements")
    DYNAMODB_TABLE_ANALYSIS: str = os.getenv("DYNAMODB_TABLE_ANALYSIS", "rental-analysis")
    DYNAMODB_TABLE_BENCHMARKS: str = os.getenv("DYNAMODB_TABLE_BENCHMARKS", "rental-benchmarks")
    
    # Textract Settings
    TEXTRACT_MAX_PAGES: int = 10
    TEXTRACT_FEATURE_TYPES: list = ["FORMS", "TABLES"]
    
    # Comprehend Settings
    COMPREHEND_LANGUAGE_CODE: str = "en"

   
    
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    GROQ_MODEL_ID: str = os.getenv("GROQ_MODEL_ID", "openai/gpt-oss-120b")
    COMPREHEND_PII_ENTITY_TYPES: list = [
        "NAME", "ADDRESS", "PHONE", "EMAIL", 
        "CREDIT_DEBIT_NUMBER", "CREDIT_DEBIT_CVV",
        "CREDIT_DEBIT_EXPIRY", "BANK_ACCOUNT_NUMBER",
        "BANK_ROUTING", "IP_ADDRESS", "MAC_ADDRESS",
        "PASSWORD", "USERNAME", "LICENSE_PLATE",
        "VEHICLE_IDENTIFICATION_NUMBER", "DATE_TIME",
        "AGE", "URL"
    ]
    
    # Bedrock Settings
    BEDROCK_MODEL_ID: str = os.getenv("BEDROCK_MODEL_ID", "global.anthropic.claude-sonnet-4-6")
    BEDROCK_MAX_TOKENS: int = 8192
    BEDROCK_TEMPERATURE: float = 0.1

    BEDROCK_AWS_ACCESS_KEY_ID: str | None = None
    BEDROCK_AWS_SECRET_ACCESS_KEY: str | None = None
    BEDROCK_AWS_REGION: str = "ap-southeast-2"
    
    # Translate Settings
    SUPPORTED_LANGUAGES: dict = {
        "en": "English",
        "hi": "Hindi",
        "mr": "Marathi",
        "kn": "Kannada",
        "te": "Telugu",
        "ta": "Tamil",
        "gu": "Gujarati",
        "bn": "Bengali"
    }
    
    # SageMaker Settings
    SAGEMAKER_ENDPOINT_NAME: Optional[str] = os.getenv("SAGEMAKER_ENDPOINT_NAME")
    
    # Security
    SECRET_KEY: str = os.getenv("SECRET_KEY", "your-secret-key-change-in-production")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    
    # File Processing
    MAX_FILE_SIZE: int = 50 * 1024 * 1024  # 50MB
    ALLOWED_EXTENSIONS: set = {".pdf", ".jpg", ".jpeg", ".png", ".tiff", ".tif", ".docx"}
    
    # Auto-delete
    AUTO_DELETE_DAYS: int = 7
    
    # CORS
    CORS_ORIGINS: list = ["*"]
    
    class Config:
        env_file = ".env"
        extra = "ignore"

@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()