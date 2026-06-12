import uuid

from models.models import ExtractionRequest, JobResponse, ExtractionResults
from utils.helpers import BDAHelper
from utils.exceptions import AppBaseException
from settings.settings import settings


class ExtractionService:
    def __init__(self):
        self.helper = BDAHelper()

    def process_medical_document(self, request: ExtractionRequest) -> JobResponse:
        try:
            blueprint_arn = self.helper.get_or_create_blueprint()

            project_arn = self.helper.update_project_with_blueprint(
                project_arn=settings.project_arn,
                blueprint_arn=blueprint_arn,
            )

            invocation_arn = self.helper.invoke_bda_job(
                project_arn=project_arn,
                input_s3_uri=request.input_s3_uri,
            )

            job_result = self.helper.wait_for_job(invocation_arn, max_attempts=10)

            results = self.helper.fetch_and_display_results(invocation_arn)

            job_id = results.get("job_id") or invocation_arn or str(uuid.uuid4())
            job_status = results.get("job_status") or job_result.get("status", "SUCCEEDED")

            extraction_results = ExtractionResults(
                segments=results.get("segments", [])
            )

            return JobResponse(
                job_id=job_id,
                status=job_status,
                message="Extraction job submitted and processed successfully.",
                extraction_results=extraction_results,
            )
        except AppBaseException:
            raise
        except Exception as e:
            raise AppBaseException(
                error_code=500,
                message=f"Extraction failed: {str(e)}",
                status_code=500,
            )
