from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.crews.software_factory_crew import run_crew

router = APIRouter(prefix="/crew", tags=["crew"])


class IdeaRequest(BaseModel):
    idea: str


class CrewResponse(BaseModel):
    architecture: str
    code: str
    review: str
    tests: str
    final_project: str


@router.post("/run", response_model=CrewResponse)
def run_crew_endpoint(body: IdeaRequest):
    if not body.idea.strip():
        raise HTTPException(status_code=422, detail="'idea' must not be empty.")
    try:
        result = run_crew(body.idea)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return result
