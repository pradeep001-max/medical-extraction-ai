from fastapi import APIRouter
from fastapi.responses import JSONResponse

from models.models import ExtractionRequest, JobResponse
from services.extraction_service import ExtractionService
from utils.exceptions import AppBaseException


router = APIRouter(prefix="/api/v1", tags=["Extraction"])


@router.post("/extraction")
def submit_extraction(
    request: ExtractionRequest,
):
    try:
        service = ExtractionService()
        response: JobResponse = service.process_medical_document(request)
        return JSONResponse(
            content=response.model_dump(),
            status_code=200
        )
    except AppBaseException as e:
        return JSONResponse(
            content={"error_code": e.error_code, "message": e.message},
            status_code=e.status_code
        )
    except Exception as e:
        return JSONResponse(
            content={"error_code": 500, "message": str(e)},
            status_code=500
        )
