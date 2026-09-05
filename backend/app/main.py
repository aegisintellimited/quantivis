from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import assessments, auth, organisations

app = FastAPI(
    title="AEG-8 Cyber Risk Quantification API",
    version="0.1.0",
    description=(
        "API layer for the AEG-8 platform. Authentication, organisation "
        "membership, and a minimal Assessment calibration endpoint (QUAN-37) "
        "-- no general Assessment CRUD yet. Simulation and results endpoints "
        "are added in later milestones."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(organisations.router)
app.include_router(assessments.router)
app.include_router(assessments.router_v1)


@app.get("/api/health", tags=["health"])
def health_check():
    return {"status": "ok"}
