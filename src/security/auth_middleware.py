from typing import Optional, Dict, Any, Callable
from functools import wraps
from .user_manager import UserManager, UserSession, UserRole

class AuthMiddleware:
    """
    Authentication and authorization middleware
    """
    
    def __init__(self, user_manager: UserManager):
        self.user_manager = user_manager
    
    def authenticate_request(self, access_token: str) -> Optional[UserSession]:
        """
        Authenticate request using access token
        """
        if not access_token:
            return None
        
        # Remove 'Bearer ' prefix if present
        if access_token.startswith('Bearer '):
            access_token = access_token[7:]
        
        return self.user_manager.validate_token(access_token)
    
    def authorize_action(self, session: UserSession, action: str, 
                        resource: str = None) -> bool:
        """
        Authorize action for authenticated user
        """
        return self.user_manager.has_permission(session.user_id, action, resource)
    
    def require_auth(self, required_role: UserRole = None, 
                    required_action: str = None):
        """
        Decorator to require authentication for functions
        """
        def decorator(func: Callable):
            @wraps(func)
            def wrapper(*args, **kwargs):
                # Extract access token from kwargs (assuming it's passed)
                access_token = kwargs.get('access_token') or kwargs.get('token')
                
                if not access_token:
                    raise PermissionError("Authentication required: No access token provided")
                
                # Authenticate
                session = self.authenticate_request(access_token)
                if not session:
                    raise PermissionError("Authentication failed: Invalid or expired token")
                
                # Check role requirement
                if required_role and session.role != required_role:
                    # Allow admin to access any role
                    if session.role != UserRole.ADMIN:
                        raise PermissionError(f"Insufficient privileges: {required_role.value} role required")
                
                # Check action requirement
                if required_action:
                    if not self.authorize_action(session, required_action):
                        raise PermissionError(f"Action not authorized: {required_action}")
                
                # Add session to kwargs for the function to use
                kwargs['session'] = session
                return func(*args, **kwargs)
            
            return wrapper
        return decorator
    
    def require_role(self, role: UserRole):
        """
        Decorator to require specific role
        """
        return self.require_auth(required_role=role)
    
    def require_permission(self, action: str):
        """
        Decorator to require specific permission
        """
        return self.require_auth(required_action=action)
    
    def check_upload_permissions(self, session: UserSession, bucket: str, 
                                key: str) -> bool:
        """
        Check upload permissions for specific bucket/key combination
        """
        if session.role == UserRole.ADMIN:
            return True
        
        if session.role == UserRole.UPLOADER:
            # Check if key starts with allowed prefixes
            allowed_prefixes = ['uploads/', 'user-uploads/', f'users/{session.user_id}/']
            return any(key.startswith(prefix) for prefix in allowed_prefixes)
        
        # Viewers cannot upload
        return False
    
    def check_download_permissions(self, session: UserSession, bucket: str,
                                  key: str) -> bool:
        """
        Check download permissions for specific bucket/key combination
        """
        if session.role == UserRole.ADMIN:
            return True
        
        if session.role == UserRole.UPLOADER:
            # Uploaders can download from uploads and their own files
            allowed_prefixes = ['uploads/', 'user-uploads/', f'users/{session.user_id}/']
            return any(key.startswith(prefix) for prefix in allowed_prefixes)
        
        if session.role == UserRole.VIEWER:
            # Viewers can only download from shared areas
            allowed_prefixes = ['uploads/', 'shared/', 'public/']
            return any(key.startswith(prefix) for prefix in allowed_prefixes)
        
        return False
    
    def check_delete_permissions(self, session: UserSession, bucket: str,
                                key: str) -> bool:
        """
        Check delete permissions for specific bucket/key combination
        """
        if session.role == UserRole.ADMIN:
            return True
        
        if session.role == UserRole.UPLOADER:
            # Uploaders can only delete their own files
            user_prefixes = [f'users/{session.user_id}/', f'user-uploads/{session.user_id}/']
            return any(key.startswith(prefix) for prefix in user_prefixes)
        
        # Viewers cannot delete
        return False
    
    def get_allowed_prefixes(self, session: UserSession) -> list:
        """
        Get list of allowed S3 key prefixes for user's role
        """
        if session.role == UserRole.ADMIN:
            return ['*']  # Admin can access everything
        
        elif session.role == UserRole.UPLOADER:
            return [
                'uploads/',
                'user-uploads/',
                f'users/{session.user_id}/'
            ]
        
        elif session.role == UserRole.VIEWER:
            return [
                'uploads/',
                'shared/',
                'public/'
            ]
        
        return []
    
    def validate_file_access(self, session: UserSession, action: str,
                           bucket: str, key: str) -> bool:
        """
        Validate file access based on action and user role
        """
        action_checkers = {
            'upload': self.check_upload_permissions,
            'put': self.check_upload_permissions,
            'download': self.check_download_permissions,
            'get': self.check_download_permissions,
            'delete': self.check_delete_permissions,
            'remove': self.check_delete_permissions
        }
        
        checker = action_checkers.get(action.lower())
        if not checker:
            # Default to strictest check
            return session.role == UserRole.ADMIN
        
        return checker(session, bucket, key)
    
    def create_secure_context(self, session: UserSession) -> dict:
        """
        Create a secure context dictionary with user information
        """
        return {
            'user_id': session.user_id,
            'role': session.role.value,
            'session_id': session.session_id,
            'allowed_prefixes': self.get_allowed_prefixes(session),
            'permissions': self.user_manager.get_user_permissions(session.user_id),
            'expires_at': session.expires_at.isoformat(),
            'created_at': session.created_at.isoformat()
        }

class SecurityContext:
    """
    Security context for tracking current user and permissions
    """
    
    def __init__(self):
        self._current_session: Optional[UserSession] = None
        self._request_metadata: Dict[str, Any] = {}
    
    def set_session(self, session: UserSession, metadata: Dict[str, Any] = None):
        """Set current session with optional metadata"""
        self._current_session = session
        self._request_metadata = metadata or {}
    
    def get_session(self) -> Optional[UserSession]:
        """Get current session"""
        return self._current_session
    
    def get_user_id(self) -> Optional[str]:
        """Get current user ID"""
        return self._current_session.user_id if self._current_session else None
    
    def get_user_role(self) -> Optional[UserRole]:
        """Get current user role"""
        return self._current_session.role if self._current_session else None
    
    def is_authenticated(self) -> bool:
        """Check if user is authenticated"""
        return self._current_session is not None
    
    def has_role(self, role: UserRole) -> bool:
        """Check if user has specific role"""
        if not self._current_session:
            return False
        return self._current_session.role == role or self._current_session.role == UserRole.ADMIN
    
    def has_any_role(self, roles: list) -> bool:
        """Check if user has any of the specified roles"""
        if not self._current_session:
            return False
        return self._current_session.role in roles or self._current_session.role == UserRole.ADMIN
    
    def get_metadata(self, key: str = None):
        """Get request metadata"""
        if key:
            return self._request_metadata.get(key)
        return self._request_metadata.copy()
    
    def set_metadata(self, key: str, value: Any):
        """Set request metadata"""
        self._request_metadata[key] = value
    
    def clear(self):
        """Clear security context"""
        self._current_session = None
        self._request_metadata.clear()
    
    def to_dict(self) -> dict:
        """Convert context to dictionary"""
        if not self._current_session:
            return {'authenticated': False}
        
        return {
            'authenticated': True,
            'user_id': self._current_session.user_id,
            'role': self._current_session.role.value,
            'session_id': self._current_session.session_id,
            'expires_at': self._current_session.expires_at.isoformat(),
            'metadata': self._request_metadata
        }

class RoleBasedAccessControl:
    """
    Advanced RBAC functionality for complex permission checks
    """
    
    def __init__(self, user_manager: UserManager):
        self.user_manager = user_manager
        
        # Define resource patterns and permissions
        self.resource_patterns = {
            # S3 bucket patterns
            r'^s3://([^/]+)/uploads/.*': {
                UserRole.ADMIN: ['read', 'write', 'delete'],
                UserRole.UPLOADER: ['read', 'write', 'delete'],
                UserRole.VIEWER: ['read']
            },
            r'^s3://([^/]+)/shared/.*': {
                UserRole.ADMIN: ['read', 'write', 'delete'],
                UserRole.UPLOADER: ['read', 'write'],
                UserRole.VIEWER: ['read']
            },
            r'^s3://([^/]+)/users/([^/]+)/.*': {
                UserRole.ADMIN: ['read', 'write', 'delete'],
                # User can only access their own files
                'owner_only': True
            },
            r'^s3://([^/]+)/admin/.*': {
                UserRole.ADMIN: ['read', 'write', 'delete']
            }
        }
    
    def check_resource_permission(self, session: UserSession, resource: str, 
                                 action: str) -> bool:
        """
        Check permission for specific resource using pattern matching
        """
        import re
        
        for pattern, permissions in self.resource_patterns.items():
            match = re.match(pattern, resource)
            if match:
                # Handle owner-only resources
                if permissions.get('owner_only'):
                    if len(match.groups()) >= 2:
                        resource_user_id = match.group(2)
                        if session.user_id != resource_user_id and session.role != UserRole.ADMIN:
                            return False
                    
                    # For owner-only resources, check base permissions
                    if session.role == UserRole.UPLOADER:
                        return action in ['read', 'write', 'delete']
                    elif session.role == UserRole.ADMIN:
                        return True
                    return False
                
                # Normal role-based permissions
                role_permissions = permissions.get(session.role, [])
                return action in role_permissions
        
        # No pattern matched - deny by default
        return False
    
    def get_accessible_resources(self, session: UserSession, resource_type: str = 's3') -> list:
        """
        Get list of resources accessible to user based on their role
        """
        accessible = []
        
        if session.role == UserRole.ADMIN:
            accessible.extend([
                f'{resource_type}://*/uploads/*',
                f'{resource_type}://*/shared/*',
                f'{resource_type}://*/users/*',
                f'{resource_type}://*/admin/*'
            ])
        elif session.role == UserRole.UPLOADER:
            accessible.extend([
                f'{resource_type}://*/uploads/*',
                f'{resource_type}://*/shared/*',
                f'{resource_type}://*/users/{session.user_id}/*'
            ])
        elif session.role == UserRole.VIEWER:
            accessible.extend([
                f'{resource_type}://*/uploads/*',
                f'{resource_type}://*/shared/*'
            ])
        
        return accessible
    
    def create_permission_matrix(self) -> dict:
        """
        Create a permission matrix for documentation/debugging
        """
        matrix = {
            'roles': {
                UserRole.ADMIN.value: {
                    'description': 'Full system access',
                    'permissions': ['read', 'write', 'delete', 'admin'],
                    'restrictions': 'None'
                },
                UserRole.UPLOADER.value: {
                    'description': 'Upload and manage own files',
                    'permissions': ['read', 'write', 'delete'],
                    'restrictions': 'Own files and upload areas only'
                },
                UserRole.VIEWER.value: {
                    'description': 'Read-only access to shared content',
                    'permissions': ['read'],
                    'restrictions': 'Shared and upload areas only'
                }
            },
            'resources': {
                'uploads/*': {
                    UserRole.ADMIN.value: ['read', 'write', 'delete'],
                    UserRole.UPLOADER.value: ['read', 'write', 'delete'],
                    UserRole.VIEWER.value: ['read']
                },
                'shared/*': {
                    UserRole.ADMIN.value: ['read', 'write', 'delete'],
                    UserRole.UPLOADER.value: ['read', 'write'],
                    UserRole.VIEWER.value: ['read']
                },
                'users/{user_id}/*': {
                    UserRole.ADMIN.value: ['read', 'write', 'delete'],
                    'owner': ['read', 'write', 'delete'],
                    'others': []
                },
                'admin/*': {
                    UserRole.ADMIN.value: ['read', 'write', 'delete']
                }
            }
        }
        
        return matrix

# Global security context instance
security_context = SecurityContext()

# Convenience functions for common operations
def require_admin(func: Callable):
    """Decorator to require admin role"""
    auth_middleware = AuthMiddleware(UserManager())  # You'd inject this properly
    return auth_middleware.require_role(UserRole.ADMIN)(func)

def require_uploader_or_admin(func: Callable):
    """Decorator to require uploader or admin role"""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            session = kwargs.get('session')
            if not session:
                raise PermissionError("Authentication required")
            
            if session.role not in [UserRole.ADMIN, UserRole.UPLOADER]:
                raise PermissionError("Uploader or Admin role required")
            
            return func(*args, **kwargs)
        return wrapper
    return decorator(func)

def get_current_user_id() -> Optional[str]:
    """Get current user ID from security context"""
    return security_context.get_user_id()

def get_current_user_role() -> Optional[UserRole]:
    """Get current user role from security context"""
    return security_context.get_user_role()

def is_admin() -> bool:
    """Check if current user is admin"""
    return security_context.has_role(UserRole.ADMIN)

def can_access_resource(resource: str, action: str) -> bool:
    """Check if current user can access resource"""
    session = security_context.get_session()
    if not session:
        return False
    
    rbac = RoleBasedAccessControl(UserManager())  # You'd inject this properly
    return rbac.check_resource_permission(session, resource, action)