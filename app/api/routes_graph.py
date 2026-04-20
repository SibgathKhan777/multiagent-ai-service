from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.graph.workflow import run_workflow

router = APIRouter(prefix="/graph", tags=["graph"])


class IdeaRequest(BaseModel):
    idea: str
    task_id: str = ""
    callback_url: str = ""


class WorkflowResponse(BaseModel):
    architecture: str
    code: str
    review_score: int
    review_feedback: str
    tests: str
    final_project: str


@router.post("/run", response_model=WorkflowResponse)
def run_graph_endpoint(body: IdeaRequest):
    if not body.idea.strip():
        raise HTTPException(status_code=422, detail="'idea' must not be empty.")
    try:
        result = run_workflow(body.idea, task_id=body.task_id, callback_url=body.callback_url)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return result
