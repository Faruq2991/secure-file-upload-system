import os
import pickle
from typing import Dict, Optional, List
from datetime import datetime, timedelta

# Assuming UploadSession is defined in multipart_upload_manager.py
# This might need adjustment based on actual project structure.
from src.upload_service.multipart_upload_manager import UploadSession

class UploadSessionStorage:
    """
    Handles persistent storage for upload sessions to enable resuming.
    """

    def __init__(self, storage_path: str = "/tmp/upload_sessions"):
        self.storage_path = storage_path
        if not os.path.exists(self.storage_path):
            os.makedirs(self.storage_path)

    def save_session(self, session: UploadSession):
        """
        Save an upload session to a file.
        """
        file_path = os.path.join(self.storage_path, f"{session.upload_id}.session")
        with open(file_path, "wb") as f:
            pickle.dump(session, f)
        print(f"💾 Session saved: {session.upload_id}")

    def load_session(self, upload_id: str) -> Optional[UploadSession]:
        """
        Load an upload session from a file.
        """
        file_path = os.path.join(self.storage_path, f"{upload_id}.session")
        if not os.path.exists(file_path):
            return None
        
        try:
            with open(file_path, "rb") as f:
                session = pickle.load(f)
                print(f"💾 Session loaded: {upload_id}")
                return session
        except (pickle.UnpicklingError, EOFError) as e:
            print(f"⚠️ Error loading session {upload_id}: {e}")
            # Corrupted file, remove it
            os.remove(file_path)
            return None

    def list_sessions(self) -> List[str]:
        """
        List all active upload session IDs.
        """
        return [f.replace(".session", "") for f in os.listdir(self.storage_path) if f.endswith(".session")]

    def delete_session(self, upload_id: str):
        """
        Delete a session file.
        """
        file_path = os.path.join(self.storage_path, f"{upload_id}.session")
        if os.path.exists(file_path):
            os.remove(file_path)
            print(f"🗑️ Session deleted: {upload_id}")

    def cleanup_sessions(self, max_age_days: int = 7):
        """
        Clean up old session files.
        """
        print("🧹 Cleaning up old sessions...")
        cutoff = datetime.now() - timedelta(days=max_age_days)
        for filename in os.listdir(self.storage_path):
            if not filename.endswith(".session"):
                continue
            
            file_path = os.path.join(self.storage_path, filename)
            try:
                file_mod_time = datetime.fromtimestamp(os.path.getmtime(file_path))
                if file_mod_time < cutoff:
                    os.remove(file_path)
                    print(f"🗑️ Removed old session file: {filename}")
            except OSError as e:
                print(f"⚠️ Error cleaning up session {filename}: {e}")
