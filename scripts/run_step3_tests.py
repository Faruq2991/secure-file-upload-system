#!/usr/bin/env python3
"""
Test runner for Step 3: RBAC System
"""

import subprocess
import sys
from pathlib import Path

# Add project root to path for imports
project_root = Path(__file__).parent.parent
sys.path.append(str(project_root))

def run_command(command: list, description: str):
    """Run a command and print its output."""
    print(f"\n🔥 Running: {description}...")
    print(f"$ {' '.join(command)}")
    try:
        process = subprocess.run(
            command,
            check=True,
            capture_output=True,
            text=True,
            cwd=project_root
        )
        print(process.stdout)
        if process.stderr:
            print("Stderr:")
            print(process.stderr)
        return True
    except subprocess.CalledProcessError as e:
        print(f"\U0001f525 Error running command: {' '.join(command)}")
        print(e.stdout)
        print(e.stderr)
        return False

def main():
    """Main test execution logic"""
    print("🚀 Starting Step 3: RBAC System Verification")
    print("=" * 50)

    # List of tests to run
    tests = [
        {
            "description": "Setup IAM Roles",
            "command": [sys.executable, "scripts/setup_iam_roles.py", "setup"],
            "cleanup_command": [sys.executable, "scripts/setup_iam_roles.py", "cleanup"],
            "critical": True
        },
        {
            "description": "Test IAM Role Assumptions",
            "command": [sys.executable, "scripts/setup_iam_roles.py", "test"],
            "critical": True
        },
        {
            "description": "Run RBAC Integration Tests",
            "command": [sys.executable, "tests/integration/test_rbac_system.py"],
            "critical": True
        },
        {
            "description": "Verify System Setup",
            "command": [sys.executable, "scripts/verify_setup.py", "--check-iam", "--check-s3"],
            "critical": False
        }
    ]

    all_passed = True
    for test in tests:
        if not run_command(test["command"], test["description"]):
            all_passed = False
            if test["critical"]:
                print(f"\U0001f6d1 Critical test failed. Aborting further tests.")
                break
    
    # Cleanup IAM roles if setup was successful
    if any(test["description"] == "Setup IAM Roles" and run_command(test["command"], test["description"]) for test in tests):
        run_command(tests[0]["cleanup_command"], "Cleanup IAM Roles")

    print("\n" + "=" * 50)
    if all_passed:
        print("🎉 All Step 3 tests passed successfully!")
        sys.exit(0)
    else:
        print("🔥 Some Step 3 tests failed.")
        sys.exit(1)

if __name__ == "__main__":
    main()
