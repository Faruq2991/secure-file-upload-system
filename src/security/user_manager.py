import json
import hashlib
import secrets
import time
from typing import Dict, List, Optional, Any
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass
from enum import Enum

class UserRole(Enum):
    ADMIN = "admin"
    UPLOADER = "uploader"
    VIEWER = "viewer"

@dataclass
class User:
    user_id: str
    username: str
    email: str
    role: UserRole
    password_hash: str
    created_at: datetime
    last_login: Optional[datetime] = None
    is_active: bool = True
    metadata: Optional[Dict[str, Any]] = None

@dataclass
class UserSession:
    session_id: str
    user_id: str
    role: UserRole
    created_at: datetime
    expires_at: datetime
    access_token: str
    refresh_token: str
    aws_credentials: Optional[Dict[str, str]] = None

class UserManager:
    """
    User management system for secure file upload
    Note: In production, use a proper database and authentication service
    """
    
    def __init__(self):
        # In-memory storage for development/testing
        # In production, use a proper database
        self.users: Dict[str, User] = {}
        self.sessions: Dict[str, UserSession] = {}
        self.user_counter = 0
        
        # Create default users for testing
        self._create_default_users()
    
    def _create_default_users(self):
        """Create default users for testing"""
        default_users = [
            {
                'username': 'admin',
                'email': 'admin@example.com',
                'password': 'admin123',
                'role': UserRole.ADMIN
            },
            {
                'username': 'uploader',
                'email': 'uploader@example.com',
                'password': 'upload123',
                'role': UserRole.UPLOADER
            },
            {
                'username': 'viewer',
                'email': 'viewer@example.com',
                'password': 'view123',
                'role': UserRole.VIEWER
            }
        ]
        
        for user_data in default_users:
            if not self._user_exists(user_data['username'], user_data['email']):
                self.create_user(
                    username=user_data['username'],
                    email=user_data['email'],
                    password=user_data['password'],
                    role=user_data['role']
                )
            else:
                print(f"User '{user_data['username']}' already exists, skipping creation.")
    
    def create_user(self, username: str, email: str, password: str, 
                   role: UserRole, metadata: Dict[str, Any] = None) -> Optional[User]:
        """
        Create a new user
        """
        try:
            # Check if user already exists
            if self._user_exists(username, email):
                print(f"⚠️  User already exists: {username}")
                return self._get_user_by_username(username)
            
            # Generate user ID
            self.user_counter += 1
            user_id = f"user_{self.user_counter:04d}"
            
            # Hash password
            password_hash = self._hash_password(password)
            
            # Create user
            user = User(
                user_id=user_id,
                username=username,
                email=email,
                role=role,
                password_hash=password_hash,
                created_at=datetime.now(timezone.utc),
                metadata=metadata or {}
            )
            
            self.users[user_id] = user
            print(f"✅ Created user: {username} ({role.value})")
            return user
            
        except Exception as e:
            print(f"❌ Failed to create user '{username}': {e}")
            return None
    
    def authenticate_user(self, username: str, password: str) -> Optional[User]:
        """
        Authenticate user with username and password
        """
        try:
            user = self._get_user_by_username(username)
            if not user:
                print(f"❌ User not found: {username}")
                return None
            
            if not user.is_active:
                print(f"❌ User account disabled: {username}")
                return None
            
            # Verify password
            if self._verify_password(password, user.password_hash):
                # Update last login
                user.last_login = datetime.now(timezone.utc)
                print(f"✅ Authenticated user: {username}")
                return user
            else:
                print(f"❌ Invalid password for user: {username}")
                raise ValueError("Invalid credentials")
                
        except Exception as e:
            print(f"❌ Authentication error for '{username}': {e}")
            return None
    
    def create_session(self, user: User, duration_hours: int = 1) -> Optional[UserSession]:
        """
        Create a user session with tokens
        """
        try:
            # Generate session data
            session_id = secrets.token_urlsafe(32)
            access_token = secrets.token_urlsafe(64)
            refresh_token = secrets.token_urlsafe(64)
            
            # Calculate expiration
            now = datetime.now(timezone.utc)
            expires_at = now + timedelta(hours=duration_hours)
            
            # Create session
            session = UserSession(
                session_id=session_id,
                user_id=user.user_id,
                role=user.role,
                created_at=now,
                expires_at=expires_at,
                access_token=access_token,
                refresh_token=refresh_token
            )
            
            self.sessions[session_id] = session
            
            print(f"✅ Created session for user: {user.username} (expires: {expires_at})")
            return session
            
        except Exception as e:
            print(f"❌ Failed to create session for user '{user.username}': {e}")
            return None
    
    def validate_session(self, session_id: str) -> Optional[UserSession]:
        """
        Validate and return session if active
        """
        try:
            session = self.sessions.get(session_id)
            if not session:
                return None
            
            # Check expiration
            if datetime.now(timezone.utc) > session.expires_at:
                print(f"⚠️  Session expired: {session_id}")
                self.delete_session(session_id)
                return None
            
            return session
            
        except Exception as e:
            print(f"❌ Session validation error: {e}")
            return None
    
    def validate_token(self, access_token: str) -> Optional[UserSession]:
        """
        Validate access token and return session
        """
        for session in self.sessions.values():
            if session.access_token == access_token:
                return self.validate_session(session.session_id)
        return None
    
    def refresh_session(self, refresh_token: str) -> Optional[UserSession]:
        """
        Refresh session using refresh token
        """
        try:
            # Find session by refresh token
            session = None
            for s in self.sessions.values():
                if s.refresh_token == refresh_token:
                    session = s
                    break
            
            if not session:
                print("❌ Invalid refresh token")
                return None
            
            # Check if session is still valid
            if datetime.now(timezone.utc) > session.expires_at:
                print("❌ Refresh token expired")
                self.delete_session(session.session_id)
                return None
            
            # Generate new tokens
            session.access_token = secrets.token_urlsafe(64)
            session.refresh_token = secrets.token_urlsafe(64)
            
            # Extend expiration
            session.expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
            
            print(f"✅ Refreshed session: {session.session_id}")
            return session
            
        except Exception as e:
            print(f"❌ Session refresh error: {e}")
            return None
    
    def delete_session(self, session_id: str) -> bool:
        """
        Delete/logout session
        """
        try:
            if session_id in self.sessions:
                del self.sessions[session_id]
                print(f"✅ Deleted session: {session_id}")
                return True
            return False
        except Exception as e:
            print(f"❌ Error deleting session: {e}")
            return False
    
    def get_user(self, user_id: str) -> Optional[User]:
        """
        Get user by ID
        """
        return self.users.get(user_id)
    
    def list_users(self) -> List[User]:
        """
        List all users
        """
        return list(self.users.values())
    
    def update_user(self, user_id: str, **kwargs) -> Optional[User]:
        """
        Update user information
        """
        user = self.users.get(user_id)
        if not user:
            return None
        
        # Update allowed fields
        allowed_fields = ['email', 'is_active', 'metadata']
        for field, value in kwargs.items():
            if field in allowed_fields:
                setattr(user, field, value)
        
        return user
    
    def change_password(self, user_id: str, old_password: str, new_password: str) -> bool:
        """
        Change user password
        """
        user = self.users.get(user_id)
        if not user:
            return False
        
        # Verify old password
        if not self._verify_password(old_password, user.password_hash):
            return False
        
        # Set new password
        user.password_hash = self._hash_password(new_password)
        return True
    
    def get_user_permissions(self, user_id: str) -> Dict[str, List[str]]:
        """
        Get user permissions based on role
        """
        user = self.users.get(user_id)
        if not user:
            return {}
        
        permissions = {
            UserRole.ADMIN: {
                's3_actions': [
                    's3:*'
                ],
                'upload_actions': [
                    'create_upload',
                    'complete_upload',
                    'abort_upload',
                    'list_uploads',
                    'delete_upload'
                ],
                'user_actions': [
                    'create_user',
                    'list_users',
                    'update_user',
                    'delete_user'
                ]
            },
            UserRole.UPLOADER: {
                's3_actions': [
                    's3:PutObject',
                    's3:GetObject',
                    's3:DeleteObject',
                    's3:CreateMultipartUpload',
                    's3:CompleteMultipartUpload',
                    's3:AbortMultipartUpload',
                    's3:ListMultipartUploadParts'
                ],
                'upload_actions': [
                    'create_upload',
                    'complete_upload',
                    'abort_upload'
                ]
            },
            UserRole.VIEWER: {
                's3_actions': [
                    's3:GetObject',
                    's3:ListBucket'
                ],
                'upload_actions': [
                    'list_uploads'
                ]
            }
        }
        
        return permissions.get(user.role, {})
    
    def has_permission(self, user_id: str, action: str, resource: str = None) -> bool:
        """
        Check if user has permission for specific action
        """
        permissions = self.get_user_permissions(user_id)
        
        # Check S3 actions
        s3_actions = permissions.get('s3_actions', [])
        if action in s3_actions or 's3:*' in s3_actions:
            return True
        
        # Check upload actions
        upload_actions = permissions.get('upload_actions', [])
        if action in upload_actions:
            return True
        
        # Check user actions
        user_actions = permissions.get('user_actions', [])
        if action in user_actions:
            return True
        
        return False
    
    def _user_exists(self, username: str, email: str) -> bool:
        """Check if user exists by username or email"""
        for user in self.users.values():
            if user.username == username or user.email == email:
                return True
        return False
    
    def _get_user_by_username(self, username: str) -> Optional[User]:
        """Get user by username"""
        for user in self.users.values():
            if user.username == username:
                return user
        return None
    
    def _hash_password(self, password: str) -> str:
        """Hash password using SHA-256 (use bcrypt in production)"""
        # In production, use bcrypt or another secure hashing algorithm
        salt = secrets.token_hex(16)
        password_hash = hashlib.sha256((password + salt).encode()).hexdigest()
        return f"{salt}:{password_hash}"
    
    def _verify_password(self, password: str, password_hash: str) -> bool:
        """Verify password against hash"""
        try:
            salt, hash_part = password_hash.split(':')
            test_hash = hashlib.sha256((password + salt).encode()).hexdigest()
            return test_hash == hash_part
        except:
            return False
    
    def cleanup_expired_sessions(self):
        """Remove expired sessions"""
        now = datetime.now(timezone.utc)
        expired_sessions = [
            sid for sid, session in self.sessions.items()
            if session.expires_at < now
        ]
        
        for session_id in expired_sessions:
            del self.sessions[session_id]
        
        if expired_sessions:
            print(f"🧹 Cleaned up {len(expired_sessions)} expired sessions")
    
    def get_user_stats(self) -> Dict[str, Any]:
        """Get user statistics"""
        total_users = len(self.users)
        active_users = sum(1 for user in self.users.values() if user.is_active)
        active_sessions = len(self.sessions)
        
        role_counts = {}
        for user in self.users.values():
            role = user.role.value
            role_counts[role] = role_counts.get(role, 0) + 1
        
        return {
            'total_users': total_users,
            'active_users': active_users,
            'active_sessions': active_sessions,
            'role_distribution': role_counts,
            'last_updated': datetime.now(timezone.utc)
        }