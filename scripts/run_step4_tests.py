#!/usr/bin/env python3
import pytest
import sys
import os
import subprocess
import time

def main():
    """
    Runs the comprehensive test suite for Step 4: Multipart Upload.
    """
    # Add the project root to the Python path
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, project_root)

    print("🚀 Starting LocalStack container... 🚀")
    try:
        subprocess.run(["docker-compose", "down"], check=True)
        subprocess.run(["docker-compose", "up", "-d"], check=True)
        print("⏳ Waiting for LocalStack to be ready...")
        time.sleep(10) # Wait for 10 seconds
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        print(f"❌ Failed to start LocalStack: {e}")
        sys.exit(1)

    print("🚀 Setting up S3 buckets... 🚀")
    try:
        subprocess.run(["python3", "scripts/setup_buckets.py", "setup"], check=True)
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        print(f"❌ Failed to set up S3 buckets: {e}")
        sys.exit(1)

    print("🚀 Running Step 4 Test Suite: Multipart Upload 🚀")
    print("🚀 Running Step 4 Test Suite: Multipart Upload 🚀")
    
    # Define the path to the integration tests
    test_path = "tests/integration/test_multipart_upload.py"
    
    # Run pytest on the specified test file
    # -v for verbose output
    # -s to show print statements
    result = pytest.main(["-v", "-s", test_path])
    
    if result == pytest.ExitCode.OK:
        print("\n✅ All Step 4 tests passed successfully!")
    else:
        print(f"\n❌ Some Step 4 tests failed (exit code: {result}).")
        sys.exit(1)

if __name__ == "__main__":
    main()
