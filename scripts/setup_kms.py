
import boto3
import os
import json

# Get configuration from environment variables
USE_LOCALSTACK = os.getenv('USE_LOCALSTACK', 'true').lower() == 'true'
LOCALSTACK_ENDPOINT = os.getenv('LOCALSTACK_ENDPOINT', 'http://localhost:4566')
AWS_REGION = os.getenv('AWS_DEFAULT_REGION', 'us-east-1')

def get_kms_client():
    """Get a KMS client, using LocalStack if configured."""
    if USE_LOCALSTACK:
        return boto3.client(
            'kms',
            endpoint_url=LOCALSTACK_ENDPOINT,
            region_name=AWS_REGION,
            aws_access_key_id='test',
            aws_secret_access_key='test'
        )
    else:
        return boto3.client('kms', region_name=AWS_REGION)

def create_kms_key(kms_client, description='KMS key for secure file upload system', alias='alias/secure-upload-key'):
    """Create a new KMS key and an alias for it."""
    try:
        # Check if the alias already exists
        try:
            response = kms_client.describe_key(KeyId=alias)
            key_id = response['KeyMetadata']['KeyId']
            print(f"✅ KMS key with alias '{alias}' already exists: {key_id}")
            return key_id
        except kms_client.exceptions.NotFoundException:
            # Alias not found, so we can create the key and alias
            pass

        # Create the KMS key
        response = kms_client.create_key(
            Description=description,
            KeyUsage='ENCRYPT_DECRYPT',
            Origin='AWS_KMS'
        )
        key_id = response['KeyMetadata']['KeyId']
        print(f"✅ KMS key created successfully: {key_id}")

        # Create an alias for the key
        kms_client.create_alias(
            AliasName=alias,
            TargetKeyId=key_id
        )
        print(f"✅ Alias '{alias}' created for KMS key {key_id}")
        
        return key_id

    except Exception as e:
        print(f"❌ Error creating KMS key: {e}")
        return None

if __name__ == "__main__":
    print("🚀 Setting up KMS key...")
    kms_client = get_kms_client()
    key_id = create_kms_key(kms_client)
    
    if key_id:
        print("🎉 KMS setup complete!")
    else:
        print("🔥 KMS setup failed.")
