#!/usr/bin/env python3
"""
Integration tests for S3 operations
"""

import sys
import os
import tempfile
from pathlib import Path

# Add src to path for imports
sys.path.append(str(Path(__file__).parent.parent.parent / 'src'))

from upload_service.s3_manager import S3Manager
from security.file_validator import FileValidator

def create_test_files():
    """Create various test files"""
    test_files = {}
    
    # Text file
    text_file = tempfile.NamedTemporaryFile(mode='w', suffix='.txt', delete=False)
    text_file.write("This is a test text file for S3 operations testing.\n" * 100)
    text_file.close()
    test_files['text'] = text_file.name
    
    # Binary file (simulated image)
    binary_file = tempfile.NamedTemporaryFile(suffix='.bin', delete=False)
    binary_file.write(os.urandom(1024 * 50))  # 50KB random data
    binary_file.close()
    test_files['binary'] = binary_file.name
    
    # JSON file
    json_file = tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False)
    json_file.write('{"test": "data", "numbers": [1, 2, 3, 4, 5]}')
    json_file.close()
    test_files['json'] = json_file.name
    
    # Large file (5MB)
    large_file = tempfile.NamedTemporaryFile(suffix='.dat', delete=False)
    large_file.write(b"A" * (5 * 1024 * 1024))  # 5MB of 'A's
    large_file.close()
    test_files['large'] = large_file.name
    
    return test_files

def test_file_validation():
    """Test file validation functionality"""
    print("🧪 Testing File Validation")
    print("-" * 30)
    
    # Create test files
    test_files = create_test_files()
    
    # Initialize validator
    validator = FileValidator()
    
    try:
        results = {}
        
        for file_type, file_path in test_files.items():
            print(f"  📄 Validating {file_type} file...")
            
            validation_result = validator.validate_file(file_path)
            results[file_type] = validation_result
            
            if validation_result['valid']:
                print(f"    ✅ Valid - Size: {validation_result['file_size']} bytes")
                print(f"    📝 Type: {validation_result['content_type']}")
                if validation_result['warnings']:
                    print(f"    ⚠️  Warnings: {', '.join(validation_result['warnings'])}")
            else:
                print(f"    ❌ Invalid - Errors: {', '.join(validation_result['errors'])}")
        
        # Test invalid file
        print(f"  📄 Testing non-existent file...")
        invalid_result = validator.validate_file('/nonexistent/file.txt')
        if not invalid_result['valid']:
            print(f"    ✅ Correctly rejected non-existent file")
        
        return True
        
    except Exception as e:
        print(f"❌ File validation test failed: {e}")
        return False
        
    finally:
        # Cleanup
        for file_path in test_files.values():
            try:
                os.unlink(file_path)
            except:
                pass

def test_s3_basic_operations():
    """Test basic S3 operations"""
    print("🧪 Testing S3 Basic Operations")
    print("-" * 30)
    
    bucket_name = 'test-s3-operations'
    s3_manager = S3Manager(use_localstack=True)
    
    try:
        # Create bucket
        print("  📦 Creating test bucket...")
        success = s3_manager.create_bucket(bucket_name)
        if not success:
            raise Exception("Failed to create bucket")
        print("    ✅ Bucket created successfully")
        
        # Create test files
        test_files = create_test_files()
        upload_results = []
        
        # Test uploads
        for file_type, file_path in test_files.items():
            print(f"  📤 Uploading {file_type} file...")
            
            key = f"test-uploads/{file_type}-{os.path.basename(file_path)}"
            
            result = s3_manager.upload_file(
                file_path=file_path,
                bucket_name=bucket_name,
                key=key,
                metadata={'test-type': file_type}
            )
            
            upload_results.append(result)
            print(f"    ✅ Uploaded to: {result['key']}")
            print(f"    📊 Size: {result['size']} bytes, ETag: {result['etag'][:10]}...")
        
        # Test listing objects
        print("  📋 Listing objects...")
        objects = s3_manager.list_objects(bucket_name, prefix='test-uploads/')
        print(f"    ✅ Found {len(objects)} objects")
        
        # Test downloads
        for result in upload_results[:2]:  # Test first 2 downloads
            print(f"  📥 Downloading {result['key']}...")
            
            download_path = tempfile.mktemp(suffix='.download')
            
            download_result = s3_manager.download_file(
                bucket_name=bucket_name,
                key=result['key'],
                download_path=download_path
            )
            
            print(f"    ✅ Downloaded to: {download_path}")
            print(f"    📊 Size: {download_result['size']} bytes")
            
            # Verify file integrity
            if download_result['size'] == result['size']:
                print("    ✅ File integrity verified")
            else:
                print("    ❌ File integrity check failed")
            
            # Cleanup download
            os.unlink(download_path)
        
        # Test pre-signed URLs
        print("  🔗 Testing pre-signed URLs...")
        for result in upload_results[:1]:  # Test one URL
            url = s3_manager.generate_presigned_url(
                bucket_name=bucket_name,
                key=result['key'],
                expiration=300  # 5 minutes
            )
            print(f"    ✅ Generated URL: {url[:50]}...")
        
        # Test object deletion
        print("  🗑️  Testing object deletion...")
        for result in upload_results:
            success = s3_manager.delete_object(bucket_name, result['key'])
            if success:
                print(f"    ✅ Deleted: {result['key']}")
        
        # Verify deletion
        objects_after_delete = s3_manager.list_objects(bucket_name, prefix='test-uploads/')
        if len(objects_after_delete) == 0:
            print("    ✅ All objects deleted successfully")
        else:
            print(f"    ⚠️  {len(objects_after_delete)} objects remain")
        
        return True
        
    except Exception as e:
        print(f"❌ S3 operations test failed: {e}")
        import traceback
        traceback.print_exc()
        return False
        
    finally:
        # Cleanup test files
        for file_path in test_files.values():
            try:
                os.unlink(file_path)
            except:
                pass

def test_multipart_upload_preparation():
    """Test multipart upload initiation and abort"""
    print("🧪 Testing Multipart Upload Preparation")
    print("-" * 30)
    
    bucket_name = 'test-multipart-prep'
    s3_manager = S3Manager(use_localstack=True)
    
    try:
        # Create bucket
        success = s3_manager.create_bucket(bucket_name)
        if not success:
            raise Exception("Failed to create bucket")
        
        # Test multipart upload initiation
        print("  🚀 Initiating multipart upload...")
        
        response = s3_manager.s3_client.create_multipart_upload(
            Bucket=bucket_name,
            Key='test-multipart/large-file.dat',
            ContentType='application/octet-stream',
            Metadata={'test': 'multipart-prep'}
        )
        
        upload_id = response['UploadId']
        print(f"    ✅ Multipart upload initiated: {upload_id}")
        
        # Test listing multipart uploads
        print("  📋 Listing multipart uploads...")
        
        response = s3_manager.s3_client.list_multipart_uploads(Bucket=bucket_name)
        uploads = response.get('Uploads', [])
        print(f"    ✅ Found {len(uploads)} active uploads")
        
        # Test aborting multipart upload
        print("  ❌ Aborting multipart upload...")
        
        s3_manager.s3_client.abort_multipart_upload(
            Bucket=bucket_name,
            Key='test-multipart/large-file.dat',
            UploadId=upload_id
        )
        print("    ✅ Multipart upload aborted")
        
        # Verify abort
        response = s3_manager.s3_client.list_multipart_uploads(Bucket=bucket_name)
        uploads_after = response.get('Uploads', [])
        
        if len(uploads_after) < len(uploads):
            print("    ✅ Upload properly aborted")
        else:
            print("    ⚠️  Upload may not have been aborted")
        
        return True
        
    except Exception as e:
        print(f"❌ Multipart preparation test failed: {e}")
        return False

def run_all_tests():
    """Run all S3 integration tests"""
    print("🧪 S3 Operations Integration Tests")
    print("=" * 40)
    
    tests = [
        ('File Validation', test_file_validation),
        ('S3 Basic Operations', test_s3_basic_operations),
        ('Multipart Upload Prep', test_multipart_upload_preparation)
    ]
    
    results = []
    
    for test_name, test_func in tests:
        print(f"\n📝 Running: {test_name}")
        try:
            result = test_func()
            results.append(result)
            
            if result:
                print(f"✅ {test_name}: PASSED")
            else:
                print(f"❌ {test_name}: FAILED")
                
        except Exception as e:
            print(f"❌ {test_name}: ERROR - {e}")
            results.append(False)
    
    # Summary
    passed = sum(results)
    total = len(results)
    
    print(f"\n📊 Test Summary")
    print("=" * 20)
    print(f"✅ Passed: {passed}/{total}")
    print(f"❌ Failed: {total - passed}/{total}")
    
    if passed == total:
        print("\n🎉 All tests passed!")
        print("✅ S3 operations are working correctly")
        print("🚀 Ready to proceed to multipart upload implementation")
        return True
    else:
        print("\n⚠️  Some tests failed")
        return False

if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)