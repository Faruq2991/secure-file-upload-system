import boto3
import hashlib
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Callable
from datetime import datetime, timezone, timedelta
from enum import Enum
import asyncio
import json

from ..security.user_manager import UserSession
from ..security.rbac_s3_client import RBACEnabledS3Client
from ..security.file_validator import FileValidator
from ..config.settings import settings


class UploadStatus(Enum):
    INITIATED = "initiated"
    UPLOADING = "uploading"
    PAUSED = "paused"
    COMPLETING = "completing"
    COMPLETED = "completed"
    FAILED = "failed"
    ABORTED = "aborted"

@dataclass
class UploadPart:
    part_number: int
    start_byte: int
    end_byte: int
    size: int
    etag: Optional[str] = None
    uploaded: bool = False
    attempts: int = 0
    last_attempt: Optional[datetime] = None
    error_message: Optional[str] = None

@dataclass
class UploadSession:
    upload_id: str
    aws_upload_id: str
    user_session: UserSession
    bucket_name: str
    key: str
    file_path: str
    file_size: int
    content_type: str
    parts: List[UploadPart] = field(default_factory=list)
    status: UploadStatus = UploadStatus.INITIATED
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    
    # Configuration
    part_size: int = settings.DEFAULT_PART_SIZE
    max_concurrency: int = 10
    max_retries: int = 3
    
    def update_status(self, status: UploadStatus, error_message: str = None):
        """Update upload status with timestamp"""
        self.status = status
        self.updated_at = datetime.now(timezone.utc)
        if error_message:
            self.error_message = error_message
        if status == UploadStatus.COMPLETED:
            self.completed_at = datetime.now(timezone.utc)
    
    def get_progress(self) -> float:
        """Calculate upload progress percentage"""
        if not self.parts:
            return 0.0
        
        uploaded_parts = sum(1 for part in self.parts if part.uploaded)
        return (uploaded_parts / len(self.parts)) * 100.0
    
    def get_uploaded_bytes(self) -> int:
        """Calculate total uploaded bytes"""
        return sum(part.size for part in self.parts if part.uploaded)
    
    def is_complete(self) -> bool:
        """Check if all parts are uploaded"""
        return all(part.uploaded for part in self.parts)

    def _send_sns_notification(self, upload_session: UploadSession, status: str, message: str):
        """Send notification to SNS topic."""
        if not settings.SNS_TOPIC_ARN:
            return

        try:
            sns_client = boto3.client('sns', endpoint_url=settings.LOCALSTACK_ENDPOINT if settings.USE_LOCALSTACK else None)
            notification = {
                'upload_id': upload_session.upload_id,
                'file_key': upload_session.key,
                'bucket_name': upload_session.bucket_name,
                'status': status,
                'message': message,
                'user_id': upload_session.user_session.user_id,
                'timestamp': datetime.now(timezone.utc).isoformat()
            }
            sns_client.publish(
                TopicArn=settings.SNS_TOPIC_ARN,
                Message=json.dumps(notification),
                Subject=f"Upload Status: {status}"
            )
            print(f"✉️  SNS notification sent for upload {upload_session.upload_id}")
        except Exception as e:
            print(f"❌ Failed to send SNS notification: {e}")

class MultipartUploadManager:
    """
    Secure multipart upload manager with RBAC integration
    """
    
    def __init__(self, use_localstack: bool = True):
        self.rbac_s3_client = RBACEnabledS3Client(use_localstack)
        self.file_validator = FileValidator(
            max_file_size=settings.MAX_FILE_SIZE,
            allowed_types=settings.ALLOWED_FILE_TYPES
        )
        
        
        # Active upload sessions
        self.upload_sessions: Dict[str, UploadSession] = {}
        
        # Thread pool for concurrent uploads
        self.executor = ThreadPoolExecutor(max_workers=50)  # Adjust based on needs
        
        # Cleanup thread
        self._cleanup_thread = None
        self._shutdown_event = threading.Event()
    
    def initiate_upload(self, user_session: UserSession, file_path: str, 
                       bucket_name: str, key: str, 
                       metadata: Dict[str, Any] = None) -> str:
        """
        Initiate a secure multipart upload
        """
        try:
            # Validate file
            print(f"🔍 Validating file: {file_path}")
            validation_result = self.file_validator.validate_file(file_path)
            
            if not validation_result['valid']:
                raise ValueError(f"File validation failed: {', '.join(validation_result['errors'])}")
            
            # Check permissions
            if not self.rbac_s3_client.check_s3_permission(
                user_session, 's3:CreateMultipartUpload', bucket_name, key
            ):
                raise PermissionError(f"User not authorized for multipart upload to {bucket_name}/{key}")
            
            # Generate upload session ID
            upload_id = str(uuid.uuid4())
            
            # Get file info
            import os
            file_size = os.path.getsize(file_path)
            content_type = validation_result['content_type']
            
            # Calculate optimal part size
            part_size = self._calculate_optimal_part_size(file_size)
            
            # Create upload parts
            parts = self._create_upload_parts(file_size, part_size)
            
            # Prepare metadata
            upload_metadata = {
                'user-id': user_session.user_id,
                'upload-id': upload_id,
                'file-size': str(file_size),
                'part-count': str(len(parts)),
                'content-hash': validation_result.get('file_hash', ''),
                'upload-timestamp': datetime.now(timezone.utc).isoformat()
            }
            
            if metadata:
                upload_metadata.update(metadata)
            
            # Create AWS multipart upload
            aws_response = self.rbac_s3_client.create_multipart_upload(
                session=user_session,
                bucket=bucket_name,
                key=key,
                ContentType=content_type,
                Metadata=upload_metadata,
                ServerSideEncryption='aws:kms',
                SSEKMSKeyId=settings.KMS_KEY_ID
            )
            
            aws_upload_id = aws_response['UploadId']
            
            # Create upload session
            upload_session = UploadSession(
                upload_id=upload_id,
                aws_upload_id=aws_upload_id,
                user_session=user_session,
                bucket_name=bucket_name,
                key=key,
                file_path=file_path,
                file_size=file_size,
                content_type=content_type,
                parts=parts,
                part_size=part_size,
                metadata=upload_metadata
            )
            
            # Store session
            self.upload_sessions[upload_id] = upload_session
            
            print(f"✅ Initiated multipart upload: {upload_id}")
            print(f"   📁 File: {file_path} ({file_size:,} bytes)")
            print(f"   🧩 Parts: {len(parts)} x {part_size:,} bytes")
            print(f"   🔗 AWS Upload ID: {aws_upload_id}")
            
            return upload_id
            
        except Exception as e:
            print(f"❌ Failed to initiate upload: {e}")
            raise
    
    def upload_file(self, upload_id: str) -> bool:
        """
        Start uploading file parts concurrently
        """
        upload_session = self.upload_sessions.get(upload_id)
        if not upload_session:
            raise ValueError(f"Upload session not found: {upload_id}")
        
        try:
            upload_session.update_status(UploadStatus.UPLOADING)
            
            print(f"🚀 Starting concurrent upload: {upload_id}")
            print(f"   📊 Concurrency: {upload_session.max_concurrency}")
            
            # Submit part upload tasks
            future_to_part = {}
            
            with ThreadPoolExecutor(max_workers=upload_session.max_concurrency) as executor:
                for part in upload_session.parts:
                    if not part.uploaded:  # Skip already uploaded parts (for resume)
                        future = executor.submit(
                            self._upload_part_with_retry,
                            upload_session,
                            part
                        )
                        future_to_part[future] = part
                
                # Process completed uploads
                completed_parts = []
                failed_parts = []
                
                for future in as_completed(future_to_part):
                    part = future_to_part[future]
                    
                    try:
                        success = future.result()
                        if success:
                            completed_parts.append(part)
                            
                            
                        else:
                            failed_parts.append(part)
                            
                    except Exception as e:
                        print(f"❌ Part {part.part_number} failed: {e}")
                        part.error_message = str(e)
                        failed_parts.append(part)
            
            # Check results
            if failed_parts:
                error_message = f"Failed to upload {len(failed_parts)} parts"
                upload_session.update_status(
                    UploadStatus.FAILED, 
                    error_message
                )
                self._send_sns_notification(upload_session, 'FAILED', error_message)
                return False
            
            # Complete multipart upload
            return self._complete_upload(upload_session)
            
        except Exception as e:
            upload_session.update_status(UploadStatus.FAILED, str(e))
            print(f"❌ Upload failed: {e}")
            return False
    
    def _upload_part_with_retry(self, upload_session: UploadSession, 
                               part: UploadPart) -> bool:
        """
        Upload a single part with retry logic
        """
        max_retries = upload_session.max_retries
        
        for attempt in range(max_retries):
            try:
                part.attempts += 1
                part.last_attempt = datetime.now(timezone.utc)
                
                # Read part data
                with open(upload_session.file_path, 'rb') as f:
                    f.seek(part.start_byte)
                    data = f.read(part.size)
                
                # Upload part
                response = self.rbac_s3_client.upload_part(
                    session=upload_session.user_session,
                    bucket=upload_session.bucket_name,
                    key=upload_session.key,
                    upload_id=upload_session.aws_upload_id,
                    part_number=part.part_number,
                    body=data
                )
                
                # Update part status
                part.etag = response['ETag']
                part.uploaded = True
                part.error_message = None
                
                print(f"✅ Part {part.part_number} uploaded ({part.size:,} bytes)")
                return True
                
            except Exception as e:
                part.error_message = str(e)
                
                if attempt == max_retries - 1:
                    print(f"❌ Part {part.part_number} failed after {max_retries} attempts: {e}")
                    return False
                
                # Exponential backoff
                wait_time = (2 ** attempt) + (threading.current_thread().ident % 1000) / 1000
                print(f"⚠️  Part {part.part_number} attempt {attempt + 1} failed, retrying in {wait_time:.2f}s: {e}")
                time.sleep(wait_time)
        
        return False
    
    def _complete_upload(self, upload_session: UploadSession) -> bool:
        """
        Complete the multipart upload
        """
        try:
            upload_session.update_status(UploadStatus.COMPLETING)
            
            # Prepare parts list for completion
            parts_list = []
            for part in upload_session.parts:
                if part.uploaded:
                    parts_list.append({
                        'ETag': part.etag,
                        'PartNumber': part.part_number
                    })
            
            # Sort by part number
            parts_list.sort(key=lambda x: x['PartNumber'])
            
            print(f"🔗 Completing multipart upload: {upload_session.upload_id}")
            
            # Complete upload
            response = self.rbac_s3_client.complete_multipart_upload(
                session=upload_session.user_session,
                bucket=upload_session.bucket_name,
                key=upload_session.key,
                upload_id=upload_session.aws_upload_id,
                parts=parts_list
            )
            
            upload_session.update_status(UploadStatus.COMPLETED)
            
            self._send_sns_notification(upload_session, 'COMPLETED', 'Upload completed successfully')
            
            print(f"🎉 Upload completed successfully: {upload_session.upload_id}")
            print(f"   📁 Location: {response.get('Location', 'N/A')}")
            print(f"   📊 Total size: {upload_session.file_size:,} bytes")
            print(f"   ⏱️  Duration: {upload_session.updated_at - upload_session.created_at}")
            
            return True
            
        except Exception as e:
            upload_session.update_status(UploadStatus.FAILED, f"Completion failed: {e}")
            self._send_sns_notification(upload_session, 'FAILED', f"Completion failed: {e}")
            print(f"❌ Failed to complete upload: {e}")
            return False
    
    def pause_upload(self, upload_id: str) -> bool:
        """
        Pause an ongoing upload
        """
        upload_session = self.upload_sessions.get(upload_id)
        if not upload_session:
            return False
        
        if upload_session.status == UploadStatus.UPLOADING:
            upload_session.update_status(UploadStatus.PAUSED)
            print(f"⏸️  Upload paused: {upload_id}")
            return True
        
        return False
    
    def resume_upload(self, upload_id: str) -> bool:
        """
        Resume a paused upload
        """
        upload_session = self.upload_sessions.get(upload_id)
        if not upload_session:
            return False
        
        if upload_session.status == UploadStatus.PAUSED:
            return self.upload_file(upload_id)
        
        return False
    
    def abort_upload(self, upload_id: str) -> bool:
        """
        Abort an upload and clean up resources
        """
        upload_session = self.upload_sessions.get(upload_id)
        if not upload_session:
            return False
        
        try:
            # Abort AWS multipart upload
            success = self.rbac_s3_client.abort_multipart_upload(
                session=upload_session.user_session,
                bucket=upload_session.bucket_name,
                key=upload_session.key,
                upload_id=upload_session.aws_upload_id
            )
            
            upload_session.update_status(UploadStatus.ABORTED)
            self._send_sns_notification(upload_session, 'ABORTED', 'Upload aborted by user')
            
            print(f"🛑 Upload aborted: {upload_id}")
            return success
            
        except Exception as e:
            print(f"❌ Failed to abort upload: {e}")
            return False
    
    def get_upload_status(self, upload_id: str) -> Optional[Dict[str, Any]]:
        """
        Get detailed upload status
        """
        upload_session = self.upload_sessions.get(upload_id)
        if not upload_session:
            return None
        
        return {
            'upload_id': upload_session.upload_id,
            'aws_upload_id': upload_session.aws_upload_id,
            'status': upload_session.status.value,
            'progress': upload_session.get_progress(),
            'uploaded_bytes': upload_session.get_uploaded_bytes(),
            'total_bytes': upload_session.file_size,
            'parts_total': len(upload_session.parts),
            'parts_completed': sum(1 for p in upload_session.parts if p.uploaded),
            'parts_failed': sum(1 for p in upload_session.parts if p.error_message),
            'created_at': upload_session.created_at.isoformat(),
            'updated_at': upload_session.updated_at.isoformat(),
            'completed_at': upload_session.completed_at.isoformat() if upload_session.completed_at else None,
            'error_message': upload_session.error_message,
            'bucket_name': upload_session.bucket_name,
            'key': upload_session.key,
            'file_size': upload_session.file_size,
            'content_type': upload_session.content_type
        }
    
    def list_uploads(self, user_session: UserSession = None, 
                    status_filter: UploadStatus = None) -> List[Dict[str, Any]]:
        """
        List uploads, optionally filtered by user and status
        """
        uploads = []
        
        for upload_session in self.upload_sessions.values():
            # Filter by user if specified
            if user_session and upload_session.user_session.user_id != user_session.user_id:
                # Allow admins to see all uploads
                if user_session.role.value != 'admin':
                    continue
            
            # Filter by status if specified
            if status_filter and upload_session.status != status_filter:
                continue
            
            uploads.append(self.get_upload_status(upload_session.upload_id))
        
        return uploads
    
    def _calculate_optimal_part_size(self, file_size: int) -> int:
        """
        Calculate optimal part size based on file size
        """
        min_part_size = settings.MIN_PART_SIZE  # 5MB
        max_part_size = settings.MAX_PART_SIZE  # 100MB
        max_parts = settings.MAX_PARTS  # 10,000
        
        # Calculate part size to stay under max parts limit
        optimal_size = max(min_part_size, file_size // max_parts)
        
        # Cap at max part size
        return min(optimal_size, max_part_size)
    
    def _create_upload_parts(self, file_size: int, part_size: int) -> List[UploadPart]:
        """
        Create list of upload parts
        """
        parts = []
        part_number = 1
        start_byte = 0
        
        while start_byte < file_size:
            end_byte = min(start_byte + part_size - 1, file_size - 1)
            size = end_byte - start_byte + 1
            
            part = UploadPart(
                part_number=part_number,
                start_byte=start_byte,
                end_byte=end_byte,
                size=size
            )
            
            parts.append(part)
            start_byte = end_byte + 1
            part_number += 1
        
        return parts
    
    def cleanup_completed_uploads(self, older_than_hours: int = 24) -> int:
        """
        Clean up completed uploads older than specified hours
        """
        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=older_than_hours)
        cleaned_count = 0
        
        upload_ids_to_remove = []
        
        for upload_id, upload_session in self.upload_sessions.items():
            if (upload_session.status in [UploadStatus.COMPLETED, UploadStatus.FAILED, UploadStatus.ABORTED] and
                upload_session.updated_at < cutoff_time):
                upload_ids_to_remove.append(upload_id)
        
        for upload_id in upload_ids_to_remove:
            del self.upload_sessions[upload_id]
            cleaned_count += 1
        
        if cleaned_count > 0:
            print(f"🧹 Cleaned up {cleaned_count} old upload sessions")
        
        return cleaned_count
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get upload statistics
        """
        total_uploads = len(self.upload_sessions)
        status_counts = {}
        
        for upload_session in self.upload_sessions.values():
            status = upload_session.status.value
            status_counts[status] = status_counts.get(status, 0) + 1
        
        return {
            'total_uploads': total_uploads,
            'status_distribution': status_counts,
            'active_uploads': status_counts.get('uploading', 0),
            'completed_uploads': status_counts.get('completed', 0),
            'failed_uploads': status_counts.get('failed', 0)
        }
    
    def shutdown(self):
        """
        Shutdown the upload manager gracefully
        """
        print("🛑 Shutting down multipart upload manager...")
        
        # Signal cleanup thread to stop
        self._shutdown_event.set()
        
        # Shutdown thread pool
        self.executor.shutdown(wait=True)
        
        print("✅ Upload manager shutdown complete")