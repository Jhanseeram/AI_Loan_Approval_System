import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.models import LoanApplication, LoanApplicationResponse
from shared.utils import setup_logger
from orchestration.graph import loan_workflow, LoanApplicationState

logger = setup_logger("Orchestrator")


class LoanApplicationOrchestrator:
    """
    Orchestrates the loan application workflow.

    Wires together the four domain agents (ApplicantDB, RiskRulesDB,
    DecisionSynthesis, NotificationSystem) via the LangGraph workflow defined
    in orchestration/graph.py. Each node invokes its agent's MCP server
    over streamable HTTP using the FastMCP client.
    """

    def __init__(self):
        self.workflow = loan_workflow

    async def close(self):
        # No persistent connections — fastmcp.Client is created per node call.
        return

    async def process_loan_application(self, application: LoanApplication) -> LoanApplicationResponse:
        logger.info(f"Starting LangGraph workflow for {application.applicant_id}")

        initial_state: LoanApplicationState = {
            "application": application,
            "profile_analysis": None,
            "risk_analysis": None,
            "loan_decision": None,
            "compliance_action": None,
            "error": None,
        }

        final_state = await self.workflow.ainvoke(initial_state)

        decision = final_state["loan_decision"]
        compliance = final_state["compliance_action"]
        profile = final_state["profile_analysis"]
        risk = final_state["risk_analysis"]

        logger.info(
            f"Workflow completed for {application.applicant_id}: "
            f"{decision.classification.value}, case={compliance.case_id}"
        )

        return LoanApplicationResponse(
            applicant_id=application.applicant_id,
            classification=decision.classification,
            risk_score=decision.risk_score,
            confidence_level=decision.confidence_level,
            key_decision_factors=decision.key_decision_factors,
            explanation=decision.explanation,
            case_id=compliance.case_id,
            timestamp=compliance.timestamp,
            profile_analysis=profile,
            risk_analysis=risk,
            compliance_action=compliance,
        )
