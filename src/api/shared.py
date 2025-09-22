from ..security.user_manager import UserManager
from ..security.auth_middleware import AuthMiddleware

user_manager = UserManager()
auth_middleware = AuthMiddleware(user_manager)
