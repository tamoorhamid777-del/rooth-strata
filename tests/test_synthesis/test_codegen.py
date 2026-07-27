"""Tests for the Reverse-IaC Code Generator."""

import pytest

from strata.models import IaCFormat, Provider, Resource, ResourceStatus, Tag
from strata.synthesis.codegen import ReverseIaCGenerator


@pytest.fixture
def generator():
    return ReverseIaCGenerator()


@pytest.fixture
def ec2_resource():
    return Resource(
        id="i-0abc123",
        name="web-server",
        resource_type="aws_instance",
        provider=Provider.MOCK,
        region="us-east-1",
        account_id="123456789012",
        config={"instance_type": "t3.medium", "ami": "ami-0abc123"},
        tags=[Tag("env", "production"), Tag("owner", "platform")],
    )


class TestReverseIaCGenerator:
    def test_generate_terraform_ec2(self, generator, ec2_resource):
        code = generator.generate(ec2_resource, IaCFormat.TERRAFORM)
        assert 'resource "aws_instance"' in code
        assert "t3.medium" in code
        assert "ami-0abc123" in code

    def test_generate_terraform_s3(self, generator):
        r = Resource(
            id="s3-test",
            name="my-bucket",
            resource_type="aws_s3_bucket",
            provider=Provider.MOCK,
            region="us-east-1",
            account_id="123",
            config={"versioning": True, "encryption": "AES256"},
            tags=[Tag("env", "prod")],
        )
        code = generator.generate(r, IaCFormat.TERRAFORM)
        assert 'resource "aws_s3_bucket"' in code
        assert "Enabled" in code

    def test_generate_terraform_rds(self, generator):
        r = Resource(
            id="rds-1",
            name="prod-db",
            resource_type="aws_db_instance",
            provider=Provider.MOCK,
            region="us-east-1",
            account_id="123",
            config={
                "engine": "postgres",
                "engine_version": "15.3",
                "instance_class": "db.t3.medium",
                "allocated_storage": 100,
                "multi_az": True,
                "publicly_accessible": False,
            },
            tags=[],
        )
        code = generator.generate(r, IaCFormat.TERRAFORM)
        assert 'resource "aws_db_instance"' in code
        assert "postgres" in code
        assert "multi_az" in code

    def test_generate_terraform_lambda(self, generator):
        r = Resource(
            id="lambda-1",
            name="my-func",
            resource_type="aws_lambda_function",
            provider=Provider.MOCK,
            region="us-east-1",
            account_id="123",
            config={
                "runtime": "python3.11",
                "handler": "handler.main",
                "memory_size": 256,
                "timeout": 30,
                "role": "arn:aws:iam::123:role/exec",
            },
            tags=[],
        )
        code = generator.generate(r, IaCFormat.TERRAFORM)
        assert 'resource "aws_lambda_function"' in code
        assert "python3.11" in code

    def test_generate_terraform_sqs(self, generator):
        r = Resource(
            id="sqs-1",
            name="my-queue",
            resource_type="aws_sqs_queue",
            provider=Provider.MOCK,
            region="us-east-1",
            account_id="123",
            config={
                "visibility_timeout": 30,
                "message_retention_seconds": 86400,
                "fifo_queue": False,
            },
            tags=[],
        )
        code = generator.generate(r, IaCFormat.TERRAFORM)
        assert 'resource "aws_sqs_queue"' in code

    def test_generate_terraform_dynamodb(self, generator):
        r = Resource(
            id="ddb-1",
            name="my-table",
            resource_type="aws_dynamodb_table",
            provider=Provider.MOCK,
            region="us-east-1",
            account_id="123",
            config={"billing_mode": "PAY_PER_REQUEST", "hash_key": "id"},
            tags=[],
        )
        code = generator.generate(r, IaCFormat.TERRAFORM)
        assert 'resource "aws_dynamodb_table"' in code

    def test_generate_terraform_default_template(self, generator):
        r = Resource(
            id="unknown-1",
            name="unknown-res",
            resource_type="aws_unknown_type",
            provider=Provider.MOCK,
            region="us-east-1",
            account_id="123",
            config={},
            tags=[],
        )
        code = generator.generate(r, IaCFormat.TERRAFORM)
        assert "aws_unknown_type" in code
        assert "Auto-generated" in code

    def test_generate_pulumi_python(self, generator, ec2_resource):
        code = generator.generate(ec2_resource, IaCFormat.PULUMI_PYTHON)
        assert "import pulumi_aws" in code
        assert "aws.ec2.Instance" in code

    def test_generate_cloudformation(self, generator, ec2_resource):
        code = generator.generate(ec2_resource, IaCFormat.CLOUDFORMATION)
        assert "AWSTemplateFormatVersion" in code
        assert "AWS::EC2::Instance" in code

    def test_generate_from_drift(self, generator, ec2_resource, sample_drift_item):
        code = generator.generate_from_drift(sample_drift_item, ec2_resource, IaCFormat.TERRAFORM)
        assert "Strata Auto-Generated" in code
        assert "Drift Type" in code

    def test_generate_batch(self, generator, resources):
        results = generator.generate_batch(resources[:3], IaCFormat.TERRAFORM)
        assert len(results) == 3
        for rid, code in results.items():
            assert isinstance(code, str)
            assert len(code) > 0

    def test_tags_included_in_output(self, generator, ec2_resource):
        code = generator.generate(ec2_resource, IaCFormat.TERRAFORM)
        assert "production" in code
        assert "platform" in code

    def test_name_sanitization(self, generator):
        r = Resource(
            id="r-1",
            name="my-resource-name",
            resource_type="aws_instance",
            provider=Provider.MOCK,
            region="us-east-1",
            account_id="123",
            config={"instance_type": "t3.micro", "ami": "ami-0"},
            tags=[],
        )
        code = generator.generate(r, IaCFormat.TERRAFORM)
        assert "my_resource_name" in code  # Hyphens replaced with underscores
