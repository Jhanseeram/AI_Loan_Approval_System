import json
import re
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastmcp import FastMCP
from pydantic import BaseModel
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.models import (
    LoanApplication, ApplicantProfileAnalysis, FinancialRiskAnalysis,
    LoanDecision, DecisionClassification,
)
from shared.utils import setup_logger
from config.settings import settings

# Anthropic Agent SDK (claude-agent-sdk) - required for LLM synthesis
from claude_agent_sdk import query, ClaudeAgentOptions, AssistantMessage, TextBlock

# Ensure the SDK / underlying CLI sees the API key.
os.environ.setdefault("ANTHROPIC_API_KEY", settings.anthropic_api_key)

logger = setup_logger("LoanDecisionAgent")

CLAUDE_MODEL = "claude-sonnet-4-6"

DECISION_GUIDELINES = {
    "Approved": {
        "risk_score_max": 35,
        "credit_score_min": 650,
        "dti_max_percent": 45,
        "note": "No major anomalies.",
    },
    "Rejected": {
        "risk_score_min_exclusive": 60,
        "credit_score_max_exclusive": 600,
        "dti_min_percent": 50,
        "note": "Or significant risk factors present.",
    },
    "Requires Manual Review": {
        "note": "Borderline cases, anomalies present, or unclear risk profile.",
    },
}


def calculate_overall_risk_score(
    credit_score: int, dti_ratio: float, employment_risk: str,
    income: float, loan_amount: float, anomaly_detected: bool,
) -> float:
    if credit_score >= 750: credit_points = 5
    elif credit_score >= 700: credit_points = 10
    elif credit_score >= 650: credit_points = 20
    elif credit_score >= 600: credit_points = 30
    else: credit_points = 40

    if dti_ratio < 30: dti_points = 5
    elif dti_ratio < 40: dti_points = 15
    elif dti_ratio < 50: dti_points = 25
    else: dti_points = 30

    employment_points = {"Low": 3, "Medium": 10, "High": 15}.get(employment_risk, 15)

    loan_to_income = loan_amount / income if income > 0 else 10
    if loan_to_income < 2: loan_points = 2
    elif loan_to_income < 3: loan_points = 5
    elif loan_to_income < 4: loan_points = 8
    else: loan_points = 10

    anomaly_points = 5 if anomaly_detected else 0
    return min(credit_points + dti_points + employment_points + loan_points + anomaly_points, 100)


def _classification_from_string(s: str) -> DecisionClassification:
    s_low = s.strip().lower()
    if "approved" in s_low or s_low == "approve":
        return DecisionClassification.APPROVED
    if "rejected" in s_low or s_low == "reject":
        return DecisionClassification.REJECTED
    return DecisionClassification.MANUAL_REVIEW


def _rule_based_fallback(
    application: LoanApplication, profile: ApplicantProfileAnalysis,
    risk: FinancialRiskAnalysis, risk_score: float,
) -> LoanDecision:
    if risk_score <= 35 and application.credit_score >= 650 and risk.debt_to_income_ratio < 45:
        cls = DecisionClassification.APPROVED
        explanation = "Approved based on strong credit profile and low risk indicators."
    elif risk_score > 60 or application.credit_score < 600 or risk.debt_to_income_ratio >= 50:
        cls = DecisionClassification.REJECTED
        explanation = "Rejected due to high risk profile."
    else:
        cls = DecisionClassification.MANUAL_REVIEW
        explanation = "Manual review required due to moderate risk factors."
    return LoanDecision(
        classification=cls, risk_score=risk_score, confidence_level=70,
        key_decision_factors=[
            f"Overall risk score: {risk_score:.1f}/100",
            f"Credit score: {application.credit_score}",
            f"DTI ratio: {risk.debt_to_income_ratio:.1f}%",
        ],
        explanation=explanation,
    )


async def _llm_synthesize_decision(
    application: LoanApplication, profile: ApplicantProfileAnalysis,
    risk: FinancialRiskAnalysis, risk_score: float,
) -> LoanDecision:
    """Call Claude Sonnet 4.6 via the Anthropic Agent SDK to synthesize a decision."""

    context = f"""Loan Application Decision Analysis

Applicant: {application.applicant_id}, age {application.age}, in {application.location}
Income: ${application.income:,.2f} ({application.employment_type.value})
Credit Score: {application.credit_score}
Loan: ${application.loan_amount:,.2f} over {application.loan_tenure_months} months
Existing Liabilities: ${application.existing_liabilities:,.2f}

Profile Analysis:
- Income Stability Score: {profile.income_stability_score}/100
- Employment Risk: {profile.employment_risk}
- {profile.credit_history_summary}
- Application Complete: {profile.application_completeness}

Risk Analysis:
- Debt-to-Income: {risk.debt_to_income_ratio:.1f}%
- Credit Score Risk Level: {risk.credit_score_risk_level}
- Loan Amount Risk: {risk.loan_amount_risk}
- Anomaly Detected: {risk.anomaly_detected}
{f"- Anomaly Details: {risk.anomaly_details}" if risk.anomaly_details else ""}

Overall Risk Score (computed): {risk_score:.1f}/100 (lower is better)

Decision Guidelines:
- Approved: risk_score ≤35, credit ≥650, DTI <45%, no major anomalies
- Rejected: risk_score >60, OR credit <600, OR DTI ≥50%, OR significant risk factors
- Requires Manual Review: borderline, anomalies present, or unclear risk profile
"""

    prompt = f"""{context}

Make the loan decision now. Respond with ONLY a single JSON object (no markdown, no commentary):
{{
  "classification": "Approved" | "Rejected" | "Requires Manual Review",
  "confidence_level": <integer 0-100>,
  "key_decision_factors": [<3-5 short strings>],
  "explanation": "<2-3 sentence explanation>"
}}"""

    options = ClaudeAgentOptions(
        model=CLAUDE_MODEL,
        system_prompt=(
            "You are an expert loan underwriter with deep knowledge of credit risk "
            "assessment and lending standards. Respond ONLY with a single valid JSON "
            "object matching the schema requested by the user. Do not wrap it in "
            "markdown fences. Do not include any prose before or after the JSON."
        ),
        max_turns=1,
        allowed_tools=[],
    )

    text_chunks: list[str] = []
    async for msg in query(prompt=prompt, options=options):
        if isinstance(msg, AssistantMessage):
            for block in msg.content:
                if isinstance(block, TextBlock):
                    text_chunks.append(block.text)

    raw = "".join(text_chunks).strip()
    if not raw:
        raise RuntimeError("Empty response from Claude Agent SDK")

    # Tolerate accidental ```json fences
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", raw, re.DOTALL)
    if fenced:
        raw = fenced.group(1)
    else:
        # Fallback: grab the first {...} block
        brace = re.search(r"\{.*\}", raw, re.DOTALL)
        if brace:
            raw = brace.group(0)

    parsed = json.loads(raw)

    return LoanDecision(
        classification=_classification_from_string(parsed["classification"]),
        risk_score=risk_score,
        confidence_level=float(parsed.get("confidence_level", 70)),
        key_decision_factors=list(parsed.get("key_decision_factors", [])),
        explanation=str(parsed.get("explanation", "")),
    )


async def _do_make_decision(
    application: LoanApplication, profile: ApplicantProfileAnalysis,
    risk: FinancialRiskAnalysis,
) -> LoanDecision:
    risk_score = calculate_overall_risk_score(
        credit_score=application.credit_score,
        dti_ratio=risk.debt_to_income_ratio,
        employment_risk=profile.employment_risk,
        income=application.income,
        loan_amount=application.loan_amount,
        anomaly_detected=risk.anomaly_detected,
    )
    try:
        decision = await _llm_synthesize_decision(application, profile, risk, risk_score)
        logger.info(
            f"LLM (Claude {CLAUDE_MODEL}) decision for {application.applicant_id}: "
            f"{decision.classification.value}, confidence={decision.confidence_level:.1f}%"
        )
        return decision
    except Exception as e:
        logger.warning(f"LLM synthesis failed ({e}), falling back to rule-based decision")
        return _rule_based_fallback(application, profile, risk, risk_score)


# === MCP Server: DecisionSynthesis ===
mcp = FastMCP("DecisionSynthesis")


@mcp.tool
def get_decision_guidelines() -> dict:
    """Return current decision thresholds / guidelines used by the underwriter."""
    return DECISION_GUIDELINES


@mcp.tool
def compute_risk_score(
    credit_score: int, dti_ratio: float, employment_risk: str,
    income: float, loan_amount: float, anomaly_detected: bool,
) -> float:
    """Compute the deterministic overall risk score (0-100, lower is better)."""
    return calculate_overall_risk_score(
        credit_score, dti_ratio, employment_risk, income, loan_amount, anomaly_detected,
    )


@mcp.tool
async def make_decision(
    application: dict, profile_analysis: dict, risk_analysis: dict,
) -> dict:
    """Synthesize a final loan decision using Claude Sonnet 4.6 via Anthropic Agent SDK."""
    app = LoanApplication(**application)
    profile = ApplicantProfileAnalysis(**profile_analysis)
    risk = FinancialRiskAnalysis(**risk_analysis)
    logger.info(f"[MCP] make_decision called for {app.applicant_id}")
    decision = await _do_make_decision(app, profile, risk)
    return decision.model_dump(mode="json")


# === FastAPI app with MCP mounted ===
mcp_app = mcp.http_app(path="/")


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp_app.lifespan(app):
        yield


app = FastAPI(title="Loan Decision Agent", version="1.0", lifespan=lifespan)


class DecisionRequest(BaseModel):
    application: LoanApplication
    profile_analysis: ApplicantProfileAnalysis
    risk_analysis: FinancialRiskAnalysis


@app.post("/make-decision", response_model=LoanDecision)
async def make_decision_rest(request: DecisionRequest):
    try:
        return await _do_make_decision(request.application, request.profile_analysis, request.risk_analysis)
    except Exception as e:
        logger.error(f"Error making decision: {e}")
        raise HTTPException(status_code=500, detail=f"Decision failed: {e}")


@app.get("/health")
async def health_check():
    return {
        "status": "healthy", "service": "Loan Decision Agent",
        "mcp_server": "DecisionSynthesis", "llm_model": CLAUDE_MODEL,
        "sdk": "claude-agent-sdk",
    }


app.mount("/mcp", mcp_app)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8003)
