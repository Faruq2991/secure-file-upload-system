#!/usr/bin/env python3
"""
Bucket setup and configuration script
"""

import sys
import os
from pathlib import Path

# Add src to path for imports
sys.path.append(str(Path(__file__).parent.parent / 'src'))

from upload_service.s3_manager import S3Manager

def setup_development_buckets():
    """Set up all required buckets for development"""
    
    print("🔧 Setting up development S3 buckets")
    print("=" * 40)
    
    # Initialize S3 manager
    s3_manager = S3Manager(use_localstack=True)
    
    # Buckets to create
    buckets_config = [
        {
            'name': 'secure-uploads-dev',
            'description': 'Main uploads bucket for development',
            'versioning': True,
            'encryption': True
        },
        {
            'name': 'secure-uploads-temp',
            'description': 'Temporary uploads and multipart storage',
            'versioning': False,
            'encryption': True
        },
        {
            'name': 'secure-uploads-logs',
            'description': 'Access logs storage',
            'versioning': False,
            'encryption': False
        }
    ]
    
    created_buckets = []
    
    for bucket_config in buckets_config:
        print(f"\n📦 Setting up bucket: {bucket_config['name']}")
        print(f"   📝 Description: {bucket_config['description']}")
        
        # Create bucket
        success = s3_manager.create_bucket(
            bucket_name=bucket_config['name'],
            enable_versioning=bucket_config['versioning'],
            enable_encryption=bucket_config['encryption']
        )
        
        if success:
            # Set bucket policy
            s3_manager.set_bucket_policy(bucket_config['name'])
            
            # Set CORS configuration
            s3_manager.set_cors_configuration(bucket_config['name'])
            
            # Get bucket info
            bucket_info = s3_manager.get_bucket_info(bucket_config['name'])
            print(f"   📊 Bucket Info:")
            print(f"      Versioning: {bucket_info['versioning']}")
            print(f"      Encryption: {bucket_info['encryption']}")
            print(f"      Policy: {bucket_info['policy']}")
            print(f"      CORS: {bucket_info['cors']}")
            
            created_buckets.append(bucket_config['name'])
        else:
            print(f"   ❌ Failed to create bucket: {bucket_config['name']}")
    
    print(f"\n📊 Summary:")
    print(f"   ✅ Created buckets: {len(created_buckets)}")
    print(f"   📝 Bucket list: {', '.join(created_buckets)}")
    
    return len(created_buckets) == len(buckets_config)

def list_all_buckets():
    """List all buckets and their configurations"""
    
    print("📋 Listing all S3 buckets")
    print("=" * 30)
    
    s3_manager = S3Manager(use_localstack=True)
    
    try:
        # List buckets
        response = s3_manager.s3_client.list_buckets()
        buckets = response.get('Buckets', [])
        
        if not buckets:
            print("   📭 No buckets found")
            return
        
        for bucket in buckets:
            bucket_name = bucket['Name']
            creation_date = bucket['CreationDate']
            
            print(f"\n📦 {bucket_name}")
            print(f"   📅 Created: {creation_date}")
            
            # Get detailed info
            try:
                bucket_info = s3_manager.get_bucket_info(bucket_name)
                print(f"   🔧 Versioning: {bucket_info['versioning']}")
                print(f"   🔐 Encryption: {bucket_info['encryption']}")
                print(f"   📜 Policy: {bucket_info['policy']}")
                print(f"   🌐 CORS: {bucket_info['cors']}")
                
                # Count objects
                objects = s3_manager.list_objects(bucket_name)
                print(f"   📄 Objects: {len(objects)}")
                
            except Exception as e:
                print(f"   ⚠️  Could not get detailed info: {e}")
    
    except Exception as e:
        print(f"❌ Failed to list buckets: {e}")

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='S3 Bucket Setup Utility')
    parser.add_argument('action', choices=['setup', 'list'], 
                       help='Action to perform')
    
    args = parser.parse_args()
    
    if args.action == 'setup':
        success = setup_development_buckets()
        sys.exit(0 if success else 1)
    elif args.action == 'list':
        list_all_buckets()
        sys.exit(0)