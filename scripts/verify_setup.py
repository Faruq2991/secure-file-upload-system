#!/usr/bin/env python3
"""
Setup verification script for LocalStack
"""

import boto3
import os
import sys
import time
from botocore.exceptions import ClientError
from botocore.config import Config

def create_localstack_clients():
    """Create AWS service clients configured for LocalStack"""
    config = Config(
        region_name='us-east-1',
        signature_version='s3v4',
        retries={'max_attempts': 3}
    )
    
    clients = {}
    endpoint_url = 'http://localhost:4566'
    
    # S3 Client
    clients['s3'] = boto3.client(
        's3',
        endpoint_url=endpoint_url,
        aws_access_key_id='test',
        aws_secret_access_key='test',
        config=config
    )
    
    # IAM Client
    clients['iam'] = boto3.client(
        'iam',
        endpoint_url=endpoint_url,
        aws_access_key_id='test',
        aws_secret_access_key='test',
        region_name='us-east-1'
    )
    
    # KMS Client
    clients['kms'] = boto3.client(
        'kms',
        endpoint_url=endpoint_url,
        aws_access_key_id='test',
        aws_secret_access_key='test',
        region_name='us-east-1'
    )
    
    return clients

def test_s3_service(s3_client):
    """Test S3 service functionality"""
    print("🧪 Testing S3 service...")
    
    bucket_name = 'test-setup-bucket'
    
    try:
        # Create bucket
        s3_client.create_bucket(Bucket=bucket_name)
        print(f"  ✅ Created bucket: {bucket_name}")
        
        # List buckets
        response = s3_client.list_buckets()
        buckets = [bucket['Name'] for bucket in response['Buckets']]
        print(f"  ✅ Listed buckets: {buckets}")
        
        # Put object
        s3_client.put_object(
            Bucket=bucket_name,
            Key='test-object.txt',
            Body=b'Hello LocalStack!'
        )
        print("  ✅ Created test object")
        
        # Get object
        response = s3_client.get_object(
            Bucket=bucket_name,
            Key='test-object.txt'
        )
        content = response['Body'].read().decode('utf-8')
        print(f"  ✅ Retrieved object content: '{content}'")
        
        # Delete object
        s3_client.delete_object(
            Bucket=bucket_name,
            Key='test-object.txt'
        )
        print("  ✅ Deleted test object")
        
        # Delete bucket
        s3_client.delete_bucket(Bucket=bucket_name)
        print("  ✅ Deleted test bucket")
        
        return True
        
    except Exception as e:
        print(f"  ❌ S3 test failed: {e}")
        return False

def test_iam_service(iam_client):
    """Test IAM service functionality"""
    print("🧪 Testing IAM service...")
    
    try:
        # Create test role
        role_name = 'test-setup-role'
        assume_role_policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Principal": {"Service": "s3.amazonaws.com"},
                    "Action": "sts:AssumeRole"
                }
            ]
        }
        
        iam_client.create_role(
            RoleName=role_name,
            AssumeRolePolicyDocument=str(assume_role_policy).replace("'", '"')
        )
        print(f"  ✅ Created IAM role: {role_name}")
        
        # List roles
        response = iam_client.list_roles()
        roles = [role['RoleName'] for role in response['Roles']]
        print(f"  ✅ Listed roles: {roles}")
        
        # Delete role
        iam_client.delete_role(RoleName=role_name)
        print("  ✅ Deleted test role")
        
        return True
        
    except Exception as e:
        print(f"  ❌ IAM test failed: {e}")
        return False

def test_kms_service(kms_client):
    """Test KMS service functionality"""
    print("🧪 Testing KMS service...")
    
    try:
        # Create test key
        response = kms_client.create_key(
            Description='Test setup key',
            KeyUsage='ENCRYPT_DECRYPT'
        )
        key_id = response['KeyMetadata']['KeyId']
        print(f"  ✅ Created KMS key: {key_id}")
        
        # List keys
        response = kms_client.list_keys()
        keys = [key['KeyId'] for key in response['Keys']]
        print(f"  ✅ Listed keys: {len(keys)} keys found")
        
        # Schedule key deletion
        kms_client.schedule_key_deletion(
            KeyId=key_id,
            PendingWindowInDays=7
        )
        print("  ✅ Scheduled key deletion")
        
        return True
        
    except Exception as e:
        print(f"  ❌ KMS test failed: {e}")
        return False

def main():
    """Main verification function"""
    print("🔍 LocalStack Setup Verification")
    print("=" * 40)
    
    # Check if LocalStack is running
    print("🔍 Checking LocalStack connectivity...")
    try:
        import requests
        response = requests.get('https://localhost:4566/health', timeout=5, verify=False)
        if response.status_code == 200:
            print("  ✅ LocalStack is running")
        else:
            print("  ❌ LocalStack health check failed")
            return False
    except Exception as e:
        print(f"  ❌ Cannot connect to LocalStack: {e}")
        print("  💡 Make sure LocalStack is running: docker-compose up -d")
        return False
    
    # Create clients
    print("\n🔧 Creating service clients...")
    try:
        clients = create_localstack_clients()
        print("  ✅ AWS service clients created")
    except Exception as e:
        print(f"  ❌ Failed to create clients: {e}")
        return False
    
    # Run service tests
    test_results = []
    
    print(f"\n🧪 Running Service Tests...")
    print("-" * 30)
    
    # Test S3
    test_results.append(test_s3_service(clients['s3']))
    
    # Test IAM  
    test_results.append(test_iam_service(clients['iam']))
    
    # Test KMS
    test_results.append(test_kms_service(clients['kms']))
    
    # Summary
    passed_tests = sum(test_results)
    total_tests = len(test_results)
    
    print(f"\n📊 Test Results")
    print("=" * 20)
    print(f"✅ Passed: {passed_tests}/{total_tests}")
    print(f"❌ Failed: {total_tests - passed_tests}/{total_tests}")
    
    if passed_tests == total_tests:
        print("\n🎉 All tests passed!")
        print("✅ LocalStack is properly configured")
        print("🚀 Ready to proceed to Step 2")
        return True
    else:
        print("\n⚠️  Some tests failed")
        print("🔧 Check LocalStack logs: docker-compose logs localstack")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)