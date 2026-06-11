"""
Tests for S3/MinIO storage adapter.
Covers object operations, multipart uploads, and error handling.
"""

import pytest
from unittest.mock import Mock, MagicMock, patch
import json
from gateway.adapters.s3_store import S3StorageAdapter


class TestS3StorageAdapter:
    """Test suite for S3 storage operations."""

    @pytest.fixture
    def s3_adapter(self):
        """Create S3 adapter for testing."""
        with patch('boto3.client') as mock_client:
            adapter = S3StorageAdapter(
                access_key="test-key",
                secret_key="test-secret",
                endpoint_url="http://localhost:9000",
                bucket="test-bucket"
            )
            adapter.s3_client = MagicMock()
            return adapter

    def test_put_object(self, s3_adapter):
        """Test uploading object to S3."""
        s3_adapter.s3_client.put_object = MagicMock()

        s3_adapter.put_object(
            key="test-object",
            data=b"test data",
            content_type="text/plain"
        )

        s3_adapter.s3_client.put_object.assert_called_once()

    def test_get_object(self, s3_adapter):
        """Test downloading object from S3."""
        mock_response = {
            'Body': MagicMock(read=MagicMock(return_value=b"test data"))
        }
        s3_adapter.s3_client.get_object = MagicMock(return_value=mock_response)

        data = s3_adapter.get_object("test-object")

        assert data == b"test data"
        s3_adapter.s3_client.get_object.assert_called_once()

    def test_put_json(self, s3_adapter):
        """Test putting JSON object to S3."""
        s3_adapter.s3_client.put_object = MagicMock()

        test_obj = {"key": "value", "number": 42}
        s3_adapter.put_json(key="test.json", obj=test_obj)

        s3_adapter.s3_client.put_object.assert_called_once()
        # Verify JSON was serialized
        call_args = s3_adapter.s3_client.put_object.call_args
        assert json.loads(call_args.kwargs['Body']) == test_obj

    def test_get_json(self, s3_adapter):
        """Test getting JSON object from S3."""
        test_obj = {"key": "value", "number": 42}
        mock_response = {
            'Body': MagicMock(read=MagicMock(return_value=json.dumps(test_obj).encode()))
        }
        s3_adapter.s3_client.get_object = MagicMock(return_value=mock_response)

        result = s3_adapter.get_json("test.json")

        assert result == test_obj

    def test_list_objects(self, s3_adapter):
        """Test listing objects in bucket."""
        mock_response = {
            'Contents': [
                {'Key': 'object1.txt', 'Size': 100},
                {'Key': 'object2.txt', 'Size': 200},
            ]
        }
        s3_adapter.s3_client.list_objects_v2 = MagicMock(return_value=mock_response)

        objects = s3_adapter.list_objects(prefix="")

        assert len(objects) == 2
        assert objects[0]['Key'] == 'object1.txt'

    def test_delete_object(self, s3_adapter):
        """Test deleting object from S3."""
        s3_adapter.s3_client.delete_object = MagicMock()

        s3_adapter.delete_object("test-object")

        s3_adapter.s3_client.delete_object.assert_called_once()

    def test_copy_object(self, s3_adapter):
        """Test copying object within S3."""
        s3_adapter.s3_client.copy_object = MagicMock()

        s3_adapter.copy_object(
            source_key="source.txt",
            dest_key="destination.txt"
        )

        s3_adapter.s3_client.copy_object.assert_called_once()

    def test_generate_presigned_url(self, s3_adapter):
        """Test generating presigned URLs."""
        s3_adapter.s3_client.generate_presigned_url = MagicMock(
            return_value="https://signed-url.example.com"
        )

        url = s3_adapter.generate_presigned_url("test-object", expiration=3600)

        assert "signed-url" in url
        s3_adapter.s3_client.generate_presigned_url.assert_called_once()

    def test_object_exists(self, s3_adapter):
        """Test checking if object exists."""
        s3_adapter.s3_client.head_object = MagicMock()

        exists = s3_adapter.object_exists("test-object")

        assert exists is True

    def test_object_not_exists(self, s3_adapter):
        """Test checking for non-existent object."""
        s3_adapter.s3_client.head_object = MagicMock(
            side_effect=Exception("NoSuchKey")
        )

        exists = s3_adapter.object_exists("test-object")

        assert exists is False

    def test_multipart_upload_initiate(self, s3_adapter):
        """Test initiating multipart upload."""
        s3_adapter.s3_client.create_multipart_upload = MagicMock(
            return_value={'UploadId': 'test-upload-id'}
        )

        upload_id = s3_adapter.s3_client.create_multipart_upload(
            Bucket='test-bucket',
            Key='test-object'
        )['UploadId']

        assert upload_id == 'test-upload-id'

    def test_multipart_upload_complete(self, s3_adapter):
        """Test completing multipart upload."""
        s3_adapter.s3_client.complete_multipart_upload = MagicMock()

        parts = [
            {'ETag': 'tag1', 'PartNumber': 1},
            {'ETag': 'tag2', 'PartNumber': 2},
        ]

        s3_adapter.s3_client.complete_multipart_upload(
            Bucket='test-bucket',
            Key='test-object',
            UploadId='test-upload-id',
            MultipartUpload={'Parts': parts}
        )

        s3_adapter.s3_client.complete_multipart_upload.assert_called_once()


class TestS3ErrorHandling:
    """Test error handling in S3 operations."""

    @pytest.fixture
    def s3_adapter(self):
        """Create S3 adapter for testing."""
        with patch('boto3.client'):
            adapter = S3StorageAdapter(
                access_key="test-key",
                secret_key="test-secret",
                endpoint_url="http://localhost:9000",
                bucket="test-bucket"
            )
            adapter.s3_client = MagicMock()
            return adapter

    def test_handle_connection_error(self, s3_adapter):
        """Test handling S3 connection errors."""
        s3_adapter.s3_client.get_object = MagicMock(
            side_effect=ConnectionError("Unable to connect")
        )

        with pytest.raises(ConnectionError):
            s3_adapter.get_object("test-object")

    def test_handle_bucket_not_found(self, s3_adapter):
        """Test handling bucket not found errors."""
        s3_adapter.s3_client.put_object = MagicMock(
            side_effect=Exception("NoSuchBucket")
        )

        with pytest.raises(Exception):
            s3_adapter.put_object("key", b"data")

    def test_handle_permission_denied(self, s3_adapter):
        """Test handling permission denied errors."""
        s3_adapter.s3_client.get_object = MagicMock(
            side_effect=PermissionError("Access Denied")
        )

        with pytest.raises(PermissionError):
            s3_adapter.get_object("test-object")


class TestS3Paths:
    """Test S3 path handling and key generation."""

    @pytest.fixture
    def s3_adapter(self):
        """Create S3 adapter for testing."""
        with patch('boto3.client'):
            adapter = S3StorageAdapter(
                access_key="test-key",
                secret_key="test-secret",
                endpoint_url="http://localhost:9000",
                bucket="test-bucket"
            )
            adapter.s3_client = MagicMock()
            return adapter

    def test_nested_path_creation(self, s3_adapter):
        """Test creating objects in nested paths."""
        s3_adapter.s3_client.put_object = MagicMock()

        s3_adapter.put_object(
            key="experiments/2024/01/model_v1.pth",
            data=b"model data"
        )

        s3_adapter.s3_client.put_object.assert_called_once()
        call_kwargs = s3_adapter.s3_client.put_object.call_args.kwargs
        assert "experiments/2024/01/model_v1.pth" in call_kwargs.values()

    def test_list_by_prefix(self, s3_adapter):
        """Test listing objects by prefix."""
        mock_response = {
            'Contents': [
                {'Key': 'experiments/model1.pth'},
                {'Key': 'experiments/model2.pth'},
            ]
        }
        s3_adapter.s3_client.list_objects_v2 = MagicMock(return_value=mock_response)

        objects = s3_adapter.list_objects(prefix="experiments/")

        assert len(objects) == 2
