from fastapi import FastAPI, HTTPException, Depends, UploadFile, File, Form, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn
import os
from typing import List, Optional, Dict, Any
import tempfile
import asyncio
import json
from datetime import datetime, timezone
from contextlib import asynccontextmanager

from ..security.user_manager import UserRole
from ..security.auth_middleware import security_context
from .shared import user_manager, auth_middleware
from ..upload_service.multipart_upload_manager import MultipartUploadManager
from ..config.settings import settings

# Global instances
upload_manager = MultipartUploadManager(use_localstack=settings.USE_LOCALSTACK)

# Security scheme
security = HTTPBearer()

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan management"""
    print("🚀 Starting Secure File Upload API")
    yield
    print("🛑 Shutting down Secure File Upload API")
    upload_manager.shutdown()

# Create FastAPI app
app = FastAPI(
    title="Secure File Upload System",
    description="Enterprise-grade secure file upload system with RBAC",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000", 
        "http://localhost:8080",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:8080",
        "http://172.30.77.52:8000",
        "http://172.30.77.52:3000",
        "http://172.30.77.52:8080",
        "http://127.0.0.1:8001"
    ],  # Frontend URLs
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
if os.path.exists("static"):
    app.mount("/static", StaticFiles(directory="static"), name="static")

# Dashboard router removed

# Include websocket router
from src.api import websocket as websocket_router
# WebSocket routes need to be added directly to the app
app.include_router(websocket_router.router, prefix="/ws", tags=["websockets"])



# Authentication dependency
async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get current authenticated user"""
    session = auth_middleware.authenticate_request(credentials.credentials)
    if not session:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    
    # Set security context
    security_context.set_session(session)
    return session

# Optional authentication (for some endpoints)
async def get_current_user_optional(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)):
    """Get current user if authenticated, None otherwise"""
    if not credentials:
        return None
    return await get_current_user(credentials)

@app.get("/")
async def root():
    """Root endpoint - serve the frontend"""
    return FileResponse("static/index.html")

@app.get("/api")
async def api_info():
    """API information endpoint"""
    return {
        "message": "Secure File Upload System API",
        "version": "1.0.0",
        "docs": "/docs",
        "status": "online"
    }

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": "2024-01-01T00:00:00Z",
        "services": {
            "api": "online",
            "upload_manager": "online",
            "user_manager": "online",
            "localstack": "online" if settings.USE_LOCALSTACK else "n/a"
        }
    }

# Authentication endpoints
@app.post("/auth/login")
async def login(username: str = Form(...), password: str = Form(...)):
    """User login"""
    try:
        user = user_manager.authenticate_user(username, password)
        if not user:
            raise HTTPException(status_code=401, detail="Invalid credentials")
        
        session = user_manager.create_session(user, duration_hours=8)
        if not session:
            raise HTTPException(status_code=500, detail="Failed to create session")
        
        return {
            "access_token": session.access_token,
            "refresh_token": session.refresh_token,
            "token_type": "bearer",
            "expires_at": session.expires_at.isoformat(),
            "user": {
                "user_id": user.user_id,
                "username": user.username,
                "role": user.role.value
            }
        }
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/auth/refresh")
async def refresh_token(refresh_token: str = Form(...)):
    """Refresh access token"""
    try:
        session = user_manager.refresh_session(refresh_token)
        if not session:
            raise HTTPException(status_code=401, detail="Invalid refresh token")
        
        return {
            "access_token": session.access_token,
            "refresh_token": session.refresh_token,
            "token_type": "bearer",
            "expires_at": session.expires_at.isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/auth/logout")
async def logout(current_user = Depends(get_current_user)):
    """User logout"""
    try:
        success = user_manager.delete_session(current_user.session_id)
        if success:
            return {"message": "Logged out successfully"}
        else:
            raise HTTPException(status_code=500, detail="Logout failed")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# User management endpoints
@app.get("/users/me")
async def get_current_user_info(current_user = Depends(get_current_user)):
    """Get current user information"""
    user = user_manager.get_user(current_user.user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    return {
        "user_id": user.user_id,
        "username": user.username,
        "email": user.email,
        "role": user.role.value,
        "created_at": user.created_at.isoformat(),
        "last_login": user.last_login.isoformat() if user.last_login else None,
        "is_active": user.is_active
    }

@app.get("/users")
async def list_users(current_user = Depends(get_current_user)):
    """List all users (admin only)"""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    users = user_manager.list_users()
    return [
        {
            "user_id": user.user_id,
            "username": user.username,
            "email": user.email,
            "role": user.role.value,
            "created_at": user.created_at.isoformat(),
            "last_login": user.last_login.isoformat() if user.last_login else None,
            "is_active": user.is_active
        }
        for user in users
    ]

@app.post("/users")
async def create_user(
    username: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    role: str = Form(...),
    current_user = Depends(get_current_user)
):
    """Create new user (admin only)"""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    try:
        user_role = UserRole(role)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid role")
    
    user = user_manager.create_user(username, email, password, user_role)
    if not user:
        raise HTTPException(status_code=400, detail="User creation failed")
    
    return {
        "user_id": user.user_id,
        "username": user.username,
        "email": user.email,
        "role": user.role.value,
        "created_at": user.created_at.isoformat()
    }

# Upload endpoints
@app.post("/uploads")
async def create_upload(
    file: UploadFile = File(...),
    bucket: str = Form(default=settings.DEFAULT_BUCKET_NAME),
    key: Optional[str] = Form(default=None),
    metadata: Optional[str] = Form(default=None),
    current_user = Depends(get_current_user)
):
    """Initiate multipart upload"""
    try:
        # Generate key if not provided
        if not key:
            import uuid
            file_extension = os.path.splitext(file.filename)[1] if file.filename else ""
            key = f"uploads/{current_user.user_id}/{uuid.uuid4()}{file_extension}"
        
        # Save uploaded file temporarily
        with tempfile.NamedTemporaryFile(delete=False) as temp_file:
            content = await file.read()
            temp_file.write(content)
            temp_file_path = temp_file.name
        
        # Parse metadata
        upload_metadata = {}
        if metadata:
            try:
                import json
                upload_metadata = json.loads(metadata)
            except:
                pass
        
        upload_metadata.update({
            "original_filename": file.filename,
            "content_type": file.content_type
        })
        
        # Get file size
        file_size = len(content)
        
        # Initiate upload
        upload_id = upload_manager.initiate_upload(
            user_session=current_user,
            file_path=temp_file_path,
            bucket_name=bucket,
            key=key,
            metadata=upload_metadata
        )
        
        # Start upload in background
        asyncio.create_task(upload_file_async(upload_id, temp_file_path))
        
        return {
            "upload_id": upload_id,
            "bucket": bucket,
            "key": key,
            "file_size": file_size,
            "status": "initiated"
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

async def upload_file_async(upload_id: str, temp_file_path: str):
    """Upload file asynchronously"""
    try:
        # Run the blocking upload operation in a thread pool
        import asyncio
        import concurrent.futures
        
        with concurrent.futures.ThreadPoolExecutor() as executor:
            success = await asyncio.get_event_loop().run_in_executor(
                executor, 
                upload_manager.upload_file, 
                upload_id
            )
        
        if success:
            print(f"✅ Upload completed: {upload_id}")
            
        else:
            print(f"❌ Upload failed: {upload_id}")
            
    except Exception as e:
        print(f"❌ Upload error: {e}")
    finally:
        # Cleanup temp file
        try:
            os.unlink(temp_file_path)
        except:
            pass

@app.get("/uploads/{upload_id}")
async def get_upload_status(upload_id: str, current_user = Depends(get_current_user)):
    """Get upload status"""
    status = upload_manager.get_upload_status(upload_id)
    if not status:
        raise HTTPException(status_code=404, detail="Upload not found")
    
    # Check if user owns this upload or is admin
    upload_session = upload_manager.upload_sessions.get(upload_id)
    if upload_session:
        if (upload_session.user_session.user_id != current_user.user_id and 
            current_user.role != UserRole.ADMIN):
            raise HTTPException(status_code=403, detail="Access denied")
    
    return status

@app.get("/uploads")
async def list_uploads(
    status_filter: Optional[str] = None,
    current_user = Depends(get_current_user)
):
    """List uploads for current user"""
    from ..upload_service.multipart_upload_manager import UploadStatus
    
    status_enum = None
    if status_filter:
        try:
            status_enum = UploadStatus(status_filter)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid status filter")
    
    uploads = upload_manager.list_uploads(current_user, status_enum)
    return uploads

@app.post("/uploads/{upload_id}/pause")
async def pause_upload(upload_id: str, current_user = Depends(get_current_user)):
    """Pause upload"""
    # Check ownership
    upload_session = upload_manager.upload_sessions.get(upload_id)
    if not upload_session:
        raise HTTPException(status_code=404, detail="Upload not found")
    
    if (upload_session.user_session.user_id != current_user.user_id and 
        current_user.role != UserRole.ADMIN):
        raise HTTPException(status_code=403, detail="Access denied")
    
    success = upload_manager.pause_upload(upload_id)
    if success:
        return {"message": "Upload paused"}
    else:
        raise HTTPException(status_code=400, detail="Cannot pause upload")

@app.post("/uploads/{upload_id}/resume")
async def resume_upload(upload_id: str, current_user = Depends(get_current_user)):
    """Resume upload"""
    # Check ownership
    upload_session = upload_manager.upload_sessions.get(upload_id)
    if not upload_session:
        raise HTTPException(status_code=404, detail="Upload not found")
    
    if (upload_session.user_session.user_id != current_user.user_id and 
        current_user.role != UserRole.ADMIN):
        raise HTTPException(status_code=403, detail="Access denied")
    
    success = upload_manager.resume_upload(upload_id)
    if success:
        return {"message": "Upload resumed"}
    else:
        raise HTTPException(status_code=400, detail="Cannot resume upload")

@app.delete("/uploads/{upload_id}")
async def abort_upload(upload_id: str, current_user = Depends(get_current_user)):
    """Abort upload"""
    # Check ownership
    upload_session = upload_manager.upload_sessions.get(upload_id)
    if not upload_session:
        raise HTTPException(status_code=404, detail="Upload not found")
    
    if (upload_session.user_session.user_id != current_user.user_id and 
        current_user.role != UserRole.ADMIN):
        raise HTTPException(status_code=403, detail="Access denied")
    
    success = upload_manager.abort_upload(upload_id)
    if success:
        return {"message": "Upload aborted"}
    else:
        raise HTTPException(status_code=400, detail="Failed to abort upload")

# File management endpoints
@app.get("/files")
async def list_files(
    bucket: str = settings.DEFAULT_BUCKET_NAME,
    prefix: str = "",
    current_user = Depends(get_current_user)
):
    """List files in bucket"""
    try:
        s3_client = upload_manager.rbac_s3_client
        objects = s3_client.list_objects(current_user, bucket, prefix)
        
        return [
            {
                "key": obj["Key"],
                "size": obj["Size"],
                "last_modified": obj["LastModified"].isoformat(),
                "etag": obj["ETag"],
                "storage_class": obj.get("StorageClass", "STANDARD")
            }
            for obj in objects
        ]
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/files/download")
async def download_file(
    bucket: str,
    key: str,
    disposition: Optional[str] = "attachment",
    current_user = Depends(get_current_user)
):
    """Download file"""
    try:
        s3_client = upload_manager.rbac_s3_client
        
        url_params = {
            'Bucket': bucket,
            'Key': key
        }
        if disposition == "inline":
            url_params['ResponseContentDisposition'] = 'inline'

        # Generate pre-signed URL
        url = s3_client.generate_presigned_url(
            session=current_user,
            method="get_object",
            bucket=bucket,
            key=key,
            expiration=3600,
            params=url_params
        )
        
        return {"download_url": url}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/files")
async def delete_file(
    bucket: str,
    key: str,
    current_user = Depends(get_current_user)
):
    """Delete file"""
    try:
        s3_client = upload_manager.rbac_s3_client
        success = s3_client.delete_object(current_user, bucket, key)
        
        if success:
            return {"message": "File deleted successfully"}
        else:
            raise HTTPException(status_code=500, detail="Failed to delete file")
            
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Admin endpoints
@app.get("/admin/stats")
async def get_system_stats(current_user = Depends(get_current_user)):
    """Get system statistics (admin only)"""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    return {
        "users": user_manager.get_user_stats(),
        "uploads": upload_manager.get_stats(),
        "system": {
            "environment": settings.ENVIRONMENT,
            "use_localstack": settings.USE_LOCALSTACK,
            "default_bucket": settings.DEFAULT_BUCKET_NAME
        }
    }

@app.post("/admin/cleanup")
async def cleanup_system(current_user = Depends(get_current_user)):
    """Cleanup old uploads and sessions (admin only)"""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    # Cleanup uploads
    uploads_cleaned = upload_manager.cleanup_completed_uploads(hours=24)
    
    # Cleanup sessions
    user_manager.cleanup_expired_sessions()
    
    return {
        "message": "Cleanup completed",
        "uploads_cleaned": uploads_cleaned
    }

# Error handlers
@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail, "status_code": exc.status_code}
    )

@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "status_code": 500}
    )

if __name__ == "__main__":
    uvicorn.run(
        "src.api.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
        log_level="info" if settings.DEBUG else "warning"
    )