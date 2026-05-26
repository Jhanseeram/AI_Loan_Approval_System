from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastmcp import FastMCP
from pydantic import BaseModel
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.models import LoanApplication, ApplicantProfileAnalysis
from shared.utils import setup_logger, assess_employment_risk

logger = setup_logger("ApplicantProfileAgent")

APPLICANT_DB = {
    "APP001": {
        "name": "John Doe",
        "employment_duration_years": 5,
        "credit_history_length_years": 10,
        "previous_defaults": 0,
        "previous_loans": 2,
    },
    "APP002": {
        "name": "Jane Smith",
        "employment_duration_years": 2,
        "credit_history_length_years": 5,
        "previous_defaults": 1,
        "previous_loans": 1,
    },
    "APP003": {
        "name": "Bob Johnson",
        "employment_duration_years": 15,
        "credit_history_length_years": 25,
        "previous_defaults": 0,
        "previous_loans": 5,
    },
}


def _do_analyze_profile(application: LoanApplication) -> ApplicantProfileAnalysis:
    history = APPLICANT_DB.get(application.applicant_id, {
        "employment_duration_years": 0,
        "credit_history_length_years": 0,
        "previous_defaults": 0,
        "previous_loans": 0,
    })

    income_score = 50
    if application.income >= 100000:
        income_score += 20
    elif application.income >= 60000:
        income_score += 10
    elif application.income < 30000:
        income_score -= 20

    if application.employment_type.value == "salaried":
        income_score += 15
    elif application.employment_type.value == "self_employed":
        income_score -= 5
    elif application.employment_type.value == "contract":
        income_score -= 10
    elif application.employment_type.value == "unemployed":
        income_score -= 30

    employment_years = history.get("employment_duration_years", 0)
    if employment_years >= 5:
        income_score += 15
    elif employment_years >= 2:
        income_score += 5

    income_stability_score = max(0, min(100, income_score))
    employment_risk = assess_employment_risk(application.employment_type.value)

    credit_history_years = history.get("credit_history_length_years", 0)
    previous_defaults = history.get("previous_defaults", 0)
    previous_loans = history.get("previous_loans", 0)
    credit_summary = (
        f"Credit history: {credit_history_years} years, "
        f"{previous_loans} previous loan(s), "
        f"{previous_defaults} default(s)"
    )

    completeness_flags = []
    is_complete = bool(
        application.applicant_id and application.age and application.income
        and application.employment_type and application.credit_score is not None
        and application.loan_amount and application.loan_tenure_months
        and application.location
    )
    if not is_complete:
        if not application.applicant_id:
            completeness_flags.append("Missing applicant ID")
        if not application.age or application.age < 18:
            completeness_flags.append("Invalid age")
        if not application.income or application.income <= 0:
            completeness_flags.append("Invalid income")

    return ApplicantProfileAnalysis(
        income_stability_score=income_stability_score,
        employment_risk=employment_risk,
        credit_history_summary=credit_summary,
        application_completeness=is_complete,
        completeness_flags=completeness_flags,
    )


# === MCP Server: ApplicantDB ===
mcp = FastMCP("ApplicantDB")


@mcp.tool
def get_applicant_history(applicant_id: str) -> dict:
    """Fetch applicant history record from the ApplicantDB."""
    return APPLICANT_DB.get(applicant_id, {
        "employment_duration_years": 0,
        "credit_history_length_years": 0,
        "previous_defaults": 0,
        "previous_loans": 0,
    })


@mcp.tool
def analyze_profile(application: dict) -> dict:
    """Analyze applicant profile: income stability, employment risk, completeness."""
    app = LoanApplication(**application)
    logger.info(f"[MCP] analyze_profile called for {app.applicant_id}")
    return _do_analyze_profile(app).model_dump(mode="json")


# === FastAPI app with MCP mounted ===
mcp_app = mcp.http_app(path="/")


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp_app.lifespan(app):
        yield


app = FastAPI(title="Applicant Profile Agent", version="1.0", lifespan=lifespan)


class ProfileRequest(BaseModel):
    application: LoanApplication


@app.post("/analyze-profile", response_model=ApplicantProfileAnalysis)
async def analyze_profile_rest(request: ProfileRequest):
    try:
        return _do_analyze_profile(request.application)
    except Exception as e:
        logger.error(f"Error analyzing profile: {e}")
        raise HTTPException(status_code=500, detail=f"Profile analysis failed: {e}")


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "Applicant Profile Agent", "mcp_server": "ApplicantDB"}


app.mount("/mcp", mcp_app)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
