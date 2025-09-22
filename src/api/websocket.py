from fastapi import WebSocket, WebSocketDisconnect, APIRouter, Depends, HTTPException, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import List, Dict, Set
import asyncio
import json
from datetime import datetime, timezone

from src.security.user_manager import UserSession
from .shared import user_manager, auth_middleware

router = APIRouter()

# Global instances
security = HTTPBearer()

class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}  # client_id -> websocket
        self.user_connections: Dict[str, Set[str]] = {}  # user_id -> set of client_ids
        

    async def connect(self, websocket: WebSocket, client_id: str, user_session: UserSession):
        await websocket.accept()
        self.active_connections[client_id] = websocket
        
        # Track user connections
        if user_session.user_id not in self.user_connections:
            self.user_connections[user_session.user_id] = set()
        self.user_connections[user_session.user_id].add(client_id)
        
        # Send welcome message
        await self.send_personal_message({
            "type": "connection_established",
            "client_id": client_id,
            "user_id": user_session.user_id,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }, client_id)

    def disconnect(self, client_id: str):
        if client_id in self.active_connections:
            del self.active_connections[client_id]
        
        # Remove from user connections
        for user_id, client_ids in self.user_connections.items():
            client_ids.discard(client_id)
            if not client_ids:
                del self.user_connections[user_id]
        
        

    async def send_personal_message(self, message: dict, client_id: str):
        if client_id in self.active_connections:
            try:
                await self.active_connections[client_id].send_text(json.dumps(message))
            except:
                # Connection might be closed, remove it
                self.disconnect(client_id)

    async def send_to_user(self, message: dict, user_id: str):
        """Send message to all connections for a specific user"""
        if user_id in self.user_connections:
            for client_id in self.user_connections[user_id].copy():
                await self.send_personal_message(message, client_id)

    

manager = ConnectionManager()

# Authentication dependency for websockets
async def get_user_from_token(token: str) -> UserSession:
    """Extract and validate user from token"""
    session = auth_middleware.authenticate_request(token)
    if not session:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return session

@router.websocket("/{client_id}")
async def websocket_endpoint(websocket: WebSocket, client_id: str, token: str = Query(...)):
    # Authenticate WebSocket connection
    try:
        session = auth_middleware.authenticate_request(token)
        if not session:
            await websocket.close(code=4001, reason="Authentication failed")
            return
        
        await websocket.accept()
        
        # Add to active connections
        await manager.connect(websocket, client_id, session)
        
        try:
            while True:
                # Keep connection alive and handle messages
                data = await websocket.receive_text()
                message = json.loads(data)
                
                # Handle different message types
                if message.get("type") == "ping":
                    await websocket.send_text(json.dumps({"type": "pong"}))
                
        except WebSocketDisconnect:
            manager.disconnect(client_id)
        except Exception as e:
            print(f"WebSocket error: {e}")
            manager.disconnect(client_id)
            
    except Exception as e:
        await websocket.close(code=4000, reason=f"Connection error: {str(e)}")


