"""
AWS service clients initialization
"""
import boto3
from botocore.config import Config
from config import get_settings

import os
from dotenv import load_dotenv

load_dotenv()

settings = get_settings()

# Configure boto3 with retries
boto_config = Config(
    region_name=settings.AWS_REGION,
    retries={
        'max_attempts': 3,
        'mode': 'adaptive'
    }
)

# Initialize clients
def get_textract_client():
    return boto3.client('textract', config=boto_config)

def get_comprehend_client():
    return boto3.client('comprehend', config=boto_config)

def get_bedrock_client():
    bedrock_config = Config(
        region_name=settings.BEDROCK_AWS_REGION or settings.AWS_REGION,
        retries={
            'max_attempts': 3,
            'mode': 'adaptive'
        }
    )
    return boto3.client(
        'bedrock-runtime',
        aws_access_key_id=settings.BEDROCK_AWS_ACCESS_KEY_ID or settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.BEDROCK_AWS_SECRET_ACCESS_KEY or settings.AWS_SECRET_ACCESS_KEY,
        config=bedrock_config
    )

def get_translate_client():
    return boto3.client('translate', config=boto_config)

def get_s3_client():
    return boto3.client('s3', config=boto_config)

def get_sagemaker_client():
    return boto3.client('sagemaker-runtime', config=boto_config)

def get_dynamodb_resource():
    return boto3.resource('dynamodb', config=boto_config)

def get_s3_resource():
    return boto3.resource('s3', config=boto_config)


# Pre-initialized clients (lazy initialization)
_textract_client = None
_comprehend_client = None
_bedrock_client = None
_translate_client = None
_s3_client = None
_sagemaker_client = None


def textract() -> boto3.client:
    global _textract_client
    if _textract_client is None:
        _textract_client = get_textract_client()
    return _textract_client


def comprehend() -> boto3.client:
    global _comprehend_client
    if _comprehend_client is None:
        _comprehend_client = get_comprehend_client()
    return _comprehend_client


import os
import boto3
from dotenv import load_dotenv

load_dotenv()

from botocore.config import Config

def bedrock():
    if not os.getenv("AWS_BEARER_TOKEN_BEDROCK"):
        raise RuntimeError("AWS_BEARER_TOKEN_BEDROCK not loaded from .env")
    return boto3.client(
        "bedrock-runtime",
        region_name=os.getenv("BEDROCK_AWS_REGION") or "ap-southeast-2",
        config=Config(read_timeout=120, retries={"max_attempts": 3, "mode": "standard"}),
    )

def translate() -> boto3.client:
    global _translate_client
    if _translate_client is None:
        _translate_client = get_translate_client()
    return _translate_client


def s3() -> boto3.client:
    global _s3_client
    if _s3_client is None:
        _s3_client = get_s3_client()
    return _s3_client


def sagemaker() -> boto3.client:
    global _sagemaker_client
    if _sagemaker_client is None:
        _sagemaker_client = get_sagemaker_client()
    return _sagemaker_client