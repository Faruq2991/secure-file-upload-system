import os
import mimetypes
import magic  # python-magic library  # pyright: ignore[reportMissingImports]
from typing import List, Dict, Tuple, Optional
import hashlib
from pathlib import Path

class FileValidator:
    """
    File validation and security checking
    """
    
    # Default allowed file types
    DEFAULT_ALLOWED_TYPES = [
        'text/plain',
        'text/csv',
        'application/pdf',
        'application/msword',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'application/vnd.ms-excel',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'image/jpeg',
        'image/png',
        'image/gif',
        'image/webp',
        'application/zip',
        'application/x-zip-compressed',
        'application/json',
        'application/xml',
        'video/mp4'
    ]
    
    # File extensions for double-checking
    SAFE_EXTENSIONS = {
        '.txt', '.csv', '.pdf', '.doc', '.docx', '.xls', '.xlsx',
        '.jpg', '.jpeg', '.png', '.gif', '.webp', '.zip', '.json', '.xml', '.mp4'
    }
    
    def __init__(self, max_file_size: int = 5 * 1024 * 1024 * 1024,  # 5GB
                 allowed_types: List[str] = None):
        self.max_file_size = max_file_size
        self.allowed_types = allowed_types or self.DEFAULT_ALLOWED_TYPES
        
        # Try to initialize python-magic
        try:
            self.magic_mime = magic.Magic(mime=True)
            self.magic_available = True
        except Exception:
            print("⚠️  python-magic not available, using mimetypes only")
            self.magic_available = False
    
    def validate_file(self, file_path: str) -> Dict[str, any]:
        """
        Comprehensive file validation
        """
        validation_result = {
            'valid': False,
            'file_path': file_path,
            'file_size': 0,
            'content_type': None,
            'extension': None,
            'file_hash': None,
            'errors': [],
            'warnings': []
        }
        
        try:
            # Check if file exists
            if not os.path.exists(file_path):
                validation_result['errors'].append(f"File does not exist: {file_path}")
                return validation_result
            
            # Get file info
            file_size = os.path.getsize(file_path)
            file_ext = Path(file_path).suffix.lower()
            
            validation_result['file_size'] = file_size
            validation_result['extension'] = file_ext
            
            # Check file size
            if file_size == 0:
                validation_result['errors'].append("File is empty")
                return validation_result
            
            if file_size > self.max_file_size:
                validation_result['errors'].append(
                    f"File too large: {file_size} bytes (max: {self.max_file_size})"
                )
                return validation_result
            
            # Detect content type
            content_type = self._detect_content_type(file_path)
            validation_result['content_type'] = content_type
            
            # Validate content type
            if content_type not in self.allowed_types:
                validation_result['errors'].append(
                    f"File type not allowed: {content_type}"
                )
                return validation_result
            
            # Check file extension
            if file_ext not in self.SAFE_EXTENSIONS:
                validation_result['warnings'].append(
                    f"Extension '{file_ext}' not in safe extensions list"
                )
            
            # Calculate file hash
            try:
                file_hash = self._calculate_file_hash(file_path)
                validation_result['file_hash'] = file_hash
            except Exception as e:
                validation_result['warnings'].append(f"Could not calculate file hash: {e}")
            
            # Additional security checks
            security_issues = self._security_scan(file_path, content_type)
            if security_issues:
                validation_result['warnings'].extend(security_issues)
            
            # If we get here, validation passed
            validation_result['valid'] = True
            
        except Exception as e:
            validation_result['errors'].append(f"Validation error: {e}")
        
        return validation_result
    
    def _detect_content_type(self, file_path: str) -> str:
        """Detect file content type using multiple methods"""
        
        content_type = None
        
        # Method 1: Use python-magic if available
        if self.magic_available:
            try:
                content_type = self.magic_mime.from_file(file_path)
            except Exception as e:
                print(f"  ⚠️  Magic detection failed: {e}")
        
        # Method 2: Use mimetypes as fallback
        if not content_type:
            content_type, _ = mimetypes.guess_type(file_path)
        
        # Method 3: Default based on extension
        if not content_type:
            ext = Path(file_path).suffix.lower()
            extension_map = {
                '.txt': 'text/plain',
                '.pdf': 'application/pdf',
                '.jpg': 'image/jpeg',
                '.jpeg': 'image/jpeg',
                '.png': 'image/png',
                '.zip': 'application/zip'
            }
            content_type = extension_map.get(ext, 'application/octet-stream')
        
        return content_type
    
    def _calculate_file_hash(self, file_path: str) -> str:
        """Calculate SHA-256 hash of file"""
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                sha256_hash.update(chunk)
        return sha256_hash.hexdigest()
    
    def _security_scan(self, file_path: str, content_type: str) -> List[str]:
        """Basic security scanning"""
        issues = []
        
        # Check for suspicious file names
        filename = os.path.basename(file_path)
        suspicious_patterns = ['.exe', '.bat', '.cmd', '.scr', '.vbs', '.js']
        
        for pattern in suspicious_patterns:
            if pattern in filename.lower():
                issues.append(f"Suspicious file pattern detected: {pattern}")
        
        # Check file size vs content type expectations
        file_size = os.path.getsize(file_path)
        
        if content_type.startswith('text/') and file_size > 100 * 1024 * 1024:  # 100MB
            issues.append("Text file unusually large")
        
        if content_type.startswith('image/') and file_size > 50 * 1024 * 1024:  # 50MB
            issues.append("Image file unusually large")
        
        return issues
    
    def validate_multiple_files(self, file_paths: List[str]) -> Dict[str, Dict[str, any]]:
        """Validate multiple files"""
        results = {}
        
        for file_path in file_paths:
            results[file_path] = self.validate_file(file_path)
        
        return results
    
    def get_allowed_types(self) -> List[str]:
        """Get list of allowed content types"""
        return self.allowed_types.copy()
    
    def add_allowed_type(self, content_type: str):
        """Add a new allowed content type"""
        if content_type not in self.allowed_types:
            self.allowed_types.append(content_type)
    
    def remove_allowed_type(self, content_type: str):
        """Remove an allowed content type"""
        if content_type in self.allowed_types:
            self.allowed_types.remove(content_type)