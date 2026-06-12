from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class ExtractionRequest(BaseModel):
    input_s3_uri: str


class JobResponse(BaseModel):
    job_id: str
    status: str
    message: str
    extraction_results: Optional["ExtractionResults"] = None


class ExtractionResults(BaseModel):
    segments: List[Dict[str, Any]]