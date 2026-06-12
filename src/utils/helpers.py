import json
import logging
import time
from typing import Dict

import boto3
from botocore.exceptions import ClientError

from settings.settings import settings
from utils.exceptions import AppBaseException


logger = logging.getLogger("bda_helper")


class BDAHelper:
    def __init__(self):
        self.bda_client = boto3.client(
            "bedrock-data-automation",
            region_name=settings.aws_region,
        )
        self.bda_runtime_client = boto3.client(
            "bedrock-data-automation-runtime",
            region_name=settings.aws_region,
        )
        self.s3_client = boto3.client(
            "s3",
            region_name=settings.aws_region,
        )

    def get_or_create_blueprint(self) -> str:
        """Create or retrieve existing BDA blueprint for MedicalRecord extraction."""
        schema = {
            "class": "MedicalRecord",
            "description": "Blueprint for extracting key medical record fields",
            "properties": {
                "patient_name": {
                    "type": "string",
                    "inferenceType": "explicit",
                    "instruction": "Extract the full patient name",
                },
                "patient_id": {
                    "type": "string",
                    "inferenceType": "explicit",
                    "instruction": "Extract the patient ID",
                },
                "date_of_birth": {
                    "type": "string",
                    "inferenceType": "explicit",
                    "instruction": "Extract the date of birth",
                },
                "gender": {
                    "type": "string",
                    "inferenceType": "explicit",
                    "instruction": "Extract the gender",
                },
                "visit_date": {
                    "type": "string",
                    "inferenceType": "explicit",
                    "instruction": "Extract the visit date",
                },
                "diagnosis": {
                    "type": "string",
                    "inferenceType": "explicit",
                    "instruction": "Extract the diagnosis",
                },
                "prescribed_medication": {
                    "type": "string",
                    "inferenceType": "explicit",
                    "instruction": "Extract prescribed medications",
                },
                "doctor_notes": {
                    "type": "string",
                    "inferenceType": "explicit",
                    "instruction": "Extract doctor notes",
                },
            },
        }

        try:
            logger.info("Creating blueprint '%s'...", settings.blueprint_name)
            response = self.bda_client.create_blueprint(
                blueprintName=settings.blueprint_name,
                type="DOCUMENT",
                blueprintStage="LIVE",
                schema=json.dumps(schema),
            )
            arn = response["blueprint"]["blueprintArn"]
            logger.info("Blueprint created: %s", arn)
            return arn
        except ClientError as e:
            code = e.response["Error"]["Code"]
            if code == "ConflictException":
                logger.info(
                    "Blueprint '%s' already exists, fetching ARN...",
                    settings.blueprint_name,
                )
                response = self.bda_client.list_blueprints()
                for bp in response.get("blueprints", []):
                    if bp.get("blueprintName") == settings.blueprint_name:
                        arn = bp["blueprintArn"]
                        logger.info("Found existing blueprint: %s", arn)
                        return arn
                raise AppBaseException(
                    error_code=500,
                    message=f"Blueprint '{settings.blueprint_name}' exists but ARN could not be retrieved.",
                    status_code=500,
                )
            raise AppBaseException(
                error_code=500,
                message=f"Failed to create blueprint: {str(e)}",
                status_code=500,
            )

    def update_project_with_blueprint(self, project_arn: str, blueprint_arn: str) -> str:
        """Attach the blueprint to the BDA project and wait for it to become COMPLETED."""
        standard_output_config = {
            "document": {
                "extraction": {
                    "granularity": {"types": ["DOCUMENT"]},
                    "boundingBox": {"state": "DISABLED"},
                },
                "generativeField": {"state": "DISABLED"},
                "outputFormat": {
                    "textFormat": {"types": ["PLAIN_TEXT"]},
                    "additionalFileFormat": {"state": "DISABLED"},
                },
            }
        }
        custom_output_config = {
            "blueprints": [
                {
                    "blueprintArn": blueprint_arn,
                    "blueprintStage": "LIVE",
                }
            ]
        }

        try:
            logger.info("Updating project with custom output configuration...")
            self.bda_client.update_data_automation_project(
                projectArn=project_arn,
                standardOutputConfiguration=standard_output_config,
                customOutputConfiguration=custom_output_config,
            )
            logger.info("Project updated, polling for COMPLETED status...")

            for attempt in range(20):
                status_response = self.bda_client.get_data_automation_project(
                    projectArn=project_arn
                )
                status = status_response["project"]["status"]
                logger.info(
                    "Project status: %s (attempt %s/20)", status, attempt + 1
                )
                if status == "COMPLETED":
                    logger.info("Project is ready.")
                    return project_arn
                if status == "FAILED":
                    raise AppBaseException(
                        error_code=500,
                        message="Project update failed.",
                        status_code=500,
                    )
                time.sleep(10)

            raise AppBaseException(
                error_code=500,
                message="Project did not become ready in time.",
                status_code=500,
            )
        except AppBaseException:
            raise
        except ClientError as e:
            raise AppBaseException(
                error_code=500,
                message=f"Failed to update project: {str(e)}",
                status_code=500,
            )

    def invoke_bda_job(self, project_arn: str, input_s3_uri: str) -> str:
        """Submit an async BDA extraction job and return the invocationArn."""
        self._validate_s3_uri(input_s3_uri)
        try:
            payload = {
                "inputConfiguration": {"s3Uri": input_s3_uri},
                "outputConfiguration": {"s3Uri": settings.output_s3_uri},
                "dataAutomationConfiguration": {
                    "dataAutomationProjectArn": project_arn,
                    "stage": "LIVE",
                },
                "dataAutomationProfileArn": settings.profile_arn,
            }
            logger.info("Submitting BDA job...")
            response = self.bda_runtime_client.invoke_data_automation_async(**payload)
            invocation_arn = response["invocationArn"]
            logger.info("Job submitted: %s", invocation_arn)
            return invocation_arn
        except AppBaseException:
            raise
        except Exception as e:
            raise AppBaseException(
                error_code=500,
                message=f"Failed to invoke BDA job: {str(e)}",
                status_code=500,
            )

    def wait_for_job(self, invocation_arn: str, max_attempts: int = 30) -> Dict:
        """Poll BDA job status until Success, failure, or timeout."""
        try:
            logger.info("Waiting for job completion...")
            for attempt in range(max_attempts):
                response = self.bda_runtime_client.get_data_automation_status(
                    invocationArn=invocation_arn
                )
                status = response["status"]
                logger.info(
                    "Job status: %s (attempt %s/%s)", status, attempt + 1, max_attempts
                )
                if status == "Success":
                    logger.info("Job completed successfully.")
                    return response
                if status in ["ClientError", "ServiceError"]:
                    error_msg = response.get("errorMessage", str(response))
                    raise AppBaseException(
                        error_code=500,
                        message=f"Job failed: {error_msg}",
                        status_code=500,
                    )
                time.sleep(10)
            raise AppBaseException(
                error_code=500,
                message=f"Job did not complete within {max_attempts * 10} seconds.",
                status_code=500,
            )
        except AppBaseException:
            raise
        except Exception as e:
            raise AppBaseException(
                error_code=500,
                message=f"Job status check failed: {str(e)}",
                status_code=500,
            )

    def fetch_and_display_results(self, invocation_arn: str) -> Dict:
        """Fetch the BDA job output from S3 and return as a structured dict."""
        try:
            status_response = self.bda_runtime_client.get_data_automation_status(
                invocationArn=invocation_arn
            )
            job_metadata_uri = status_response["outputConfiguration"]["s3Uri"]
            metadata = self._fetch_s3_content(job_metadata_uri)

            results = {
                "job_id": metadata.get("job_id"),
                "job_status": metadata.get("job_status"),
                "segments": [],
            }

            logger.info("Job ID: %s | Status: %s", results["job_id"], results["job_status"])

            for segment_idx, segment in enumerate(
                metadata.get("output_metadata", [{}])[0].get("segment_metadata", [])
            ):
                segment_result = {"segment_index": segment_idx}

                if "custom_output_path" in segment:
                    custom_output = self._fetch_s3_content(segment["custom_output_path"])
                    segment_result["custom_output"] = {
                        "blueprint": custom_output.get("matched_blueprint", {}).get("name"),
                        "confidence": custom_output.get("matched_blueprint", {}).get("confidence"),
                        "status": segment.get("custom_output_status"),
                        "inference_result": custom_output.get("inference_result", {}),
                    }
                else:
                    segment_result["custom_output"] = {
                        "status": segment.get("custom_output_status", "NO_MATCH"),
                        "inference_result": None,
                    }

                results["segments"].append(segment_result)

            return results
        except AppBaseException:
            raise
        except Exception as e:
            raise AppBaseException(
                error_code=500,
                message=f"Failed to fetch results: {str(e)}",
                status_code=500,
            )

    def _fetch_s3_content(self, s3_uri: str) -> Dict:
        """Download and JSON-parse a file from S3 given its s3:// URI."""
        self._validate_s3_uri(s3_uri)
        bucket, key = self._parse_s3_uri(s3_uri)
        try:
            obj = self.s3_client.get_object(Bucket=bucket, Key=key)
            return json.loads(obj["Body"].read())
        except Exception as e:
            raise AppBaseException(
                error_code=500,
                message=f"Failed to read S3 content: {str(e)}",
                status_code=500,
            )

    def _validate_s3_uri(self, s3_uri: str) -> None:
        """Raise AppBaseException if the URI is not a valid s3:// path."""
        if not s3_uri or not s3_uri.startswith("s3://"):
            raise AppBaseException(
                error_code=400,
                message="S3 URI must start with s3://",
                status_code=400,
            )
        parts = s3_uri.replace("s3://", "").split("/", 1)
        if len(parts) != 2 or not parts[1]:
            raise AppBaseException(
                error_code=400,
                message="S3 URI must be in the format s3://bucket/key",
                status_code=400,
            )

    def _parse_s3_uri(self, s3_uri: str):
        """Split a valid s3:// URI into (bucket, key)."""
        parts = s3_uri.replace("s3://", "").split("/", 1)
        return parts[0], parts[1]
