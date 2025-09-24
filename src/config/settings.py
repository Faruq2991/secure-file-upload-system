import os
from typing import List
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class Settings:
    """Application settings from environment variables"""
    
    # Environment
    ENVIRONMENT = os.getenv('ENVIRONMENT', 'development')
    DEBUG = os.getenv('DEBUG', 'false').lower() == 'true'
    
    # LocalStack Configuration
    USE_LOCALSTACK = ENVIRONMENT in ['development', 'testing']
    LOCALSTACK_ENDPOINT = os.getenv('LOCALSTACK_ENDPOINT', 'http://localhost:4566')
    
    # AWS Configuration
    AWS_REGION = os.getenv('AWS_DEFAULT_REGION', 'us-east-1')
    AWS_ACCESS_KEY_ID = os.getenv('AWS_ACCESS_KEY_ID', 'test')
    AWS_SECRET_ACCESS_KEY = os.getenv('AWS_SECRET_ACCESS_KEY', 'test')
    
    # S3 Buckets
    DEFAULT_BUCKET_NAME = os.getenv('DEFAULT_BUCKET_NAME', 'secure-uploads-dev')
    TEMP_BUCKET_NAME = os.getenv('TEMP_BUCKET_NAME', 'secure-uploads-temp')
    LOGS_BUCKET_NAME = os.getenv('LOGS_BUCKET_NAME', 'secure-uploads-logs')
    
    # File Upload Limits
    MAX_FILE_SIZE = int(os.getenv('MAX_FILE_SIZE', 5 * 1024 * 1024 * 1024))  # 5GB
    MIN_FILE_SIZE = int(os.getenv('MIN_FILE_SIZE', 1))  # 1 byte
    
    # Allowed file types
    ALLOWED_FILE_TYPES = os.getenv('ALLOWED_FILE_TYPES', 
        'text/plain,text/csv,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,image/jpeg,image/png,image/gif,image/webp,application/zip,application/x-zip-compressed,application/json,application/xml,video/mp4'
    ).split(',')
    
    # Multipart Upload Configuration
    MIN_PART_SIZE = int(os.getenv('MIN_PART_SIZE', 5 * 1024 * 1024))  # 5MB
    MAX_PART_SIZE = int(os.getenv('MAX_PART_SIZE', 100 * 1024 * 1024))  # 100MB
    DEFAULT_PART_SIZE = int(os.getenv('DEFAULT_PART_SIZE', 10 * 1024 * 1024))  # 10MB
    MAX_PARTS = int(os.getenv('MAX_PARTS', 10000))
    MAX_CONCURRENT_UPLOADS = int(os.getenv('MAX_CONCURRENT_UPLOADS', 10))
    UPLOAD_CHUNK_SIZE = int(os.getenv('UPLOAD_CHUNK_SIZE', 10 * 1024 * 1024)) # 10MB
    UPLOAD_TIMEOUT_SECONDS = int(os.getenv('UPLOAD_TIMEOUT_SECONDS', 300))
    ENABLE_UPLOAD_RESUME = os.getenv('ENABLE_UPLOAD_RESUME', 'true').lower() == 'true'
    
    # Pre-signed URL Configuration
    PRESIGNED_URL_EXPIRATION = int(os.getenv('PRESIGNED_URL_EXPIRATION', 3600))  # 1 hour
    UPLOAD_URL_EXPIRATION = int(os.getenv('UPLOAD_URL_EXPIRATION', 900))  # 15 minutes
    
    # KMS Configuration
    KMS_KEY_ID = os.getenv('KMS_KEY_ID', 'alias/secure-upload-key')
    
    # SNS Configuration
    SNS_TOPIC_ARN = os.getenv('SNS_TOPIC_ARN', 'arn:aws:sns:us-east-1:000000000000:secure-upload-notifications')
    
    # Security Configuration
    ENABLE_FILE_VALIDATION = os.getenv('ENABLE_FILE_VALIDATION', 'true').lower() == 'true'
    ENABLE_CONTENT_TYPE_DETECTION = os.getenv('ENABLE_CONTENT_TYPE_DETECTION', 'true').lower() == 'true'
    ENABLE_FILE_HASH_CALCULATION = os.getenv('ENABLE_FILE_HASH_CALCULATION', 'true').lower() == 'true'

    # RBAC Configuration
    SESSION_DURATION = int(os.getenv('DEFAULT_SESSION_DURATION_HOURS', 1))
    TOKEN_EXPIRATION = int(os.getenv('TOKEN_EXPIRATION_SECONDS', 3600))
    ENABLE_ROLE_BASED_ACCESS = os.getenv('ENABLE_ROLE_BASED_ACCESS', 'true').lower() == 'true'
    
    @classmethod
    def get_s3_config(cls):
        """Get S3 configuration dict"""
        if cls.USE_LOCALSTACK:
            return {
                'endpoint_url': cls.LOCALSTACK_ENDPOINT,
                'aws_access_key_id': cls.AWS_ACCESS_KEY_ID,
                'aws_secret_access_key': cls.AWS_SECRET_ACCESS_KEY,
                'region_name': cls.AWS_REGION
            }
        else:
            return {
                'region_name': cls.AWS_REGION
            }
    
    @classmethod
    def get_upload_limits(cls):
        """Get upload limits dict"""
        return {
            'max_file_size': cls.MAX_FILE_SIZE,
            'min_file_size': cls.MIN_FILE_SIZE,
            'allowed_types': cls.ALLOWED_FILE_TYPES,
            'min_part_size': cls.MIN_PART_SIZE,
            'max_part_size': cls.MAX_PART_SIZE,
            'default_part_size': cls.DEFAULT_PART_SIZE,
            'max_parts': cls.MAX_PARTS
        }

# Global settings instance
settings = Settings()