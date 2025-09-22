from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from typing import Optional, List

from src.security.auth_middleware import AuthMiddleware
from src.security.user_manager import UserSession, UserManager
from src.upload_service.multipart_upload_manager import MultipartUploadManager
from src.monitoring.upload_tracker import UploadProgressTracker

router = APIRouter()

# In a real application, these would be managed as singletons
upload_manager = MultipartUploadManager()
progress_tracker = UploadProgressTracker()
user_manager = UserManager()
auth_middleware = AuthMiddleware(user_manager)
security = HTTPBearer()

# Authentication dependency
async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    """Get current authenticated user"""
    session = auth_middleware.authenticate_request(credentials.credentials)
    if not session:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return session

@router.post("/uploads", status_code=201)
def create_upload(
    file: UploadFile = File(...),
    bucket_name: str = Form(...),
    key: str = Form(...),
    user: UserSession = Depends(get_current_user)
):
    """
    Initiate a new multipart upload.
    """
    # Save the uploaded file temporarily to get its path
    # In a production system, you might stream this to a temporary location
    # or handle it in memory if files are small enough.
    temp_file_path = f"/tmp/{file.filename}"
    with open(temp_file_path, "wb") as buffer:
        buffer.write(file.file.read())

    try:
        upload_id = upload_manager.initiate_upload(
            user_session=user,
            file_path=temp_file_path,
            bucket_name=bucket_name,
            key=key,
            metadata={"filename": file.filename}
        )
        # Start the upload in the background
        upload_manager.executor.submit(upload_manager.upload_file, upload_id)
        return {"upload_id": upload_id, "message": "Upload initiated."}
    except (PermissionError, ValueError) as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to initiate upload: {e}")


@router.get("/uploads/{upload_id}")
def get_upload_status(upload_id: str, user: UserSession = Depends(get_current_user)):
    """
    Get the status of an upload.
    """
    status = upload_manager.get_upload_status(upload_id)
    if not status:
        raise HTTPException(status_code=404, detail="Upload not found.")

    # Basic authorization check
    if status['metadata']['user-id'] != user.user_id and user.role.value != 'admin':
        raise HTTPException(status_code=403, detail="Not authorized to view this upload.")

    return status

@router.delete("/uploads/{upload_id}", status_code=204)
def cancel_upload(upload_id: str, user: UserSession = Depends(get_current_user)):
    """
    Cancel (abort) an upload.
    """
    status = upload_manager.get_upload_status(upload_id)
    if not status:
        raise HTTPException(status_code=404, detail="Upload not found.")

    if status['metadata']['user-id'] != user.user_id and user.role.value != 'admin':
        raise HTTPException(status_code=403, detail="Not authorized to cancel this upload.")

    if not upload_manager.abort_upload(upload_id):
        raise HTTPException(status_code=500, detail="Failed to abort upload.")
    
    return {}

@router.post("/uploads/{upload_id}/resume")
def resume_upload(upload_id: str, user: UserSession = Depends(get_current_user)):
    """
    Resume a paused upload.
    """
    status = upload_manager.get_upload_status(upload_id)
    if not status:
        raise HTTPException(status_code=404, detail="Upload not found.")

    if status['metadata']['user-id'] != user.user_id and user.role.value != 'admin':
        raise HTTPException(status_code=403, detail="Not authorized to resume this upload.")

    if upload_manager.resume_upload(upload_id):
        return {"message": "Upload resumed."}
    else:
        raise HTTPException(status_code=400, detail="Upload is not in a pausable state or failed to resume.")

@router.get("/uploads")
def list_uploads(user: UserSession = Depends(get_current_user)):
    """
    List all uploads for the current user. Admins can see all uploads.
    """
    return upload_manager.list_uploads(user_session=user)
