#!/usr/bin/env python3
"""
Integration tests for RBAC system
"""

import sys
import os
import tempfile
from pathlib import Path

# Add src to path for imports
sys.path.append(str(Path(__file__).parent.parent.parent / 'src'))

from security.user_manager import UserManager, UserRole
from security.iam_manager import IAMManager
from security.rbac_s3_client import RBACEnabledS3Client
from security.auth_middleware import AuthMiddleware

def test_user_management():
    """Test user management system"""
    print("🧪 Testing User Management")
    print("-" * 30)
    
    user_manager = UserManager()
    
    try:
        # Test default users
        admin_user = user_manager.authenticate_user('admin', 'admin123')
        uploader_user = user_manager.authenticate_user('uploader', 'upload123')
        viewer_user = user_manager.authenticate_user('viewer', 'view123')
        
        if admin_user and uploader_user and viewer_user:
            print("  ✅ Default users authenticated successfully")
        else:
            print("  ❌ Default user authentication failed")
            return False
        
        # Test user creation
        new_user = user_manager.create_user(
            username='testuser',
            email='test@example.com',
            password='test123',
            role=UserRole.UPLOADER
        )
        
        if new_user:
            print("  ✅ New user created successfully")
        else:
            print("  ❌ New user creation failed")
            return False
        
        # Test user stats
        stats = user_manager.get_user_stats()
        print(f"  📊 User stats: {stats['total_users']} total, {stats['active_users']} active")
        
        return True
        
    except Exception as e:
        print(f"❌ User management test failed: {e}")
        return False

def test_session_management():
    """Test session management"""
    print("🧪 Testing Session Management")
    print("-" * 30)
    
    user_manager = UserManager()
    
    try:
        # Authenticate user
        user = user_manager.authenticate_user('admin', 'admin123')
        if not user:
            print("  ❌ User authentication failed")
            return False
        
        # Create session
        session = user_manager.create_session(user, duration_hours=1)
        if not session:
            print("  ❌ Session creation failed")
            return False
        
        print(f"  ✅ Session created: {session.session_id}")
        print(f"  🔑 Access token: {session.access_token[:20]}...")
        
        # Validate session
        validated_session = user_manager.validate_session(session.session_id)
        if not validated_session:
            print("  ❌ Session validation failed")
            return False
        
        print("  ✅ Session validated successfully")
        
        # Test token validation
        token_session = user_manager.validate_token(session.access_token)
        if not token_session:
            print("  ❌ Token validation failed")
            return False
        
        print("  ✅ Token validated successfully")
        
        # Test refresh token
        new_session = user_manager.refresh_session(session.refresh_token)
        if not new_session:
            print("  ❌ Session refresh failed")
            return False
        
        print("  ✅ Session refreshed successfully")
        
        return True
        
    except Exception as e:
        print(f"❌ Session management test failed: {e}")
        return False

def test_role_permissions():
    """Test role-based permissions"""
    print("🧪 Testing Role Permissions")
    print("-" * 30)
    
    user_manager = UserManager()
    
    try:
        # Test each role's permissions
        roles_to_test = [
            ('admin', 'admin123', UserRole.ADMIN),
            ('uploader', 'upload123', UserRole.UPLOADER),
            ('viewer', 'view123', UserRole.VIEWER)
        ]
        
        for username, password, expected_role in roles_to_test:
            print(f"  🔐 Testing {username} role...")
            
            user = user_manager.authenticate_user(username, password)
            if not user:
                print(f"    ❌ Authentication failed for {username}")
                return False
            
            if user.role != expected_role:
                print(f"    ❌ Role mismatch: expected {expected_role}, got {user.role}")
                return False
            
            # Get permissions
            permissions = user_manager.get_user_permissions(user.user_id)
            print(f"    📜 Permissions: {list(permissions.keys())}")
            
            # Test specific permissions
            if expected_role == UserRole.ADMIN:
                if not user_manager.has_permission(user.user_id, 's3:*'):
                    print("    ❌ Admin should have s3:* permission")
                    return False
            elif expected_role == UserRole.UPLOADER:
                if not user_manager.has_permission(user.user_id, 's3:PutObject'):
                    print("    ❌ Uploader should have s3:PutObject permission")
                    return False
                if user_manager.has_permission(user.user_id, 's3:DeleteBucket'):
                    print("    ❌ Uploader should not have s3:DeleteBucket permission")
                    return False
            elif expected_role == UserRole.VIEWER:
                if not user_manager.has_permission(user.user_id, 's3:GetObject'):
                    print("    ❌ Viewer should have s3:GetObject permission")
                    return False
                if user_manager.has_permission(user.user_id, 's3:PutObject'):
                    print("    ❌ Viewer should not have s3:PutObject permission")
                    return False
            
            print(f"    ✅ {username} role permissions verified")
        
        return True
        
    except Exception as e:
        print(f"❌ Role permissions test failed: {e}")
        return False