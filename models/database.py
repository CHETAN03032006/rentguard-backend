"""
DynamoDB database operations
"""
import boto3
from boto3.dynamodb.conditions import Key, Attr
from botocore.exceptions import ClientError
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
import uuid
import json
import logging

from config import get_settings
from models.schemas import DocumentRecord, AnalysisRecord

logger = logging.getLogger(__name__)
settings = get_settings()


from decimal import Decimal

def _to_decimal(obj: Any) -> Any:
    if isinstance(obj, float):
        return Decimal(str(obj))
    if isinstance(obj, dict):
        return {k: _to_decimal(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_to_decimal(v) for v in obj]
    return obj





class DatabaseManager:
    _docs_cache: Dict[str, Dict[str, Any]] = {}
    _analysis_cache: Dict[str, Dict[str, Any]] = {}

    def __init__(self):
    
        self.dynamodb = boto3.resource(
            'dynamodb',
            region_name=settings.AWS_REGION,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY
        )
        self.agreements_table = self.dynamodb.Table(settings.DYNAMODB_TABLE_AGREEMENTS)
        self.analysis_table = self.dynamodb.Table(settings.DYNAMODB_TABLE_ANALYSIS)
        self.benchmarks_table = self.dynamodb.Table(settings.DYNAMODB_TABLE_BENCHMARKS)
    
    # ============ Document Operations ============
    
    async def create_document(self, document: DocumentRecord) -> bool:
        """Store document record"""
        try:
            item = document.model_dump()
            # Convert datetime to ISO string
            item['upload_time'] = item['upload_time'].isoformat()
            if item.get('expires_at'):
                item['expires_at'] = item['expires_at'].isoformat()

            self.__class__._docs_cache[document.document_id] = item.copy()
            self.agreements_table.put_item(Item=_to_decimal(item))
            logger.info(f"Document stored: {document.document_id}")
            return True
        except ClientError as e:
            logger.error(f"Error storing document: {e}")
            return False

    async def get_document(self, document_id: str) -> Optional[DocumentRecord]:
        """Retrieve document record"""
        try:
            cached = self.__class__._docs_cache.get(document_id)
            if cached:
                item = cached.copy()
            else:
                response = self.agreements_table.get_item(
                    Key={'document_id': document_id},
                    ConsistentRead=True
                )
                item = response.get('Item')

            if item:
                item['upload_time'] = datetime.fromisoformat(item['upload_time'])
                if item.get('expires_at'):
                    item['expires_at'] = datetime.fromisoformat(item['expires_at'])
                return DocumentRecord(**item)
            return None
        except ClientError as e:
            logger.error(f"Error retrieving document: {e}")
            return None
    
    async def update_document(self, document_id: str, updates: Dict[str, Any]) -> bool:
        """Update document record"""
        try:
            update_expr = "SET "
            expr_values = {}
            expr_names = {}
            
            for key, value in updates.items():
                update_expr += f" #{key} = :{key}, "
                expr_values[f":{key}"] = value
                expr_names[f"#{key}"] = key
            
            update_expr = update_expr.rstrip(", ")
            self.agreements_table.update_item(
                Key={'document_id': document_id},
                UpdateExpression=update_expr,
                ExpressionAttributeValues=expr_values,
                ExpressionAttributeNames=expr_names
            )
            if document_id in self.__class__._docs_cache:
                self.__class__._docs_cache[document_id].update(updates)
            return True
        
        except ClientError as e:
            logger.error(f"Error updating document: {e}")
            return False
    
    async def delete_document(self, document_id: str) -> bool:
        """Delete document record"""
        try:
            self.agreements_table.delete_item(Key={'document_id': document_id})
            return True
        except ClientError as e:
            logger.error(f"Error deleting document: {e}")
            return False
    
    # ============ Analysis Operations ============
    
    async def create_analysis(self, analysis: AnalysisRecord) -> bool:
        """Store analysis record"""
        try:
            item = analysis.model_dump()
            item['created_at'] = item['created_at'].isoformat()
            if item.get('expires_at'):
                item['expires_at'] = item['expires_at'].isoformat()

            self.__class__._analysis_cache[analysis.document_id] = item.copy()
            self.__class__._analysis_cache[analysis.analysis_id] = item.copy()
            self.analysis_table.put_item(Item=_to_decimal(item))
            logger.info(f"Analysis stored: {analysis.analysis_id}")
            return True
        except ClientError as e:
            logger.error(f"Error storing analysis: {e}")
            return False

    async def get_analysis(self, document_id: str) -> Optional[AnalysisRecord]:
        """Retrieve analysis by document_id (using GSI)"""
        try:
            cached = self.__class__._analysis_cache.get(document_id)
            if cached:
                item = cached.copy()
                item['created_at'] = datetime.fromisoformat(item['created_at'])
                if item.get('expires_at'):
                    item['expires_at'] = datetime.fromisoformat(item['expires_at'])
                return AnalysisRecord(**item)

            response = self.analysis_table.query(
                IndexName='document_id-index',
                KeyConditionExpression=Key('document_id').eq(document_id),
                ScanIndexForward=False,
                Limit=1
            )
            items = response.get('Items', [])
            if items:
                item = items[0]
                item['created_at'] = datetime.fromisoformat(item['created_at'])
                if item.get('expires_at'):
                    item['expires_at'] = datetime.fromisoformat(item['expires_at'])
                return AnalysisRecord(**item)
            return None
        except ClientError as e:
            logger.error(f"Error retrieving analysis: {e}")
            return None

    async def get_analysis_by_id(self, analysis_id: str) -> Optional[AnalysisRecord]:
        """Retrieve analysis by analysis_id"""
        try:
            cached = self.__class__._analysis_cache.get(analysis_id)
            if cached:
                item = cached.copy()
            else:
                response = self.analysis_table.get_item(Key={'analysis_id': analysis_id})
                item = response.get('Item')

            if item:
                item['created_at'] = datetime.fromisoformat(item['created_at'])
                if item.get('expires_at'):
                    item['expires_at'] = datetime.fromisoformat(item['expires_at'])
                return AnalysisRecord(**item)
            return None
        except ClientError as e:
            logger.error(f"Error retrieving analysis by ID: {e}")
            return None
    
    # ============ Benchmark Operations ============
    
    async def get_benchmarks(self, state: str, city: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retrieve benchmarks for state/city"""
        try:
            if city:
                response = self.benchmarks_table.get_item(
                    Key={'state': state.lower(), 'city': city.lower()}
                )
                item = response.get('Item')
                return [item] if item else []
            else:
                response = self.benchmarks_table.query(
                    KeyConditionExpression=Key('state').eq(state.lower())
                )
                return response.get('Items', [])
        except ClientError as e:
            logger.error(f"Error retrieving benchmarks: {e}")
            return []
    
    async def create_benchmark(self, benchmark: Dict[str, Any]) -> bool:
        """Store benchmark data"""
        try:
            self.benchmarks_table.put_item(Item=benchmark)
            return True
        except ClientError as e:
            logger.error(f"Error storing benchmark: {e}")
            return False
    
    # ============ Cleanup Operations ============
    
    async def cleanup_expired(self) -> int:
        """Delete expired documents and analyses"""
        deleted = 0
        try:
            # This would use a TTL attribute in production
            # For now, manual cleanup
            cutoff = datetime.utcnow() - timedelta(days=settings.AUTO_DELETE_DAYS)
            # Implementation depends on TTL setup
            return deleted
        except Exception as e:
            logger.error(f"Error during cleanup: {e}")
            return deleted


# Singleton instance
db_manager = DatabaseManager()