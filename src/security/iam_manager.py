import boto3
import json
import time
from typing import Dict, List, Optional, Any
from botocore.exceptions import ClientError
from botocore.config import Config
from datetime import datetime, timezone, timedelta

class IAMManager:
    """
    IAM Manager for role and policy management
    """
    
    def __init__(self, use_localstack: bool = True, endpoint_url: str = None):
        self.use_localstack = use_localstack
        self.endpoint_url = endpoint_url or 'http://localhost:4566'
        
        # Initialize IAM client
        self.iam_client = self._create_iam_client()
        self.sts_client = self._create_sts_client()
        
    def _create_iam_client(self):
        """Create IAM client"""
        config = Config(
            region_name='us-east-1',
            retries={'max_attempts': 3, 'mode': 'adaptive'}
        )
        
        if self.use_localstack:
            return boto3.client(
                'iam',
                endpoint_url=self.endpoint_url,
                aws_access_key_id='test',
                aws_secret_access_key='test',
                config=config
            )
        else:
            return boto3.client('iam', config=config)
    
    def _create_sts_client(self):
        """Create STS client for token operations"""
        config = Config(
            region_name='us-east-1',
            retries={'max_attempts': 3, 'mode': 'adaptive'}
        )
        
        if self.use_localstack:
            return boto3.client(
                'sts',
                endpoint_url=self.endpoint_url,
                aws_access_key_id='test',
                aws_secret_access_key='test',
                config=config
            )
        else:
            return boto3.client('sts', config=config)
    
    def create_role(self, role_name: str, role_type: str, 
                   bucket_name: str = None) -> bool:
        """
        Create IAM role with appropriate trust policy
        """
        try:
            # Define trust policy (who can assume this role)
            trust_policy = {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Principal": {
                            "Service": ["s3.amazonaws.com", "sts.amazonaws.com"]
                        },
                        "Action": "sts:AssumeRole"
                    },
                    {
                        "Effect": "Allow",
                        "Principal": {"AWS": "*"},  # In production, restrict this
                        "Action": "sts:AssumeRole",
                        "Condition": {
                            "StringEquals": {
                                "sts:ExternalId": f"secure-upload-{role_type}"
                            }
                        }
                    }
                ]
            }
            
            # Create role
            response = self.iam_client.create_role(
                RoleName=role_name,
                AssumeRolePolicyDocument=json.dumps(trust_policy),
                Description=f"Role for {role_type} users in secure file upload system",
                MaxSessionDuration=3600,  # 1 hour
                Tags=[
                    {'Key': 'Project', 'Value': 'SecureFileUpload'},
                    {'Key': 'RoleType', 'Value': role_type},
                    {'Key': 'Environment', 'Value': 'development'}
                ]
            )
            
            print(f"✅ Created IAM role: {role_name}")
            
            # Attach appropriate policy
            policy_name = f"{role_name}Policy"
            policy_arn = self._create_role_policy(role_name, policy_name, role_type, bucket_name)
            
            if policy_arn:
                self._attach_policy_to_role(role_name, policy_arn)
            
            return True
            
        except ClientError as e:
            if e.response['Error']['Code'] == 'EntityAlreadyExists':
                print(f"✅ IAM role already exists: {role_name}")
                return True
            else:
                print(f"❌ Failed to create IAM role '{role_name}': {e}")
                return False
        except Exception as e:
            print(f"❌ Error creating IAM role '{role_name}': {e}")
            return False
    
    def _create_role_policy(self, role_name: str, policy_name: str, 
                           role_type: str, bucket_name: str = None) -> Optional[str]:
        """
        Create and attach policy based on role type
        """
        try:
            policy_document = self._get_policy_document(role_type, bucket_name)
            
            # Create policy
            response = self.iam_client.create_policy(
                PolicyName=policy_name,
                PolicyDocument=json.dumps(policy_document),
                Description=f"Policy for {role_type} role in secure file upload system"
            )
            
            policy_arn = response['Policy']['Arn']
            print(f"✅ Created policy: {policy_name}")
            return policy_arn
            
        except ClientError as e:
            if e.response['Error']['Code'] == 'EntityAlreadyExists':
                # Get existing policy ARN
                try:
                    account_id = '000000000000'  # LocalStack default
                    policy_arn = f"arn:aws:iam::{account_id}:policy/{policy_name}"
                    print(f"✅ Policy already exists: {policy_name}")
                    return policy_arn
                except:
                    print(f"⚠️  Could not determine existing policy ARN for {policy_name}")
                    return None
            else:
                print(f"❌ Failed to create policy '{policy_name}': {e}")
                return None
        except Exception as e:
            print(f"❌ Error creating policy '{policy_name}': {e}")
            return None
    
    def _get_policy_document(self, role_type: str, bucket_name: str = None) -> Dict:
        """
        Get policy document based on role type
        """
        bucket_name = bucket_name or "secure-uploads-*"
        
        if role_type == "admin":
            return {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Action": [
                            "s3:*"
                        ],
                        "Resource": [
                            f"arn:aws:s3:::{bucket_name}",
                            f"arn:aws:s3:::{bucket_name}/*"
                        ]
                    },
                    {
                        "Effect": "Allow",
                        "Action": [
                            "iam:ListRoles",
                            "iam:GetRole",
                            "iam:ListAttachedRolePolicies"
                        ],
                        "Resource": "*"
                    },
                    {
                        "Effect": "Allow",
                        "Action": [
                            "kms:Encrypt",
                            "kms:Decrypt",
                            "kms:ReEncrypt*",
                            "kms:GenerateDataKey*",
                            "kms:DescribeKey"
                        ],
                        "Resource": "*" # In production, restrict this to the specific key
                    },
                    {
                        "Effect": "Allow",
                        "Action": "sns:Publish",
                        "Resource": "*" # In production, restrict this to the specific SNS topic
                    }
                ]
            }
        
        elif role_type == "uploader":
            return {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Action": [
                            "s3:PutObject",
                            "s3:PutObjectAcl",
                            "s3:GetObject",
                            "s3:DeleteObject",
                            "s3:ListMultipartUploadParts",
                            "s3:AbortMultipartUpload",
                            "s3:CreateMultipartUpload",
                            "s3:CompleteMultipartUpload"
                        ],
                        "Resource": [
                            f"arn:aws:s3:::{bucket_name}/uploads/*",
                            f"arn:aws:s3:::{bucket_name}/user-uploads/*"
                        ]
                    },
                    {
                        "Effect": "Allow",
                        "Action": [
                            "s3:ListBucket"
                        ],
                        "Resource": f"arn:aws:s3:::{bucket_name}",
                        "Condition": {
                            "StringLike": {
                                "s3:prefix": ["uploads/*", "user-uploads/*"]
                            }
                        }
                    },
                    {
                        "Effect": "Allow",
                        "Action": [
                            "kms:Encrypt",
                            "kms:Decrypt",
                            "kms:ReEncrypt*",
                            "kms:GenerateDataKey*",
                            "kms:DescribeKey"
                        ],
                        "Resource": "*" # In production, restrict this to the specific key
                    },
                    {
                        "Effect": "Allow",
                        "Action": "sns:Publish",
                        "Resource": "*" # In production, restrict this to the specific SNS topic
                    }
                ]
            }
        
        elif role_type == "viewer":
            return {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Allow",
                        "Action": [
                            "s3:GetObject",
                            "s3:GetObjectVersion"
                        ],
                        "Resource": [
                            f"arn:aws:s3:::{bucket_name}/uploads/*",
                            f"arn:aws:s3:::{bucket_name}/shared/*"
                        ]
                    },
                    {
                        "Effect": "Allow",
                        "Action": [
                            "s3:ListBucket"
                        ],
                        "Resource": f"arn:aws:s3:::{bucket_name}",
                        "Condition": {
                            "StringLike": {
                                "s3:prefix": ["uploads/*", "shared/*"]
                            }
                        }
                    },
                    {
                        "Effect": "Allow",
                        "Action": [
                            "kms:Decrypt"
                        ],
                        "Resource": "*" # In production, restrict this to the specific key
                    }
                ]
            }
        
        else:
            # Minimal policy for unknown roles
            return {
                "Version": "2012-10-17",
                "Statement": [
                    {
                        "Effect": "Deny",
                        "Action": "*",
                        "Resource": "*"
                    }
                ]
            }
    
    def _attach_policy_to_role(self, role_name: str, policy_arn: str) -> bool:
        """
        Attach policy to role
        """
        try:
            self.iam_client.attach_role_policy(
                RoleName=role_name,
                PolicyArn=policy_arn
            )
            print(f"✅ Attached policy to role: {role_name}")
            return True
        except Exception as e:
            print(f"❌ Failed to attach policy to role '{role_name}': {e}")
            return False
    
    def assume_role(self, role_arn: str, session_name: str, 
                   external_id: str = None, duration: int = 3600) -> Optional[Dict]:
        """
        Assume a role and get temporary credentials
        """
        try:
            params = {
                'RoleArn': role_arn,
                'RoleSessionName': session_name,
                'DurationSeconds': duration
            }
            
            if external_id:
                params['ExternalId'] = external_id
            
            response = self.sts_client.assume_role(**params)
            
            credentials = response['Credentials']
            
            return {
                'access_key_id': credentials['AccessKeyId'],
                'secret_access_key': credentials['SecretAccessKey'],
                'session_token': credentials['SessionToken'],
                'expiration': credentials['Expiration'],
                'assumed_role_arn': response['AssumedRoleUser']['Arn']
            }
            
        except Exception as e:
            print(f"❌ Failed to assume role '{role_arn}': {e}")
            return None
    
    def list_roles(self) -> List[Dict[str, Any]]:
        """
        List all IAM roles
        """
        try:
            response = self.iam_client.list_roles()
            roles = []
            
            for role in response['Roles']:
                roles.append({
                    'name': role['RoleName'],
                    'arn': role['Arn'],
                    'created_date': role['CreateDate'],
                    'description': role.get('Description', ''),
                    'max_session_duration': role.get('MaxSessionDuration', 3600)
                })
            
            return roles
            
        except Exception as e:
            print(f"❌ Failed to list roles: {e}")
            return []
    
    def get_role_policies(self, role_name: str) -> List[Dict[str, Any]]:
        """
        Get policies attached to a role
        """
        try:
            response = self.iam_client.list_attached_role_policies(RoleName=role_name)
            policies = []
            
            for policy in response['AttachedPolicies']:
                policies.append({
                    'name': policy['PolicyName'],
                    'arn': policy['PolicyArn']
                })
            
            return policies
            
        except Exception as e:
            print(f"❌ Failed to get policies for role '{role_name}': {e}")
            return []
    
    def delete_role(self, role_name: str) -> bool:
        """
        Delete IAM role and its policies
        """
        try:
            # Detach policies first
            policies = self.get_role_policies(role_name)
            for policy in policies:
                try:
                    self.iam_client.detach_role_policy(
                        RoleName=role_name,
                        PolicyArn=policy['arn']
                    )
                    print(f"  ✅ Detached policy: {policy['name']}")
                except Exception as e:
                    print(f"  ⚠️  Failed to detach policy {policy['name']}: {e}")
            
            # Delete role
            self.iam_client.delete_role(RoleName=role_name)
            print(f"✅ Deleted IAM role: {role_name}")
            return True
            
        except Exception as e:
            print(f"❌ Failed to delete role '{role_name}': {e}")
            return False
    
    def validate_role_permissions(self, role_arn: str, action: str, resource: str) -> bool:
        """
        Simulate IAM policy evaluation (simplified for LocalStack)
        """
        try:
            # In a real AWS environment, you would use iam:SimulatePrincipalPolicy
            # For LocalStack, we'll do a simplified check
            
            # Extract role name from ARN
            role_name = role_arn.split('/')[-1]
            
            # Get role policies
            policies = self.get_role_policies(role_name)
            
            if not policies:
                return False
            
            # For demonstration, assume basic validation
            # In production, implement proper policy evaluation
            print(f"✅ Role {role_name} validation simulated for {action} on {resource}")
            return True
            
        except Exception as e:
            print(f"❌ Failed to validate permissions: {e}")
            return False