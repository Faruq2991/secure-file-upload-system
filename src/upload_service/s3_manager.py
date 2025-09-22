import boto3
import json
import os
from typing import Dict, List, Optional, Any
from botocore.exceptions import ClientError
from botocore.config import Config
from datetime import datetime, timezone
import mimetypes
import hashlib

class S3Manager:
    """
    S3 Manager for LocalStack and AWS operations
    """
    
    def __init__(self, use_localstack: bool = True, endpoint_url: str = None):
        self.use_localstack = use_localstack
        self.endpoint_url = endpoint_url or os.getenv('LOCALSTACK_ENDPOINT', 'http://localhost:4566')
        self.region = os.getenv('AWS_DEFAULT_REGION', 'us-east-1')
        
        # Initialize S3 client
        self.s3_client = self._create_s3_client()
        self.s3_resource = self._create_s3_resource()
        
    def _create_s3_client(self):
        """Create S3 client based on environment"""
        config = Config(
            region_name=self.region,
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
    
    def _create_s3_resource(self):
        """Create S3 resource for higher-level operations"""
        if self.use_localstack:
            return boto3.resource(
                's3',
                endpoint_url=self.endpoint_url,
                aws_access_key_id='test',
                aws_secret_access_key='test',
                region_name=self.region
            )
        else:
            return boto3.resource('s3', region_name=self.region)
    
    def create_bucket(self, bucket_name: str, enable_versioning: bool = True, 
                     enable_encryption: bool = True) -> bool:
        """
        Create S3 bucket with security configurations
        """
        try:
            # Check if bucket already exists
            try:
                self.s3_client.head_bucket(Bucket=bucket_name)
                print(f"✅ Bucket '{bucket_name}' already exists")
                return True
            except ClientError as e:
                if e.response['Error']['Code'] != '404':
                    raise
            
            # Create bucket
            if self.region == 'us-east-1':
                # us-east-1 doesn't need LocationConstraint
                self.s3_client.create_bucket(Bucket=bucket_name)
            else:
                self.s3_client.create_bucket(
                    Bucket=bucket_name,
                    CreateBucketConfiguration={'LocationConstraint': self.region}
                )
            
            print(f"✅ Created bucket: {bucket_name}")
            
            # Configure bucket settings
            self._configure_bucket_security(bucket_name, enable_versioning, enable_encryption)
            
            return True
            
        except Exception as e:
            print(f"❌ Failed to create bucket '{bucket_name}': {e}")
            return False
    
    def _configure_bucket_security(self, bucket_name: str, enable_versioning: bool, 
                                  enable_encryption: bool):
        """Configure bucket security settings"""
        
        # Enable versioning
        if enable_versioning:
            try:
                self.s3_client.put_bucket_versioning(
                    Bucket=bucket_name,
                    VersioningConfiguration={'Status': 'Enabled'}
                )
                print(f"  ✅ Enabled versioning for {bucket_name}")
            except Exception as e:
                print(f"  ⚠️  Versioning configuration failed: {e}")
        
        # Enable default encryption
        if enable_encryption:
            try:
                encryption_config = {
                    'Rules': [{
                        'ApplyServerSideEncryptionByDefault': {
                            'SSEAlgorithm': 'AES256'  # Using AES256 for LocalStack compatibility
                        },
                        'BucketKeyEnabled': True
                    }]
                }
                
                self.s3_client.put_bucket_encryption(
                    Bucket=bucket_name,
                    ServerSideEncryptionConfiguration=encryption_config
                )
                print(f"  ✅ Enabled encryption for {bucket_name}")
            except Exception as e:
                print(f"  ⚠️  Encryption configuration failed: {e}")
        
        # Block public access
        try:
            self.s3_client.put_public_access_block(
                Bucket=bucket_name,
                PublicAccessBlockConfiguration={
                    'BlockPublicAcls': True,
                    'IgnorePublicAcls': True,
                    'BlockPublicPolicy': True,
                    'RestrictPublicBuckets': True
                }
            )
            print(f"  ✅ Blocked public access for {bucket_name}")
        except Exception as e:
            print(f"  ⚠️  Public access block failed: {e}")
    
    def set_bucket_policy(self, bucket_name: str, custom_policy: Dict = None) -> bool:
        """Set bucket policy for security"""
        
        if custom_policy:
            policy = custom_policy
        else:
            # Default secure policy
            policy = {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Sid": "DenyInsecureConnections",
                        "Effect": "Deny",
                        "Principal": "*",
                        "Action": "s3:*",
                        "Resource": [
                            f"arn:aws:s3:::{bucket_name}",
                            f"arn:aws:s3:::{bucket_name}/*"
                        ],
                        "Condition": {
                            "Bool": {
                                "aws:SecureTransport": "false"
                            }
                        }
                    },
                    {
                        "Sid": "DenyUnencryptedObjectUploads",
                        "Effect": "Deny",
                        "Principal": "*",
                        "Action": "s3:PutObject",
                        "Resource": f"arn:aws:s3:::{bucket_name}/*",
                        "Condition": {
                            "StringNotEquals": {
                                "s3:x-amz-server-side-encryption": ["AES256", "aws:kms"]
                            }
                        }
                    }
                ]
            }
        
        try:
            self.s3_client.put_bucket_policy(
                Bucket=bucket_name,
                Policy=json.dumps(policy)
            )
            print(f"  ✅ Set bucket policy for {bucket_name}")
            return True
        except Exception as e:
            print(f"  ⚠️  Bucket policy setup failed: {e}")
            return False
    
    def set_cors_configuration(self, bucket_name: str) -> bool:
        """Set CORS configuration for web uploads"""
        
        cors_config = {
            'CORSRules': [
                {
                    'AllowedHeaders': ['*'],
                    'AllowedMethods': ['GET', 'PUT', 'POST', 'DELETE', 'HEAD'],
                    'AllowedOrigins': ['*'],  # Restrict this in production
                    'ExposeHeaders': ['ETag', 'x-amz-meta-*'],
                    'MaxAgeSeconds': 3600
                }
            ]
        }
        
        try:
            self.s3_client.put_bucket_cors(
                Bucket=bucket_name,
                CORSConfiguration=cors_config
            )
            print(f"  ✅ Set CORS configuration for {bucket_name}")
            return True
        except Exception as e:
            print(f"  ⚠️  CORS configuration failed: {e}")
            return False
    
    def upload_file(self, file_path: str, bucket_name: str, key: str, 
                   metadata: Dict[str, str] = None) -> Dict[str, Any]:
        """
        Upload a single file to S3
        """
        try:
            # Get file info
            file_size = os.path.getsize(file_path)
            content_type = mimetypes.guess_type(file_path)[0] or 'application/octet-stream'
            
            # Calculate file hash
            file_hash = self._calculate_file_hash(file_path)
            
            # Prepare metadata
            upload_metadata = {
                'upload-timestamp': datetime.now(timezone.utc).isoformat(),
                'file-size': str(file_size),
                'content-hash': file_hash,
                'upload-method': 'single'
            }
            
            if metadata:
                upload_metadata.update(metadata)
            
            # Upload file
            extra_args = {
                'ContentType': content_type,
                'Metadata': upload_metadata,
                'ServerSideEncryption': 'AES256'
            }
            
            self.s3_client.upload_file(
                file_path,
                bucket_name,
                key,
                ExtraArgs=extra_args
            )
            
            # Get uploaded object info
            response = self.s3_client.head_object(Bucket=bucket_name, Key=key)
            
            result = {
                'bucket': bucket_name,
                'key': key,
                'size': response['ContentLength'],
                'etag': response['ETag'].strip('"'),
                'content_type': response['ContentType'],
                'last_modified': response['LastModified'],
                'metadata': response.get('Metadata', {}),
                'url': self._get_object_url(bucket_name, key)
            }
            
            print(f"✅ Uploaded file: {key} ({file_size} bytes)")
            return result
            
        except Exception as e:
            print(f"❌ Failed to upload file '{key}': {e}")
            raise
    
    def download_file(self, bucket_name: str, key: str, download_path: str) -> Dict[str, Any]:
        """
        Download a file from S3
        """
        try:
            # Get object info first
            response = self.s3_client.head_object(Bucket=bucket_name, Key=key)
            
            # Download file
            self.s3_client.download_file(bucket_name, key, download_path)
            
            # Verify download
            if os.path.exists(download_path):
                downloaded_size = os.path.getsize(download_path)
                expected_size = response['ContentLength']
                
                if downloaded_size == expected_size:
                    result = {
                        'bucket': bucket_name,
                        'key': key,
                        'local_path': download_path,
                        'size': downloaded_size,
                        'etag': response['ETag'].strip('"'),
                        'content_type': response['ContentType'],
                        'metadata': response.get('Metadata', {})
                    }
                    
                    print(f"✅ Downloaded file: {key} ({downloaded_size} bytes)")
                    return result
                else:
                    raise Exception(f"Size mismatch: expected {expected_size}, got {downloaded_size}")
            else:
                raise Exception("Download file not found")
                
        except Exception as e:
            print(f"❌ Failed to download file '{key}': {e}")
            raise
    
    def list_objects(self, bucket_name: str, prefix: str = '', max_keys: int = 1000) -> List[Dict[str, Any]]:
        """
        List objects in bucket
        """
        try:
            response = self.s3_client.list_objects_v2(
                Bucket=bucket_name,
                Prefix=prefix,
                MaxKeys=max_keys
            )
            
            objects = []
            for obj in response.get('Contents', []):
                objects.append({
                    'key': obj['Key'],
                    'size': obj['Size'],
                    'last_modified': obj['LastModified'],
                    'etag': obj['ETag'].strip('"'),
                    'storage_class': obj.get('StorageClass', 'STANDARD')
                })
            
            print(f"✅ Listed {len(objects)} objects from {bucket_name}")
            return objects
            
        except Exception as e:
            print(f"❌ Failed to list objects in '{bucket_name}': {e}")
            raise
    
    def delete_object(self, bucket_name: str, key: str) -> bool:
        """
        Delete an object from S3
        """
        try:
            self.s3_client.delete_object(Bucket=bucket_name, Key=key)
            print(f"✅ Deleted object: {key}")
            return True
        except Exception as e:
            print(f"❌ Failed to delete object '{key}': {e}")
            return False
    
    def generate_presigned_url(self, bucket_name: str, key: str, 
                              method: str = 'get_object', expiration: int = 3600) -> str:
        """
        Generate pre-signed URL for S3 operations
        """
        try:
            url = self.s3_client.generate_presigned_url(
                method,
                Params={'Bucket': bucket_name, 'Key': key},
                ExpiresIn=expiration
            )
            return url
        except Exception as e:
            print(f"❌ Failed to generate presigned URL: {e}")
            raise
    
    def _calculate_file_hash(self, file_path: str) -> str:
        """Calculate SHA-256 hash of file"""
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                sha256_hash.update(chunk)
        return sha256_hash.hexdigest()
    
    def _get_object_url(self, bucket_name: str, key: str) -> str:
        """Get object URL"""
        if self.use_localstack:
            return f"{self.endpoint_url}/{bucket_name}/{key}"
        else:
            return f"s3://{bucket_name}/{key}"
    
    def get_bucket_info(self, bucket_name: str) -> Dict[str, Any]:
        """Get comprehensive bucket information"""
        try:
            # Basic bucket info
            bucket_info = {
                'name': bucket_name,
                'creation_date': None,
                'versioning': 'Unknown',
                'encryption': 'Unknown',
                'policy': 'Unknown',
                'cors': 'Unknown'
            }
            
            # Get creation date
            try:
                response = self.s3_client.list_buckets()
                for bucket in response['Buckets']:
                    if bucket['Name'] == bucket_name:
                        bucket_info['creation_date'] = bucket['CreationDate']
                        break
            except Exception as e:
                print(f"  ⚠️  Could not get creation date: {e}")
            
            # Get versioning status
            try:
                response = self.s3_client.get_bucket_versioning(Bucket=bucket_name)
                bucket_info['versioning'] = response.get('Status', 'Disabled')
            except Exception as e:
                print(f"  ⚠️  Could not get versioning status: {e}")
            
            # Get encryption status
            try:
                response = self.s3_client.get_bucket_encryption(Bucket=bucket_name)
                bucket_info['encryption'] = 'Enabled'
            except ClientError as e:
                if e.response['Error']['Code'] == 'ServerSideEncryptionConfigurationNotFoundError':
                    bucket_info['encryption'] = 'Disabled'
            except Exception as e:
                print(f"  ⚠️  Could not get encryption status: {e}")
            
            # Get policy status
            try:
                self.s3_client.get_bucket_policy(Bucket=bucket_name)
                bucket_info['policy'] = 'Enabled'
            except ClientError as e:
                if e.response['Error']['Code'] == 'NoSuchBucketPolicy':
                    bucket_info['policy'] = 'None'
            except Exception as e:
                print(f"  ⚠️  Could not get policy status: {e}")
            
            # Get CORS status
            try:
                self.s3_client.get_bucket_cors(Bucket=bucket_name)
                bucket_info['cors'] = 'Enabled'
            except ClientError as e:
                if e.response['Error']['Code'] == 'NoSuchCORSConfiguration':
                    bucket_info['cors'] = 'Disabled'
            except Exception as e:
                print(f"  ⚠️  Could not get CORS status: {e}")
            
            return bucket_info
            
        except Exception as e:
            print(f"❌ Failed to get bucket info for '{bucket_name}': {e}")
            raise