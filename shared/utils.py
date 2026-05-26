import logging
from datetime import datetime
import uuid


def setup_logger(name: str, level: str = "INFO") -> logging.Logger:
    """Setup logger with consistent formatting"""
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper()))

    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    return logger


def generate_case_id() -> str:
    """Generate unique case ID for loan application"""
    timestamp = datetime.now().strftime("%Y%m%d")
    unique_id = str(uuid.uuid4())[:8]
    return f"LOAN-{timestamp}-{unique_id.upper()}"


def calculate_dti(income: float, liabilities: float, loan_amount: float, tenure_months: int) -> float:
    """Calculate debt-to-income ratio"""
    if income <= 0:
        return float('inf')

    monthly_income = income / 12
    monthly_loan_payment = loan_amount / tenure_months
    total_monthly_debt = liabilities / 12 + monthly_loan_payment

    dti = (total_monthly_debt / monthly_income) * 100
    return round(dti, 2)


def assess_credit_risk(credit_score: int) -> str:
    """Assess credit risk level based on score"""
    if credit_score >= 750:
        return "Low"
    elif credit_score >= 650:
        return "Medium"
    else:
        return "High"


def assess_employment_risk(employment_type: str) -> str:
    """Assess employment risk level"""
    risk_mapping = {
        "salaried": "Low",
        "self_employed": "Medium",
        "contract": "Medium",
        "unemployed": "High"
    }
    return risk_mapping.get(employment_type.lower(), "High")
