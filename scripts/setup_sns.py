
import boto3
import os

# Get configuration from environment variables
USE_LOCALSTACK = os.getenv('USE_LOCALSTACK', 'true').lower() == 'true'
LOCALSTACK_ENDPOINT = os.getenv('LOCALSTACK_ENDPOINT', 'http://localhost:4566')
AWS_REGION = os.getenv('AWS_DEFAULT_REGION', 'us-east-1')
SNS_TOPIC_NAME = os.getenv('SNS_TOPIC_NAME', 'secure-upload-notifications')

def get_sns_client():
    """Get an SNS client, using LocalStack if configured."""
    if USE_LOCALSTACK:
        return boto3.client(
            'sns',
            endpoint_url=LOCALSTACK_ENDPOINT,
            region_name=AWS_REGION,
            aws_access_key_id='test',
            aws_secret_access_key='test'
        )
    else:
        return boto3.client('sns', region_name=AWS_REGION)

def create_sns_topic(sns_client, topic_name=SNS_TOPIC_NAME):
    """Create a new SNS topic."""
    try:
        response = sns_client.create_topic(Name=topic_name)
        topic_arn = response['TopicArn']
        print(f"✅ SNS topic created successfully: {topic_arn}")
        return topic_arn

    except Exception as e:
        # If topic already exists, try to get its ARN
        if 'Topic already exists' in str(e):
            try:
                # This is a bit of a hack for LocalStack
                account_id = '000000000000'
                topic_arn = f"arn:aws:sns:{AWS_REGION}:{account_id}:{topic_name}"
                sns_client.get_topic_attributes(TopicArn=topic_arn) # verify it exists
                print(f"✅ SNS topic '{topic_name}' already exists: {topic_arn}")
                return topic_arn
            except Exception as get_e:
                print(f"❌ Error creating SNS topic: {get_e}")
                return None
        else:
            print(f"❌ Error creating SNS topic: {e}")
            return None

if __name__ == "__main__":
    print("🚀 Setting up SNS topic...")
    sns_client = get_sns_client()
    topic_arn = create_sns_topic(sns_client)
    
    if topic_arn:
        print("🎉 SNS setup complete!")
    else:
        print("🔥 SNS setup failed.")
