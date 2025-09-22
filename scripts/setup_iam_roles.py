#!/usr/bin/env python3
"""
IAM roles and policies setup script
"""

import sys
import os
from pathlib import Path

# Add src to path for imports
sys.path.append(str(Path(__file__).parent.parent / 'src'))

from security.iam_manager import IAMManager

def setup_iam_roles():
    """Set up all required IAM roles and policies"""
    
    print("🔐 Setting up IAM roles and policies")
    print("=" * 40)
    
    # Initialize IAM manager
    iam_manager = IAMManager(use_localstack=True)
    
    # Roles to create
    roles_config = [
        {
            'name': 'SecureUploadAdminRole',
            'type': 'admin',
            'description': 'Full administrative access to secure upload system'
        },
        {
            'name': 'SecureUploadUploaderRole',
            'type': 'uploader',
            'description': 'Upload and manage files in designated areas'
        },
        {
            'name': 'SecureUploadViewerRole',
            'type': 'viewer',
            'description': 'Read-only access to shared files'
        }
    ]
    
    created_roles = []
    bucket_name = 'secure-uploads-*'  # Wildcard for all upload buckets
    
    for role_config in roles_config:
        print(f"\n🔧 Creating role: {role_config['name']}")
        print(f"   📝 Type: {role_config['type']}")
        print(f"   📄 Description: {role_config['description']}")
        
        success = iam_manager.create_role(
            role_name=role_config['name'],
            role_type=role_config['type'],
            bucket_name=bucket_name
        )
        
        if success:
            created_roles.append(role_config['name'])
            
            # Get role details
            try:
                policies = iam_manager.get_role_policies(role_config['name'])
                print(f"   ✅ Role created with {len(policies)} policies")
                for policy in policies:
                    print(f"      📜 Policy: {policy['name']}")
            except Exception as e:
                print(f"   ⚠️  Could not retrieve role details: {e}")
        else:
            print(f"   ❌ Failed to create role: {role_config['name']}")
    
    print(f"\n📊 IAM Setup Summary:")
    print(f"   ✅ Created roles: {len(created_roles)}")
    print(f"   📝 Role list: {', '.join(created_roles)}")
    
    return len(created_roles) == len(roles_config)

def list_iam_roles():
    """List all IAM roles"""
    
    print("📋 Listing IAM roles")
    print("=" * 25)
    
    iam_manager = IAMManager(use_localstack=True)
    
    try:
        roles = iam_manager.list_roles()
        
        if not roles:
            print("   📭 No roles found")
            return
        
        for role in roles:
            print(f"\n🔐 {role['name']}")
            print(f"   📅 Created: {role['created_date']}")
            print(f"   🔗 ARN: {role['arn']}")
            print(f"   📄 Description: {role['description']}")
            print(f"   ⏱️  Max Session: {role['max_session_duration']}s")
            
            # Get policies
            try:
                policies = iam_manager.get_role_policies(role['name'])
                if policies:
                    print(f"   📜 Policies ({len(policies)}):")
                    for policy in policies:
                        print(f"      • {policy['name']}")
                else:
                    print("   📜 No policies attached")
            except Exception as e:
                print(f"   ⚠️  Could not get policies: {e}")
    
    except Exception as e:
        print(f"❌ Failed to list roles: {e}")

def test_role_assumptions():
    """Test assuming roles"""
    
    print("🧪 Testing role assumptions")
    print("=" * 30)
    
    iam_manager = IAMManager(use_localstack=True)
    
    # Test roles
    test_roles = [
        'SecureUploadAdminRole',
        'SecureUploadUploaderRole', 
        'SecureUploadViewerRole'
    ]
    
    account_id = '000000000000'  # LocalStack default
    
    for role_name in test_roles:
        print(f"\n🔐 Testing role: {role_name}")
        
        role_arn = f"arn:aws:iam::{account_id}:role/{role_name}"
        role_type = role_name.replace('SecureUpload', '').replace('Role', '').lower()
        
        try:
            credentials = iam_manager.assume_role(
                role_arn=role_arn,
                session_name=f"test-session-{role_type}",
                external_id=f"secure-upload-{role_type}",
                duration=900  # 15 minutes
            )
            
            if credentials:
                print(f"   ✅ Role assumption successful")
                print(f"   🔑 Access Key: {credentials['access_key_id'][:10]}...")
                print(f"   ⏱️  Expires: {credentials['expiration']}")
            else:
                print(f"   ❌ Role assumption failed")
                
        except Exception as e:
            print(f"   ❌ Error assuming role: {e}")

def cleanup_iam_roles():
    """Clean up all created roles (for testing)"""
    
    print("🧹 Cleaning up IAM roles")
    print("=" * 25)
    
    iam_manager = IAMManager(use_localstack=True)
    
    # Get all roles
    roles = iam_manager.list_roles()
    secure_upload_roles = [role for role in roles if 'SecureUpload' in role['name']]
    
    if not secure_upload_roles:
        print("   📭 No secure upload roles to clean up")
        return True
    
    deleted_count = 0
    for role in secure_upload_roles:
        print(f"   🗑️  Deleting role: {role['name']}")
        if iam_manager.delete_role(role['name']):
            deleted_count += 1
    
    print(f"\n📊 Cleanup Summary:")
    print(f"   🗑️  Deleted: {deleted_count} roles")
    return deleted_count == len(secure_upload_roles)

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='IAM Role Setup Utility')
    parser.add_argument('action', choices=['setup', 'list', 'test', 'cleanup'], 
                       help='Action to perform')
    
    args = parser.parse_args()
    
    if args.action == 'setup':
        success = setup_iam_roles()
        sys.exit(0 if success else 1)
    elif args.action == 'list':
        list_iam_roles()
        sys.exit(0)
    elif args.action == 'test':
        test_role_assumptions()
        sys.exit(0)
    elif args.action == 'cleanup':
        success = cleanup_iam_roles()
        sys.exit(0 if success else 1)