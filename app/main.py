from fastapi import FastAPI

from app.api.routes_crew import router as crew_router
from app.api.routes_graph import router as graph_router
from app.api.routes_validate import router as validate_router

app = FastAPI(title="multiagent-ai-service")

app.include_router(crew_router)
app.include_router(graph_router)
app.include_router(validate_router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "ai-service"}
