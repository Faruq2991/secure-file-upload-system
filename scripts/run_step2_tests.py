#!/usr/bin/env python3
"""
Step 2 comprehensive test runner
"""

import sys
import subprocess
from pathlib import Path

def run_bucket_setup():
    """Set up development buckets"""
    print("🔧 Setting up development buckets...")
    
    try:
        result = subprocess.run([
            sys.executable, 
            'scripts/setup_buckets.py', 
            'setup'
        ], capture_output=True, text=True)
        
        if result.returncode == 0:
            print("✅ Bucket setup successful")
            print(result.stdout)
            return True
        else:
            print("❌ Bucket setup failed")
            print(result.stderr)
            return False
            
    except Exception as e:
        print(f"❌ Error running bucket setup: {e}")
        return False

def run_integration_tests():
    """Run S3 integration tests"""
    print("🧪 Running S3 integration tests...")
    
    try:
        result = subprocess.run([
            sys.executable,
            'tests/integration/test_s3_operations.py'
        ], capture_output=True, text=True)
        
        if result.returncode == 0:
            print("✅ Integration tests passed")
            print(result.stdout)
            return True
        else:
            print("❌ Integration tests failed")
            print(result.stderr)
            return False
            
    except Exception as e:
        print(f"❌ Error running integration tests: {e}")
        return False

def verify_step2_completion():
    """Verify Step 2 is fully complete"""
    print("🔍 Verifying Step 2 completion...")
    
    # Check if required files exist
    required_files = [
        'src/upload_service/s3_manager.py',
        'src/security/file_validator.py',
        'src/config/settings.py',
        'scripts/setup_buckets.py',
        'tests/integration/test_s3_operations.py'
    ]
    
    missing_files = []
    for file_path in required_files:
        if not Path(file_path).exists():
            missing_files.append(file_path)
    
    if missing_files:
        print(f"❌ Missing required files: {missing_files}")
        return False
    
    print("✅ All required files present")
    return True

def main():
    """Main test runner for Step 2"""
    print("🚀 Step 2: S3 Bucket Setup and Basic Operations")
    print("=" * 50)
    
    tests = [
        ("File Structure Verification", verify_step2_completion),
        ("Bucket Setup", run_bucket_setup),
        ("Integration Tests", run_integration_tests)
    ]
    
    results = []
    
    for test_name, test_func in tests:
        print(f"\n📝 Running: {test_name}")
        result = test_func()
        results.append(result)
        
        if result:
            print(f"✅ {test_name}: PASSED")
        else:
            print(f"❌ {test_name}: FAILED")
    
    # Summary
    passed = sum(results)
    total = len(results)
    
    print(f"\n📊 Step 2 Summary")
    print("=" * 20)
    print(f"✅ Passed: {passed}/{total}")
    print(f"❌ Failed: {total - passed}/{total}")
    
    if passed == total:
        print("\n🎉 Step 2 Complete!")
        print("✅ S3 buckets configured and tested")
        print("✅ Basic file operations working")
        print("✅ File validation implemented") 
        print("✅ Security policies in place")
        print("🚀 Ready for Step 3: IAM and Access Control")
        return True
    else:
        print("\n⚠️  Step 2 incomplete - fix failing tests before proceeding")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)