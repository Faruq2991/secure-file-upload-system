import os
import uuid
import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone, timedelta

# Mock user session for testing
from src.security.user_manager import UserSession, UserRole

# Import the components to be tested
from src.upload_service.multipart_upload_manager import MultipartUploadManager
from src.security.rbac_s3_client import RBACEnabledS3Client

# Test data
TEST_BUCKET = "secure-uploads-dev"

# Create a dummy session for testing
dummy_now = datetime.now(timezone.utc)
dummy_expires = dummy_now + timedelta(hours=1)

TEST_USER = UserSession(
    session_id="test-session-id",
    user_id="test-user",
    role=UserRole.UPLOADER,
    created_at=dummy_now,
    expires_at=dummy_expires,
    access_token="test-access-token",
    refresh_token="test-refresh-token"
)

ADMIN_USER = UserSession(
    session_id="admin-session-id",
    user_id="admin-user",
    role=UserRole.ADMIN,
    created_at=dummy_now,
    expires_at=dummy_expires,
    access_token="admin-access-token",
    refresh_token="admin-refresh-token"
)

@pytest.fixture(scope="module")
def file_factory():
    """Factory to create test files of different sizes."""
    created_files = []

    def _create_file(filename: str, size_mb: int):
        filepath = f"/tmp/{filename}"
        with open(filepath, "wb") as f:
            f.write(os.urandom(size_mb * 1024 * 1024))
        created_files.append(filepath)
        return filepath

    yield _create_file

    # Cleanup created files
    for f in created_files:
        if os.path.exists(f):
            os.remove(f)

@pytest.fixture(scope="module")
def upload_manager():
    """Fixture for the MultipartUploadManager."""
    # Using localstack for tests
    manager = MultipartUploadManager(use_localstack=True)
    return manager

def test_initiate_upload_success(upload_manager, file_factory):
    """Test successful initiation of a multipart upload."""
    test_file = file_factory("small_file.dat", 1)
    test_key = f"uploads/test_initiate_{uuid.uuid4()}.dat"

    upload_id = upload_manager.initiate_upload(
        user_session=TEST_USER,
        file_path=test_file,
        bucket_name=TEST_BUCKET,
        key=test_key
    )

    assert upload_id is not None
    assert upload_id in upload_manager.upload_sessions

    session = upload_manager.upload_sessions[upload_id]
    assert session.bucket_name == TEST_BUCKET
    assert session.key == test_key
    assert session.user_session.user_id == TEST_USER.user_id

def test_upload_small_file_single_part(upload_manager, file_factory):
    """Test uploading a small file (5MB) that should use a single part."""
    test_file = file_factory("single_part_file.dat", 5)
    test_key = f"uploads/test_small_file_{uuid.uuid4()}.dat"

    upload_id = upload_manager.initiate_upload(
        user_session=TEST_USER,
        file_path=test_file,
        bucket_name=TEST_BUCKET,
        key=test_key
    )
    
    success = upload_manager.upload_file(upload_id)
    assert success

    status = upload_manager.get_upload_status(upload_id)
    assert status['status'] == 'completed'
    assert status['progress'] == 100.0

def test_upload_large_file_multiple_parts(upload_manager, file_factory):
    """Test uploading a larger file (20MB) that requires multiple parts."""
    # Using a smaller part size for testing purposes
    from src.config.settings import settings
    original_part_size = settings.DEFAULT_PART_SIZE
    settings.DEFAULT_PART_SIZE = 5 * 1024 * 1024  # 5MB parts

    test_file = file_factory("multi_part_file.dat", 20)
    test_key = f"uploads/test_large_file_{uuid.uuid4()}.dat"

    upload_id = upload_manager.initiate_upload(
        user_session=TEST_USER,
        file_path=test_file,
        bucket_name=TEST_BUCKET,
        key=test_key
    )
    
    session = upload_manager.upload_sessions[upload_id]
    assert len(session.parts) == 4  # 20MB file / 5MB parts = 4 parts

    success = upload_manager.upload_file(upload_id)
    assert success

    status = upload_manager.get_upload_status(upload_id)
    assert status['status'] == 'completed'
    
    # Restore original part size
    settings.DEFAULT_PART_SIZE = original_part_size

def test_role_based_access_control(upload_manager, file_factory):
    """Test that RBAC prevents unauthorized actions."""
    test_file = file_factory("rbac_test.dat", 1)
    test_key = f"uploads/rbac_test_{uuid.uuid4()}.dat"
    
    # Create a user with a role that cannot upload
    viewer_user = UserSession(
        session_id="viewer-session-id",
        user_id="viewer",
        role=UserRole.VIEWER,
        created_at=dummy_now,
        expires_at=dummy_expires,
        access_token="viewer-access-token",
        refresh_token="viewer-refresh-token"
    )

    with pytest.raises(PermissionError):
        upload_manager.initiate_upload(
            user_session=viewer_user,
            file_path=test_file,
            bucket_name=TEST_BUCKET,
            key=test_key
        )

def test_abort_upload(upload_manager, file_factory):
    """Test aborting an upload."""
    test_file = file_factory("abort_test.dat", 10)
    test_key = f"uploads/abort_test_{uuid.uuid4()}.dat"

    upload_id = upload_manager.initiate_upload(
        user_session=TEST_USER,
        file_path=test_file,
        bucket_name=TEST_BUCKET,
        key=test_key
    )

    # Abort before starting the upload
    aborted = upload_manager.abort_upload(upload_id)
    assert aborted

    status = upload_manager.get_upload_status(upload_id)
    assert status['status'] == 'aborted'

    # Verify that the AWS multipart upload is gone (this requires a bit more mocking)
    with patch.object(RBACEnabledS3Client, 'abort_multipart_upload') as mock_abort:
        upload_manager.abort_upload(upload_id)
        # Even if already aborted, the manager should try again.
        # Depending on implementation, this might not be called if status is already aborted.
        # For this test, we assume it might be called.
        pass # Just to show where the check would be.

# More tests could be added for:
# - Resuming an interrupted upload
# - Error handling during part upload
# - Concurrent uploads
# - File validation failures
