"""Cloud provider connectors with mock fallback for CI."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import Any, Optional

from strata.exceptions import CloudConnectorError
from strata.models import Provider, Resource, ResourceStatus, Tag

logger = logging.getLogger(__name__)


class BaseConnector(ABC):
    """Abstract base for all cloud provider connectors."""

    provider: Provider = Provider.MOCK

    @abstractmethod
    def test_connection(self) -> bool:
        """Verify credentials and connectivity."""

    @abstractmethod
    def list_resources(self, resource_types: Optional[list[str]] = None) -> list[Resource]:
        """Enumerate all resources in the account/project."""

    @abstractmethod
    def get_resource(self, resource_id: str) -> Optional[Resource]:
        """Fetch a single resource by ID."""

    @abstractmethod
    def get_account_id(self) -> str:
        """Return the cloud account/project identifier."""


class MockConnector(BaseConnector):
    """Deterministic mock connector for testing and CI."""

    provider = Provider.MOCK

    def __init__(self, account_id: str = "123456789012", region: str = "us-east-1") -> None:
        self.account_id = account_id
        self.region = region
        self._resources: list[Resource] = self._build_mock_resources()

    def _build_mock_resources(self) -> list[Resource]:
        now = datetime.utcnow()
        old = now - timedelta(days=20)
        recent = now - timedelta(hours=2)

        resources = [
            # EC2 instances
            Resource(
                id="i-0abc123def456",
                name="web-server-prod",
                resource_type="aws_instance",
                provider=Provider.MOCK,
                region=self.region,
                account_id=self.account_id,
                status=ResourceStatus.ACTIVE,
                config={
                    "instance_type": "t3.medium",
                    "ami": "ami-0abcdef1234567890",
                    "vpc_id": "vpc-0123456",
                },
                tags=[
                    Tag("env", "production"),
                    Tag("owner", "platform-team"),
                    Tag("Name", "web-server-prod"),
                ],
                created_at=now - timedelta(days=90),
                last_modified=now - timedelta(days=5),
                last_traffic=recent,
                cost_per_month=35.0,
                environment="production",
                owner="platform-team",
                iac_managed=True,
            ),
            Resource(
                id="i-0dead0000beef",
                name="staging-worker",
                resource_type="aws_instance",
                provider=Provider.MOCK,
                region=self.region,
                account_id=self.account_id,
                status=ResourceStatus.STOPPED,
                config={
                    "instance_type": "t3.small",
                    "ami": "ami-0abcdef1234567890",
                    "vpc_id": "vpc-0123456",
                },
                tags=[
                    Tag("env", "staging"),
                    Tag("owner", "dev-team"),
                    Tag("Name", "staging-worker"),
                ],
                created_at=now - timedelta(days=60),
                last_modified=old,
                last_traffic=old,
                cost_per_month=15.0,
                environment="staging",
                owner="dev-team",
                iac_managed=False,
            ),
            # S3 buckets
            Resource(
                id="s3-prod-assets-bucket",
                name="prod-assets",
                resource_type="aws_s3_bucket",
                provider=Provider.MOCK,
                region=self.region,
                account_id=self.account_id,
                status=ResourceStatus.ACTIVE,
                config={"versioning": True, "encryption": "AES256", "public_access_block": True},
                tags=[Tag("env", "production"), Tag("owner", "platform-team")],
                created_at=now - timedelta(days=180),
                last_modified=now - timedelta(days=1),
                last_traffic=recent,
                cost_per_month=12.0,
                environment="production",
                owner="platform-team",
                iac_managed=True,
            ),
            Resource(
                id="s3-orphan-backup-2023",
                name="orphan-backup-2023",
                resource_type="aws_s3_bucket",
                provider=Provider.MOCK,
                region=self.region,
                account_id=self.account_id,
                status=ResourceStatus.ACTIVE,
                config={"versioning": False, "encryption": "none", "public_access_block": False},
                tags=[Tag("env", "staging")],
                created_at=now - timedelta(days=400),
                last_modified=old,
                last_traffic=old,
                cost_per_month=8.0,
                environment="staging",
                owner="unknown",
                iac_managed=False,
            ),
            # RDS
            Resource(
                id="rds-prod-postgres-01",
                name="prod-postgres",
                resource_type="aws_db_instance",
                provider=Provider.MOCK,
                region=self.region,
                account_id=self.account_id,
                status=ResourceStatus.ACTIVE,
                config={
                    "engine": "postgres",
                    "engine_version": "15.3",
                    "instance_class": "db.t3.medium",
                    "allocated_storage": 100,
                    "multi_az": True,
                    "publicly_accessible": False,
                },
                tags=[Tag("env", "production"), Tag("owner", "data-team")],
                created_at=now - timedelta(days=120),
                last_modified=now - timedelta(hours=1),
                last_traffic=recent,
                cost_per_month=120.0,
                environment="production",
                owner="data-team",
                iac_managed=True,
            ),
            # Lambda
            Resource(
                id="lambda-order-processor",
                name="order-processor",
                resource_type="aws_lambda_function",
                provider=Provider.MOCK,
                region=self.region,
                account_id=self.account_id,
                status=ResourceStatus.ACTIVE,
                config={
                    "runtime": "python3.11",
                    "memory_size": 512,
                    "timeout": 30,
                    "handler": "handler.main",
                    "role": "arn:aws:iam::123456789012:role/lambda-exec",
                },
                tags=[Tag("env", "production"), Tag("owner", "backend-team")],
                created_at=now - timedelta(days=45),
                last_modified=now - timedelta(days=2),
                last_traffic=recent,
                cost_per_month=5.0,
                environment="production",
                owner="backend-team",
                iac_managed=True,
            ),
            # SQS
            Resource(
                id="sqs-order-queue",
                name="order-queue",
                resource_type="aws_sqs_queue",
                provider=Provider.MOCK,
                region=self.region,
                account_id=self.account_id,
                status=ResourceStatus.ACTIVE,
                config={
                    "visibility_timeout": 30,
                    "message_retention_seconds": 86400,
                    "fifo_queue": False,
                },
                tags=[Tag("env", "production"), Tag("owner", "backend-team")],
                created_at=now - timedelta(days=45),
                last_modified=now - timedelta(days=2),
                last_traffic=recent,
                cost_per_month=2.0,
                environment="production",
                owner="backend-team",
                iac_managed=True,
            ),
            # DynamoDB
            Resource(
                id="dynamodb-sessions",
                name="user-sessions",
                resource_type="aws_dynamodb_table",
                provider=Provider.MOCK,
                region=self.region,
                account_id=self.account_id,
                status=ResourceStatus.ACTIVE,
                config={
                    "billing_mode": "PAY_PER_REQUEST",
                    "hash_key": "session_id",
                    "ttl_enabled": True,
                },
                tags=[Tag("env", "production"), Tag("owner", "backend-team")],
                created_at=now - timedelta(days=60),
                last_modified=now - timedelta(days=3),
                last_traffic=recent,
                cost_per_month=18.0,
                environment="production",
                owner="backend-team",
                iac_managed=True,
            ),
            # Security Group with violation
            Resource(
                id="sg-0bad00000000",
                name="open-sg-violation",
                resource_type="aws_security_group",
                provider=Provider.MOCK,
                region=self.region,
                account_id=self.account_id,
                status=ResourceStatus.ACTIVE,
                config={
                    "ingress": [
                        {
                            "from_port": 5432,
                            "to_port": 5432,
                            "protocol": "tcp",
                            "cidr_blocks": ["0.0.0.0/0"],
                        }
                    ],
                    "egress": [
                        {
                            "from_port": 0,
                            "to_port": 0,
                            "protocol": "-1",
                            "cidr_blocks": ["0.0.0.0/0"],
                        }
                    ],
                    "vpc_id": "vpc-0123456",
                },
                tags=[Tag("env", "production"), Tag("owner", "unknown")],
                created_at=now - timedelta(hours=3),
                last_modified=now - timedelta(hours=3),
                last_traffic=recent,
                cost_per_month=0.0,
                environment="production",
                owner="unknown",
                iac_managed=False,
            ),
            # VPC
            Resource(
                id="vpc-0123456",
                name="main-vpc",
                resource_type="aws_vpc",
                provider=Provider.MOCK,
                region=self.region,
                account_id=self.account_id,
                status=ResourceStatus.ACTIVE,
                config={"cidr_block": "10.0.0.0/16", "enable_dns_hostnames": True},
                tags=[Tag("env", "production"), Tag("owner", "platform-team")],
                created_at=now - timedelta(days=365),
                last_modified=now - timedelta(days=30),
                last_traffic=recent,
                cost_per_month=0.0,
                environment="production",
                owner="platform-team",
                iac_managed=True,
            ),
            # EIP (orphaned)
            Resource(
                id="eip-0orphan12345",
                name="unused-eip",
                resource_type="aws_eip",
                provider=Provider.MOCK,
                region=self.region,
                account_id=self.account_id,
                status=ResourceStatus.ACTIVE,
                config={"association_id": None, "instance_id": None},
                tags=[],
                created_at=now - timedelta(days=30),
                last_modified=old,
                last_traffic=None,
                cost_per_month=3.6,
                environment="unknown",
                owner="unknown",
                iac_managed=False,
            ),
        ]
        return resources

    def test_connection(self) -> bool:
        logger.debug("MockConnector: connection test OK")
        return True

    def list_resources(self, resource_types: Optional[list[str]] = None) -> list[Resource]:
        if resource_types:
            return [r for r in self._resources if r.resource_type in resource_types]
        return list(self._resources)

    def get_resource(self, resource_id: str) -> Optional[Resource]:
        for r in self._resources:
            if r.id == resource_id:
                return r
        return None

    def get_account_id(self) -> str:
        return self.account_id


class AWSConnector(BaseConnector):
    """AWS connector using boto3 (optional dependency)."""

    provider = Provider.AWS

    def __init__(self, profile: str = "default", region: str = "us-east-1") -> None:
        self.profile = profile
        self.region = region
        self._session: Any = None
        self._account_id: str = ""

    def _get_session(self) -> Any:
        if self._session is None:
            try:
                import boto3  # type: ignore

                self._session = boto3.Session(profile_name=self.profile, region_name=self.region)
            except ImportError as exc:
                raise CloudConnectorError(
                    "boto3 not installed. Run: pip install 'rooth-strata[aws]'"
                ) from exc
        return self._session

    def test_connection(self) -> bool:
        try:
            session = self._get_session()
            sts = session.client("sts")
            identity = sts.get_caller_identity()
            self._account_id = identity["Account"]
            return True
        except Exception as exc:
            raise CloudConnectorError(f"AWS connection failed: {exc}") from exc

    def list_resources(self, resource_types: Optional[list[str]] = None) -> list[Resource]:
        # Real implementation would enumerate EC2, S3, RDS, Lambda, etc.
        # For now, return empty list — real usage requires boto3 + valid credentials
        logger.warning(
            "AWSConnector.list_resources: real enumeration not yet implemented; use MockConnector for testing"
        )
        return []

    def get_resource(self, resource_id: str) -> Optional[Resource]:
        return None

    def get_account_id(self) -> str:
        return self._account_id


class GCPConnector(BaseConnector):
    """GCP connector stub (optional dependency)."""

    provider = Provider.GCP

    def __init__(self, project_id: str = "") -> None:
        self.project_id = project_id

    def test_connection(self) -> bool:
        try:
            import google.auth  # type: ignore  # noqa: F401

            return True
        except ImportError as exc:
            raise CloudConnectorError(
                "google-cloud not installed. Run: pip install 'rooth-strata[gcp]'"
            ) from exc

    def list_resources(self, resource_types: Optional[list[str]] = None) -> list[Resource]:
        logger.warning("GCPConnector.list_resources: real enumeration not yet implemented")
        return []

    def get_resource(self, resource_id: str) -> Optional[Resource]:
        return None

    def get_account_id(self) -> str:
        return self.project_id


class AzureConnector(BaseConnector):
    """Azure connector stub (optional dependency)."""

    provider = Provider.AZURE

    def __init__(self, subscription_id: str = "") -> None:
        self.subscription_id = subscription_id

    def test_connection(self) -> bool:
        try:
            import azure.identity  # type: ignore  # noqa: F401

            return True
        except ImportError as exc:
            raise CloudConnectorError(
                "azure-mgmt not installed. Run: pip install 'rooth-strata[azure]'"
            ) from exc

    def list_resources(self, resource_types: Optional[list[str]] = None) -> list[Resource]:
        logger.warning("AzureConnector.list_resources: real enumeration not yet implemented")
        return []

    def get_resource(self, resource_id: str) -> Optional[Resource]:
        return None

    def get_account_id(self) -> str:
        return self.subscription_id


# ── Provider Registry ──────────────────────────────────────────────────────

_CONNECTOR_MAP: dict[Provider, type[BaseConnector]] = {
    Provider.MOCK: MockConnector,
    Provider.AWS: AWSConnector,
    Provider.GCP: GCPConnector,
    Provider.AZURE: AzureConnector,
}


def get_connector(provider: Provider, **kwargs: Any) -> BaseConnector:
    """Factory: return the appropriate connector for a provider."""
    cls = _CONNECTOR_MAP.get(provider)
    if cls is None:
        raise CloudConnectorError(f"Unknown provider: {provider}")
    return cls(**kwargs)
