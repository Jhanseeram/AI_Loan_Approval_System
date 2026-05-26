from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastmcp import FastMCP
from pydantic import BaseModel
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.models import LoanApplication, FinancialRiskAnalysis
from shared.utils import setup_logger, calculate_dti, assess_credit_risk

logger = setup_logger("FinancialRiskAgent")

RISK_RULES = {
    "dti_thresholds": {"low_max": 30, "medium_max": 45},
    "credit_score_thresholds": {"low_min": 750, "medium_min": 650},
    "loan_to_income_thresholds": {"low_max": 2, "medium_max": 4},
    "anomaly_rules": {
        "age_min": 21, "age_max": 70,
        "income_max": 500000,
        "loan_to_income_max": 5,
        "loan_amount_min": 1000,
        "tenure_min": 6, "tenure_max": 360,
    },
}


def _do_analyze_risk(application: LoanApplication) -> FinancialRiskAnalysis:
    dti_ratio = calculate_dti(
        application.income, application.existing_liabilities,
        application.loan_amount, application.loan_tenure_months,
    )
    credit_risk_level = assess_credit_risk(application.credit_score)
    loan_to_income = application.loan_amount / application.income if application.income > 0 else float("inf")

    if loan_to_income < 2 and application.credit_score >= 700:
        loan_amount_risk = "Low"
    elif loan_to_income < 3 and application.credit_score >= 650:
        loan_amount_risk = "Medium"
    elif loan_to_income < 4:
        loan_amount_risk = "Medium"
    else:
        loan_amount_risk = "High"

    anomalies = []
    if application.age < 21 or application.age > 70:
        anomalies.append(f"Unusual age: {application.age}")
    if application.income > 500000:
        anomalies.append(f"Very high income: ${application.income}")
    if loan_to_income > 5:
        anomalies.append("Loan amount significantly exceeds income")
    if application.loan_amount < 1000:
        anomalies.append(f"Unusually low loan amount: ${application.loan_amount}")
    if application.loan_tenure_months < 6:
        anomalies.append(f"Very short tenure: {application.loan_tenure_months} months")
    elif application.loan_tenure_months > 360:
        anomalies.append(f"Very long tenure: {application.loan_tenure_months} months")

    anomaly_detected = bool(anomalies)
    anomaly_details = "; ".join(anomalies) if anomalies else None

    dti_band = "Low" if dti_ratio < 30 else "Medium" if dti_ratio < 45 else "High"
    reasoning = (
        f"DTI ratio: {dti_ratio:.1f}% ({dti_band} risk). "
        f"Credit score: {application.credit_score} ({credit_risk_level} risk). "
        f"Loan-to-income ratio: {loan_to_income:.2f}x ({loan_amount_risk} risk)"
    )
    if anomaly_detected:
        reasoning += f". Anomalies detected: {len(anomalies)}"

    return FinancialRiskAnalysis(
        debt_to_income_ratio=dti_ratio,
        credit_score_risk_level=credit_risk_level,
        loan_amount_risk=loan_amount_risk,
        anomaly_detected=anomaly_detected,
        anomaly_details=anomaly_details,
        reasoning=reasoning,
    )


# === MCP Server: RiskRulesDB ===
mcp = FastMCP("RiskRulesDB")


@mcp.tool
def get_risk_rules() -> dict:
    """Fetch the active risk rules / thresholds used by the underwriting engine."""
    return RISK_RULES


@mcp.tool
def compute_dti(income: float, existing_liabilities: float, loan_amount: float, loan_tenure_months: int) -> float:
    """Compute the debt-to-income ratio (percent)."""
    return calculate_dti(income, existing_liabilities, loan_amount, loan_tenure_months)


@mcp.tool
def analyze_risk(application: dict) -> dict:
    """Analyze financial risk for a loan application using RiskRulesDB."""
    app = LoanApplication(**application)
    logger.info(f"[MCP] analyze_risk called for {app.applicant_id}")
    return _do_analyze_risk(app).model_dump(mode="json")


# === FastAPI app with MCP mounted ===
mcp_app = mcp.http_app(path="/")


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp_app.lifespan(app):
        yield


app = FastAPI(title="Financial Risk Analysis Agent", version="1.0", lifespan=lifespan)


class RiskRequest(BaseModel):
    application: LoanApplication


@app.post("/analyze-risk", response_model=FinancialRiskAnalysis)
async def analyze_risk_rest(request: RiskRequest):
    try:
        return _do_analyze_risk(request.application)
    except Exception as e:
        logger.error(f"Error analyzing risk: {e}")
        raise HTTPException(status_code=500, detail=f"Risk analysis failed: {e}")


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "Financial Risk Analysis Agent", "mcp_server": "RiskRulesDB"}


app.mount("/mcp", mcp_app)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8002)
