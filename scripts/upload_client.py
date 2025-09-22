#!/usr/bin/env python3
import argparse
import requests
import os
import sys
from typing import Dict, Any

# In a real-world scenario, you'd use a proper config file
# or environment variables for the API base URL.
API_BASE_URL = "http://127.0.0.1:8000" 
# This should be a token obtained from your authentication system
AUTH_TOKEN = "your_jwt_token_here" 

def get_auth_headers() -> Dict[str, str]:
    """Returns authentication headers."""
    return {"Authorization": f"Bearer {AUTH_TOKEN}"}

def upload_file(file_path: str, bucket: str, key: str):
    """
    Uploads a file to the specified bucket and key.
    """
    if not os.path.exists(file_path):
        print(f"Error: File not found at {file_path}", file=sys.stderr)
        sys.exit(1)

    url = f"{API_BASE_URL}/uploads"
    
    with open(file_path, "rb") as f:
        files = {"file": (os.path.basename(file_path), f, "application/octet-stream")}
        data = {"bucket_name": bucket, "key": key}
        
        print(f"🚀 Uploading {file_path} to s3://{bucket}/{key}...")
        
        try:
            response = requests.post(url, files=files, data=data, headers=get_auth_headers())
            response.raise_for_status()
            
            result = response.json()
            upload_id = result.get("upload_id")
            
            print(f"✅ Upload initiated successfully!")
            print(f"   Upload ID: {upload_id}")
            
            # Here you could implement a loop to check the status
            check_status(upload_id)

        except requests.exceptions.RequestException as e:
            print(f"❌ Upload failed: {e}", file=sys.stderr)
            if e.response is not None:
                print(f"   Response: {e.response.text}", file=sys.stderr)
            sys.exit(1)

def resume_upload(upload_id: str):
    """
    Resumes a paused upload.
    """
    url = f"{API_BASE_URL}/uploads/{upload_id}/resume"
    print(f"▶️ Resuming upload: {upload_id}...")
    
    try:
        response = requests.post(url, headers=get_auth_headers())
        response.raise_for_status()
        print("✅ Upload resumed.")
    except requests.exceptions.RequestException as e:
        print(f"❌ Failed to resume upload: {e}", file=sys.stderr)
        if e.response is not None:
            print(f"   Response: {e.response.text}", file=sys.stderr)
        sys.exit(1)

def check_status(upload_id: str):
    """
    Checks the status of an upload.
    """
    url = f"{API_BASE_URL}/uploads/{upload_id}"
    print(f"📊 Checking status for upload: {upload_id}...")
    
    try:
        response = requests.get(url, headers=get_auth_headers())
        response.raise_for_status()
        
        status = response.json()
        
        print("--- Upload Status ---")
        for key, value in status.items():
            print(f"{key:<20}: {value}")
        print("---------------------")

    except requests.exceptions.RequestException as e:
        print(f"❌ Failed to get status: {e}", file=sys.stderr)
        if e.response is not None:
            print(f"   Response: {e.response.text}", file=sys.stderr)
        sys.exit(1)

def list_uploads():
    """
    Lists all uploads for the user.
    """
    url = f"{API_BASE_URL}/uploads"
    print("📋 Listing your uploads...")
    
    try:
        response = requests.get(url, headers=get_auth_headers())
        response.raise_for_status()
        
        uploads = response.json()
        
        if not uploads:
            print("No uploads found.")
            return
            
        print(f"Found {len(uploads)} uploads:")
        for upload in uploads:
            print(f"  - ID: {upload['upload_id']}, Status: {upload['status']}, "
                  f"File: s3://{upload['bucket_name']}/{upload['key']}")

    except requests.exceptions.RequestException as e:
        print(f"❌ Failed to list uploads: {e}", file=sys.stderr)
        if e.response is not None:
            print(f"   Response: {e.response.text}", file=sys.stderr)
        sys.exit(1)

def main():
    """
    Main function to handle command-line arguments.
    """
    parser = argparse.ArgumentParser(description="CLI tool for managing file uploads.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Upload command
    upload_parser = subparsers.add_parser("upload", help="Upload a file.")
    upload_parser.add_argument("file_path", help="The local path to the file to upload.")
    upload_parser.add_argument("bucket", help="The S3 bucket to upload to.")
    upload_parser.add_argument("key", help="The S3 key (path) for the uploaded file.")

    # Resume command
    resume_parser = subparsers.add_parser("resume", help="Resume a paused upload.")
    resume_parser.add_argument("upload_id", help="The ID of the upload to resume.")

    # Status command
    status_parser = subparsers.add_parser("status", help="Check the status of an upload.")
    status_parser.add_argument("upload_id", help="The ID of the upload to check.")
    
    # List command
    list_parser = subparsers.add_parser("list", help="List all uploads.")

    args = parser.parse_args()

    if args.command == "upload":
        upload_file(args.file_path, args.bucket, args.key)
    elif args.command == "resume":
        resume_upload(args.upload_id)
    elif args.command == "status":
        check_status(args.upload_id)
    elif args.command == "list":
        list_uploads()

if __name__ == "__main__":
    main()
