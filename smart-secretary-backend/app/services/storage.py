import boto3
from botocore.config import Config
from app.core.config import settings

def s3_client():
    return boto3.client("s3", endpoint_url=("https://" if settings.MINIO_SECURE else "http://")+settings.MINIO_ENDPOINT,
        aws_access_key_id=settings.MINIO_ACCESS_KEY, aws_secret_access_key=settings.MINIO_SECRET_KEY,
        region_name="us-east-1", use_ssl=settings.MINIO_SECURE,
        config=Config(signature_version="s3v4", s3={"addressing_style":"path"}))

def ensure_bucket():
    client=s3_client()
    try: client.head_bucket(Bucket=settings.MINIO_BUCKET)
    except Exception: client.create_bucket(Bucket=settings.MINIO_BUCKET)
    return True
