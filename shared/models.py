from pydantic import BaseModel, Field
from typing import Optional, List
from enum import Enum
from datetime import datetime


class EmploymentType(str, Enum):
    SALARIED = "salaried"
    SELF_EMPLOYED = "self_employed"
    CONTRACT = "contract"
    UNEMPLOYED = "unemployed"


class DecisionClassification(str, Enum):
    APPROVED = "Approved"
    REJECTED = "Rejected"
    MANUAL_REVIEW = "Requires Manual Review"


class LoanApplication(BaseModel):
    """Input model for loan application"""
    applicant_id: str = Field(..., description="Unique applicant identifier")
    age: int = Field(..., ge=18, le=100, description="Applicant age")
    income: float = Field(..., gt=0, description="Annual income")
    employment_type: EmploymentType = Field(..., description="Type of employment")
    credit_score: int = Field(..., ge=300, le=850, description="Credit score (300-850)")
    loan_amount: float = Field(..., gt=0, description="Requested loan amount")
    loan_tenure_months: int = Field(..., gt=0, description="Loan tenure in months")
    existing_liabilities: float = Field(default=0, ge=0, description="Existing liabilities")
    location: str = Field(..., description="Applicant location")
    application_timestamp: Optional[datetime] = Field(default_factory=datetime.now)


class ApplicantProfileAnalysis(BaseModel):
    """Output from Applicant Profile Agent"""
    income_stability_score: float = Field(..., ge=0, le=100)
    employment_risk: str = Field(..., description="Low/Medium/High")
    credit_history_summary: str
    application_completeness: bool
    completeness_flags: List[str] = Field(default_factory=list)


class FinancialRiskAnalysis(BaseModel):
    """Output from Financial Risk Agent"""
    debt_to_income_ratio: float = Field(..., ge=0)
    credit_score_risk_level: str = Field(..., description="Low/Medium/High")
    loan_amount_risk: str = Field(..., description="Low/Medium/High")
    anomaly_detected: bool = Field(default=False)
    anomaly_details: Optional[str] = None
    reasoning: str


class LoanDecision(BaseModel):
    """Output from Loan Decision Agent"""
    classification: DecisionClassification
    risk_score: float = Field(..., ge=0, le=100)
    confidence_level: float = Field(..., ge=0, le=100)
    key_decision_factors: List[str]
    explanation: str


class ComplianceAction(BaseModel):
    """Output from Compliance & Action Orchestrator Agent"""
    action_taken: str
    notification_sent: bool
    case_id: str
    timestamp: datetime = Field(default_factory=datetime.now)
    summary: str


class LoanApplicationResponse(BaseModel):
    """Complete response returned to UI"""
    applicant_id: str
    classification: DecisionClassification
    risk_score: float
    confidence_level: float
    key_decision_factors: List[str]
    explanation: str
    case_id: str
    timestamp: datetime

    # Detailed analysis (optional, for debugging)
    profile_analysis: Optional[ApplicantProfileAnalysis] = None
    risk_analysis: Optional[FinancialRiskAnalysis] = None
    compliance_action: Optional[ComplianceAction] = None
