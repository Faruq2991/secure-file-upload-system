import boto3
from typing import Optional, Dict, Any
from botocore.config import Config
from botocore.exceptions import ClientError

from .user_manager import UserSession, UserRole
from .iam_manager import IAMManager

class RBACEnabledS3Client:
    """
    S3 Client with Role-Based Access Control
    """
    
    def __init__(self, use_localstack: bool = True, endpoint_url: str = None):
        self.use_localstack = use_localstack
        self.endpoint_url = endpoint_url or 'http://localhost:4566'
        self.iam_manager = IAMManager(use_localstack, endpoint_url)
        
        # Default admin client
        self.default_s3_client = self._create_default_client()
        
        # Cache for role-based clients
        self._role_clients: Dict[str, boto3.client] = {}
    
    def _create_default_client(self):
        """Create default S3 client with admin permissions"""
        config = Config(
            region_name='us-east-1',
            signature_version='s3v4',
            s3={'addressing_style': 'path'},
            retries={'max_attempts': 3, 'mode': 'adaptive'}
        )
        
        if self.use_localstack:
            return boto3.client(
                's3',
                endpoint_url=self.endpoint_url,
                aws_access_key_id='test',
                aws_secret_access_key='test',
                config=config
            )
        else:
            return boto3.client('s3', config=config)
    
    def get_client_for_session(self, session: UserSession) -> boto3.client:
        """
        Get S3 client configured for user's role
        """
        # For LocalStack, we'll use the default client with permission checking
        # In production AWS, you would assume the role and create a new client
        
        if session.aws_credentials:
            # Use temporary credentials from assumed role
            config = Config(
                region_name='us-east-1',
                signature_version='s3v4',
                s3={'addressing_style': 'path'},
                retries={'max_attempts': 3, 'mode': 'adaptive'}
            )
            
            if self.use_localstack:
                return boto3.client(
                    's3',
                    endpoint_url=self.endpoint_url,
                    aws_access_key_id=session.aws_credentials['access_key_id'],
                    aws_secret_access_key=session.aws_credentials['secret_access_key'],
                    aws_session_token=session.aws_credentials.get('session_token'),
                    config=config
                )
            else:
                return boto3.client(
                    's3',
                    aws_access_key_id=session.aws_credentials['access_key_id'],
                    aws_secret_access_key=session.aws_credentials['secret_access_key'],
                    aws_session_token=session.aws_credentials.get('session_token'),
                    config=config
                )
        
        # For development/LocalStack, return default client
        # Permission checking will be done at the application level
        return self.default_s3_client
    
    def assume_role_for_session(self, session: UserSession) -> bool:
        """
        Assume appropriate IAM role for session
        """
        try:
            role_name = f"SecureUpload{session.role.value.title()}Role"
            account_id = '000000000000'  # LocalStack default
            role_arn = f"arn:aws:iam::{account_id}:role/{role_name}"
            
            # Assume role
            credentials = self.iam_manager.assume_role(
                role_arn=role_arn,
                session_name=f"{session.user_id}-session",
                external_id=f"secure-upload-{session.role.value}",
                duration=3600
            )
            
            if credentials:
                session.aws_credentials = credentials
                print(f"✅ Assumed role for user: {session.user_id} ({session.role.value})")
                return True
            else:
                print(f"❌ Failed to assume role for user: {session.user_id}")
                return False
                
        except Exception as e:
            print(f"❌ Error assuming role for session: {e}")
            return False
    
    def check_s3_permission(self, session: UserSession, action: str, 
                           bucket: str, key: str = None) -> bool:
        """
        Check if session has permission for S3 action
        """
        print(f"DEBUG: Checking permission for user {session.user_id} with role {session.role} for action {action} on bucket {bucket}")
        # Map S3 actions to resource paths
        resource = f"arn:aws:s3:::{bucket}"
        if key:
            resource = f"arn:aws:s3:::{bucket}/{key}"
        
        # Check based on role
        role = session.role
        
        if role == UserRole.ADMIN:
            print("DEBUG: User is ADMIN, returning True")
            return True  # Admin can do everything
        
        elif role == UserRole.UPLOADER:
            allowed_actions = [
                's3:PutObject', 's3:GetObject', 's3:DeleteObject',
                's3:CreateMultipartUpload', 's3:CompleteMultipartUpload',
                's3:AbortMultipartUpload', 's3:ListMultipartUploadParts'
            ]
            
            if action not in allowed_actions:
                print(f"DEBUG: Uploader action {action} not in allowed_actions, returning False")
                return False
            
            # Check path restrictions
            if key:
                allowed_prefixes = ['uploads/', 'user-uploads/']
                if not any(key.startswith(prefix) for prefix in allowed_prefixes):
                    print(f"DEBUG: Uploader key {key} does not have allowed prefix, returning False")
                    return False
            
            print("DEBUG: Uploader check passed, returning True")
            return True
        
        elif role == UserRole.VIEWER:
            allowed_actions = ['s3:GetObject', 's3:ListBucket']
            
            if action not in allowed_actions:
                print(f"DEBUG: Viewer action {action} not in allowed_actions, returning False")
                return False
            
            # Check path restrictions for viewers
            if key:
                allowed_prefixes = ['uploads/', 'shared/']
                if not any(key.startswith(prefix) for prefix in allowed_prefixes):
                    print(f"DEBUG: Viewer key {key} does not have allowed prefix, returning False")
                    return False
            
            print("DEBUG: Viewer check passed, returning True")
            return True
        
        print("DEBUG: No role matched, returning False")
        return False
    
    def upload_object(self, session: UserSession, bucket: str, key: str, 
                     body: bytes, **kwargs) -> Dict[str, Any]:
        """
        Upload object with permission checking
        """
        # Check permissions
        if not self.check_s3_permission(session, 's3:PutObject', bucket, key):
            raise PermissionError(f"User {session.user_id} not authorized to upload to {bucket}/{key}")
        
        try:
            client = self.get_client_for_session(session)
            
            response = client.put_object(
                Bucket=bucket,
                Key=key,
                Body=body,
                **kwargs
            )
            
            print(f"✅ Upload successful: {bucket}/{key} by user {session.user_id}")
            return response
            
        except Exception as e:
            print(f"❌ Upload failed: {e}")
            raise
    
    def download_object(self, session: UserSession, bucket: str, key: str) -> bytes:
        """
        Download object with permission checking
        """
        # Check permissions
        if not self.check_s3_permission(session, 's3:GetObject', bucket, key):
            raise PermissionError(f"User {session.user_id} not authorized to download {bucket}/{key}")
        
        try:
            client = self.get_client_for_session(session)
            
            response = client.get_object(Bucket=bucket, Key=key)
            data = response['Body'].read()
            
            print(f"✅ Download successful: {bucket}/{key} by user {session.user_id}")
            return data
            
        except Exception as e:
            print(f"❌ Download failed: {e}")
            raise
    
    def delete_object(self, session: UserSession, bucket: str, key: str) -> bool:
        """
        Delete object with permission checking
        """
        # Check permissions
        if not self.check_s3_permission(session, 's3:DeleteObject', bucket, key):
            raise PermissionError(f"User {session.user_id} not authorized to delete {bucket}/{key}")
        
        try:
            client = self.get_client_for_session(session)
            
            client.delete_object(Bucket=bucket, Key=key)
            
            print(f"✅ Delete successful: {bucket}/{key} by user {session.user_id}")
            return True
            
        except Exception as e:
            print(f"❌ Delete failed: {e}")
            return False
    
    def list_objects(self, session: UserSession, bucket: str, prefix: str = '') -> list:
        """
        List objects with permission checking
        """
        # Check permissions
        if not self.check_s3_permission(session, 's3:ListBucket', bucket):
            raise PermissionError(f"User {session.user_id} not authorized to list {bucket}")
        
        try:
            client = self.get_client_for_session(session)
            
            # Apply role-based prefix restrictions
            role = session.role
            if role == UserRole.VIEWER:
                allowed_prefixes = ['uploads/', 'shared/']
                if not any(prefix.startswith(p) for p in allowed_prefixes):
                    # If requesting a prefix not in allowed list, restrict to allowed prefixes
                    if not prefix:
                        prefix = 'uploads/'
            elif role == UserRole.UPLOADER:
                allowed_prefixes = ['uploads/', 'user-uploads/']
                if not any(prefix.startswith(p) for p in allowed_prefixes):
                    if not prefix:
                        prefix = 'uploads/'
            
            response = client.list_objects_v2(Bucket=bucket, Prefix=prefix)
            objects = response.get('Contents', [])
            
            print(f"✅ List successful: {bucket} (prefix: {prefix}) by user {session.user_id}")
            return objects
            
        except Exception as e:
            print(f"❌ List failed: {e}")
            raise
    
    def create_multipart_upload(self, session: UserSession, bucket: str, key: str, 
                               **kwargs) -> Dict[str, Any]:
        """
        Create multipart upload with permission checking
        """
        # Check permissions
        if not self.check_s3_permission(session, 's3:CreateMultipartUpload', bucket, key):
            raise PermissionError(f"User {session.user_id} not authorized for multipart upload to {bucket}/{key}")
        
        try:
            client = self.get_client_for_session(session)
            
            response = client.create_multipart_upload(
                Bucket=bucket,
                Key=key,
                **kwargs
            )
            
            print(f"✅ Multipart upload created: {bucket}/{key} by user {session.user_id}")
            return response
            
        except Exception as e:
            print(f"❌ Multipart upload creation failed: {e}")
            raise
    
    def upload_part(self, session: UserSession, bucket: str, key: str, 
                   upload_id: str, part_number: int, body: bytes) -> Dict[str, Any]:
        """
        Upload part with permission checking
        """
        # Check permissions (using PutObject permission for parts)
        if not self.check_s3_permission(session, 's3:PutObject', bucket, key):
            raise PermissionError(f"User {session.user_id} not authorized to upload part to {bucket}/{key}")
        
        try:
            client = self.get_client_for_session(session)
            
            response = client.upload_part(
                Bucket=bucket,
                Key=key,
                UploadId=upload_id,
                PartNumber=part_number,
                Body=body
            )
            
            return response
            
        except Exception as e:
            print(f"❌ Part upload failed: {e}")
            raise
    
    def complete_multipart_upload(self, session: UserSession, bucket: str, key: str,
                                 upload_id: str, parts: list) -> Dict[str, Any]:
        """
        Complete multipart upload with permission checking
        """
        # Check permissions
        if not self.check_s3_permission(session, 's3:CompleteMultipartUpload', bucket, key):
            raise PermissionError(f"User {session.user_id} not authorized to complete multipart upload")
        
        try:
            client = self.get_client_for_session(session)
            
            response = client.complete_multipart_upload(
                Bucket=bucket,
                Key=key,
                UploadId=upload_id,
                MultipartUpload={'Parts': parts}
            )
            
            print(f"✅ Multipart upload completed: {bucket}/{key} by user {session.user_id}")
            return response
            
        except Exception as e:
            print(f"❌ Multipart upload completion failed: {e}")
            raise
    
    def abort_multipart_upload(self, session: UserSession, bucket: str, key: str,
                              upload_id: str) -> bool:
        """
        Abort multipart upload with permission checking
        """
        # Check permissions
        if not self.check_s3_permission(session, 's3:AbortMultipartUpload', bucket, key):
            raise PermissionError(f"User {session.user_id} not authorized to abort multipart upload")
        
        try:
            client = self.get_client_for_session(session)
            
            client.abort_multipart_upload(
                Bucket=bucket,
                Key=key,
                UploadId=upload_id
            )
            
            print(f"✅ Multipart upload aborted: {bucket}/{key} by user {session.user_id}")
            return True
            
        except Exception as e:
            print(f"❌ Multipart upload abort failed: {e}")
            return False
    
    def generate_presigned_url(self, session: UserSession, method: str, bucket: str, 
                              key: str, expiration: int = 3600, params: dict = None) -> str:
        """
        Generate pre-signed URL with permission checking
        """
        # Map method to S3 action
        method_action_map = {
            'get_object': 's3:GetObject',
            'put_object': 's3:PutObject',
            'delete_object': 's3:DeleteObject'
        }
        
        action = method_action_map.get(method, method)
        
        # Check permissions
        if not self.check_s3_permission(session, action, bucket, key):
            raise PermissionError(f"User {session.user_id} not authorized for {action}")
        
        try:
            client = self.get_client_for_session(session)

            if params is None:
                params = {'Bucket': bucket, 'Key': key}
            
            url = client.generate_presigned_url(
                method,
                Params=params,
                ExpiresIn=expiration
            )
            
            print(f"✅ Pre-signed URL generated: {method} for {bucket}/{key} by user {session.user_id}")
            return url
            
        except Exception as e:
            print(f"❌ Pre-signed URL generation failed: {e}")
            raise