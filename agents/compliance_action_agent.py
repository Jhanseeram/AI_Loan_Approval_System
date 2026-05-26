from contextlib import asynccontextmanager
from datetime import datetime
from fastapi import FastAPI, HTTPException
from fastmcp import FastMCP
from pydantic import BaseModel
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.models import LoanDecision, ComplianceAction, DecisionClassification
from shared.utils import setup_logger, generate_case_id

logger = setup_logger("ComplianceAgent")

NOTIFICATION_LOG: list[dict] = []


def _do_execute_action(applicant_id: str, decision: LoanDecision) -> ComplianceAction:
    case_id = generate_case_id()

    if decision.classification == DecisionClassification.APPROVED:
        action_taken = "Loan Approved - Initiated disbursement process"
        message = (
            f"Congratulations! Your loan application has been APPROVED. "
            f"Case ID: {case_id}. Loan amount will be disbursed within 3-5 business days."
        )
    elif decision.classification == DecisionClassification.REJECTED:
        action_taken = "Loan Rejected - Sent decline notification"
        message = (
            f"We regret to inform you that your loan application has been REJECTED. "
            f"Case ID: {case_id}. Reason: {decision.explanation}"
        )
    else:
        action_taken = "Flagged for Manual Review - Assigned to underwriting team"
        message = (
            f"Your loan application requires additional review. "
            f"Case ID: {case_id}. Our underwriting team will contact you within 2 business days."
        )

    notification = {
        "case_id": case_id, "applicant_id": applicant_id,
        "classification": decision.classification.value,
        "message": message, "sent_at": datetime.now().isoformat(),
        "channel": "email",
    }
    NOTIFICATION_LOG.append(notification)

    summary = (
        f"Decision: {decision.classification.value} | "
        f"Risk Score: {decision.risk_score:.1f}/100 | "
        f"Confidence: {decision.confidence_level:.1f}% | "
        f"Case ID: {case_id}"
    )
    logger.info(f"Compliance action: {action_taken} (case={case_id})")

    return ComplianceAction(
        action_taken=action_taken,
        notification_sent=True,
        case_id=case_id,
        timestamp=datetime.now(),
        summary=summary,
    )


# === MCP Server: NotificationSystem ===
mcp = FastMCP("NotificationSystem")


@mcp.tool
def send_notification(applicant_id: str, case_id: str, classification: str, message: str, channel: str = "email") -> dict:
    """Send a notification to an applicant and log it to the NotificationSystem."""
    notification = {
        "case_id": case_id, "applicant_id": applicant_id,
        "classification": classification, "message": message,
        "sent_at": datetime.now().isoformat(), "channel": channel,
    }
    NOTIFICATION_LOG.append(notification)
    logger.info(f"[MCP] send_notification: {case_id} -> {applicant_id} via {channel}")
    return {"sent": True, "case_id": case_id}


@mcp.tool
def get_notifications(case_id: str) -> dict:
    """Retrieve notification history for a case."""
    matches = [n for n in NOTIFICATION_LOG if n["case_id"] == case_id]
    return {"case_id": case_id, "count": len(matches), "notifications": matches}


@mcp.tool
def execute_action(applicant_id: str, decision: dict) -> dict:
    """Execute compliance actions (notification + audit) for a loan decision."""
    dec = LoanDecision(**decision)
    logger.info(f"[MCP] execute_action for {applicant_id}, decision={dec.classification.value}")
    return _do_execute_action(applicant_id, dec).model_dump(mode="json")


# === FastAPI app with MCP mounted ===
mcp_app = mcp.http_app(path="/")


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with mcp_app.lifespan(app):
        yield


app = FastAPI(title="Compliance & Action Orchestrator Agent", version="1.0", lifespan=lifespan)


class ComplianceRequest(BaseModel):
    applicant_id: str
    decision: LoanDecision


@app.post("/execute-action", response_model=ComplianceAction)
async def execute_action_rest(request: ComplianceRequest):
    try:
        return _do_execute_action(request.applicant_id, request.decision)
    except Exception as e:
        logger.error(f"Error executing compliance action: {e}")
        raise HTTPException(status_code=500, detail=f"Compliance action failed: {e}")


@app.get("/notifications/{case_id}")
async def get_notification_history(case_id: str):
    matches = [n for n in NOTIFICATION_LOG if n["case_id"] == case_id]
    return {"case_id": case_id, "notification_count": len(matches), "notifications": matches}


@app.get("/health")
async def health_check():
    return {"status": "healthy", "service": "Compliance & Action Orchestrator Agent", "mcp_server": "NotificationSystem"}


app.mount("/mcp", mcp_app)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8004)
