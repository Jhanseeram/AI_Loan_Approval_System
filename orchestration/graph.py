import json
from typing import TypedDict, Optional
from langgraph.graph import StateGraph, END
from fastmcp import Client
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.models import (
    LoanApplication,
    ApplicantProfileAnalysis,
    FinancialRiskAnalysis,
    LoanDecision,
    ComplianceAction,
)
from shared.utils import setup_logger
from config.settings import settings

logger = setup_logger("LangGraphWorkflow")


class LoanApplicationState(TypedDict, total=False):
    """State carried through the LangGraph workflow."""
    application: LoanApplication
    profile_analysis: Optional[ApplicantProfileAnalysis]
    risk_analysis: Optional[FinancialRiskAnalysis]
    loan_decision: Optional[LoanDecision]
    compliance_action: Optional[ComplianceAction]
    error: Optional[str]


def _mcp_url(base_url: str) -> str:
    """Build the MCP endpoint URL — agents mount their MCP server at /mcp/."""
    return f"{base_url}/mcp/"


async def _call_mcp_tool(server_url: str, tool_name: str, args: dict) -> dict:
    """Invoke a tool on a FastMCP server over streamable HTTP."""
    async with Client(server_url) as client:
        result = await client.call_tool(tool_name, args)
        if result.is_error:
            raise RuntimeError(f"MCP tool {tool_name} returned error: {result.content}")
        if result.data is not None:
            return result.data
        # Fallback: parse first text content block as JSON
        if result.content:
            return json.loads(result.content[0].text)
        raise RuntimeError(f"MCP tool {tool_name} returned no data")


async def profile_node(state: LoanApplicationState) -> dict:
    """LangGraph node: invoke ApplicantDB MCP server -> analyze_profile."""
    app = state["application"]
    logger.info(f"[LangGraph] profile_analysis: calling ApplicantDB MCP for {app.applicant_id}")
    data = await _call_mcp_tool(
        _mcp_url(settings.applicant_agent_url),
        "analyze_profile",
        {"application": app.model_dump(mode="json")},
    )
    return {"profile_analysis": ApplicantProfileAnalysis(**data)}


async def risk_node(state: LoanApplicationState) -> dict:
    """LangGraph node: invoke RiskRulesDB MCP server -> analyze_risk."""
    app = state["application"]
    logger.info(f"[LangGraph] risk_analysis: calling RiskRulesDB MCP for {app.applicant_id}")
    data = await _call_mcp_tool(
        _mcp_url(settings.risk_agent_url),
        "analyze_risk",
        {"application": app.model_dump(mode="json")},
    )
    return {"risk_analysis": FinancialRiskAnalysis(**data)}


async def decision_node(state: LoanApplicationState) -> dict:
    """LangGraph node: invoke DecisionSynthesis MCP server -> make_decision (LLM)."""
    app = state["application"]
    logger.info(f"[LangGraph] loan_decision: calling DecisionSynthesis MCP for {app.applicant_id}")
    data = await _call_mcp_tool(
        _mcp_url(settings.decision_agent_url),
        "make_decision",
        {
            "application": app.model_dump(mode="json"),
            "profile_analysis": state["profile_analysis"].model_dump(mode="json"),
            "risk_analysis": state["risk_analysis"].model_dump(mode="json"),
        },
    )
    return {"loan_decision": LoanDecision(**data)}


async def compliance_node(state: LoanApplicationState) -> dict:
    """LangGraph node: invoke NotificationSystem MCP server -> execute_action."""
    app = state["application"]
    decision = state["loan_decision"]
    logger.info(f"[LangGraph] compliance_action: calling NotificationSystem MCP for {app.applicant_id}")
    data = await _call_mcp_tool(
        _mcp_url(settings.compliance_agent_url),
        "execute_action",
        {
            "applicant_id": app.applicant_id,
            "decision": decision.model_dump(mode="json"),
        },
    )
    return {"compliance_action": ComplianceAction(**data)}


def create_loan_workflow():
    """
    Compile the LangGraph workflow:
      profile_analysis -> risk_analysis -> loan_decision -> compliance_action -> END

    Each node invokes a named MCP server (ApplicantDB / RiskRulesDB /
    DecisionSynthesis / NotificationSystem) via the FastMCP client.
    """
    workflow = StateGraph(LoanApplicationState)
    workflow.add_node("profile_analysis", profile_node)
    workflow.add_node("risk_analysis", risk_node)
    workflow.add_node("loan_decision", decision_node)
    workflow.add_node("compliance_action", compliance_node)

    workflow.set_entry_point("profile_analysis")
    workflow.add_edge("profile_analysis", "risk_analysis")
    workflow.add_edge("risk_analysis", "loan_decision")
    workflow.add_edge("loan_decision", "compliance_action")
    workflow.add_edge("compliance_action", END)

    return workflow.compile()


loan_workflow = create_loan_workflow()
