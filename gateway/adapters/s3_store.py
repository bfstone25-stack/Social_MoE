"""
S3/MinIO storage adapter for Social-MoE.
Handles object storage with both local MinIO and cloud S3.
"""

try:
    import boto3
except ImportError:
    boto3 = None
import json
import logging
from typing import Optional, Any, Dict
from io import BytesIO
from common.config import get_config


logger = logging.getLogger(__name__)


class S3StorageAdapter:
    """S3-compatible storage adapter for MinIO/AWS S3."""

    def __init__(self):
        self.config = get_config().storage
        self.client = boto3.client(
            "s3",
            endpoint_url=self.config.endpoint_url,
            aws_access_key_id=self.config.access_key,
            aws_secret_access_key=self.config.secret_key,
            region_name=self.config.region,
        )
        self.bucket = self.config.bucket_name
        self._ensure_bucket_exists()

    def _ensure_bucket_exists(self):
        """Ensure bucket exists, create if not."""
        try:
            self.client.head_bucket(Bucket=self.bucket)
            logger.info(f"Bucket {self.bucket} exists")
        except Exception:
            try:
                self.client.create_bucket(Bucket=self.bucket)
                logger.info(f"Created bucket {self.bucket}")
            except Exception as e:
                logger.warning(f"Could not create bucket: {e}")

    def put_object(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        """Upload object to S3."""
        try:
            self.client.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
            )
            logger.debug(f"Uploaded object: s3://{self.bucket}/{key}")
            return f"s3://{self.bucket}/{key}"
        except Exception as e:
            logger.error(f"Failed to upload object {key}: {e}")
            raise

    def put_json(self, key: str, data: Dict) -> str:
        """Upload JSON object to S3."""
        json_bytes = json.dumps(data).encode("utf-8")
        return self.put_object(key, json_bytes, content_type="application/json")

    def get_object(self, key: str) -> bytes:
        """Download object from S3."""
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
            data = response["Body"].read()
            logger.debug(f"Downloaded object: s3://{self.bucket}/{key}")
            return data
        except Exception as e:
            logger.error(f"Failed to download object {key}: {e}")
            raise

    def get_json(self, key: str) -> Dict:
        """Download and parse JSON object from S3."""
        data = self.get_object(key)
        return json.loads(data.decode("utf-8"))

    def list_objects(self, prefix: str = "") -> list:
        """List objects with optional prefix filter."""
        try:
            response = self.client.list_objects_v2(
                Bucket=self.bucket,
                Prefix=prefix,
            )
            objects = response.get("Contents", [])
            return [obj["Key"] for obj in objects]
        except Exception as e:
            logger.error(f"Failed to list objects with prefix {prefix}: {e}")
            return []

    def delete_object(self, key: str) -> bool:
        """Delete object from S3."""
        try:
            self.client.delete_object(Bucket=self.bucket, Key=key)
            logger.debug(f"Deleted object: s3://{self.bucket}/{key}")
            return True
        except Exception as e:
            logger.error(f"Failed to delete object {key}: {e}")
            return False

    def exists(self, key: str) -> bool:
        """Check if object exists."""
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except:
            return False

    def copy_object(self, source_key: str, dest_key: str) -> bool:
        """Copy object within bucket."""
        try:
            self.client.copy_object(
                Bucket=self.bucket,
                CopySource={"Bucket": self.bucket, "Key": source_key},
                Key=dest_key,
            )
            logger.debug(f"Copied {source_key} to {dest_key}")
            return True
        except Exception as e:
            logger.error(f"Failed to copy object: {e}")
            return False

    def get_presigned_url(self, key: str, expiration: int = 3600) -> str:
        """Generate presigned URL for temporary access."""
        try:
            url = self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": key},
                ExpiresIn=expiration,
            )
            return url
        except Exception as e:
            logger.error(f"Failed to generate presigned URL: {e}")
            return ""

    def upload_large_file(self, local_path: str, s3_key: str) -> str:
        """Upload large file using multipart upload."""
        try:
            self.client.upload_file(
                local_path,
                self.bucket,
                s3_key,
            )
            logger.info(f"Uploaded large file: {local_path} → s3://{self.bucket}/{s3_key}")
            return f"s3://{self.bucket}/{s3_key}"
        except Exception as e:
            logger.error(f"Failed to upload large file: {e}")
            raise

    def download_large_file(self, s3_key: str, local_path: str) -> bool:
        """Download large file to local path."""
        try:
            self.client.download_file(self.bucket, s3_key, local_path)
            logger.info(f"Downloaded large file: s3://{self.bucket}/{s3_key} → {local_path}")
            return True
        except Exception as e:
            logger.error(f"Failed to download large file: {e}")
            return False
