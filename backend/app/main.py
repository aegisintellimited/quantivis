from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import assessments, auth, organisations

app = FastAPI(
    title="Quantivis Cyber Risk Quantification API",
    version="1.0.0",
    description=(
        "API layer for the Quantivis platform. Provides authentication, "
        "organisation management, assessment lifecycle governance, FAIR-based "
        "calibration, Review Gate controls, authoritative Monte Carlo simulation "
        "with analytical provenance, Programme Value synthesis, Leave-One-Out "
        "Control Contribution, prospective What-If investment analysis, and "
        "executive reporting."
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
