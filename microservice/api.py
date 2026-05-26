from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import sys
import os

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shared.models import LoanApplication, LoanApplicationResponse
from shared.utils import setup_logger
from shared.storage import storage
from orchestration.orchestrator import LoanApplicationOrchestrator

logger = setup_logger("Microservice")

# Global orchestrator instance
orchestrator = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown"""
    global orchestrator

    # Startup
    logger.info("Starting Loan Approval Microservice")
    orchestrator = LoanApplicationOrchestrator()

    yield

    # Shutdown
    logger.info("Shutting down Loan Approval Microservice")
    if orchestrator:
        await orchestrator.close()


# Initialize FastAPI app
app = FastAPI(
    title="Loan Approval Microservice",
    description="Multi-Agent AI System for Intelligent Loan Approval",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware for Streamlit UI
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "service": "Loan Approval Microservice",
        "version": "1.0.0",
        "status": "running"
    }


@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "Loan Approval Microservice"
    }


@app.post("/api/v1/loan-application", response_model=LoanApplicationResponse)
async def submit_loan_application(application: LoanApplication):
    """
    Submit loan application for processing

    Args:
        application: Loan application data

    Returns:
        LoanApplicationResponse with decision and analysis
    """
    try:
        logger.info(f"Received loan application for applicant: {application.applicant_id}")

        # Validate application
        if not application.applicant_id:
            raise HTTPException(status_code=400, detail="Applicant ID is required")

        if application.age < 18 or application.age > 100:
            raise HTTPException(status_code=400, detail="Age must be between 18 and 100")

        if application.income <= 0:
            raise HTTPException(status_code=400, detail="Income must be positive")

        if application.loan_amount <= 0:
            raise HTTPException(status_code=400, detail="Loan amount must be positive")

        if application.loan_tenure_months <= 0:
            raise HTTPException(status_code=400, detail="Loan tenure must be positive")

        if application.credit_score < 300 or application.credit_score > 850:
            raise HTTPException(status_code=400, detail="Credit score must be between 300 and 850")

        # Process application through orchestrator
        result = await orchestrator.process_loan_application(application)

        logger.info(f"Application processed successfully: {application.applicant_id}, "
                    f"Decision: {result.classification.value}")

        # Save to history
        try:
            storage.save_application(
                application_data=application.model_dump(),
                response_data=result.model_dump()
            )
        except Exception as e:
            logger.warning(f"Failed to save application history: {str(e)}")

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing loan application: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Internal server error: {str(e)}"
        )


@app.get("/api/v1/status/{case_id}")
async def get_application_status(case_id: str):
    """
    Get status of a loan application by case ID

    Args:
        case_id: Case ID

    Returns:
        Application status
    """
    try:
        application = storage.get_application_by_case_id(case_id)
        if application:
            return application
        else:
            return {
                "case_id": case_id,
                "status": "not_found",
                "message": "No application found with this case ID"
            }
    except Exception as e:
        logger.error(f"Error fetching application status: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/history")
async def get_application_history(limit: int = 50):
    """
    Get recent application history

    Args:
        limit: Maximum number of applications to return (default: 50)

    Returns:
        List of recent applications
    """
    try:
        history = storage.get_all_applications(limit=limit)
        return {
            "total": len(history),
            "applications": history
        }
    except Exception as e:
        logger.error(f"Error fetching application history: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/v1/history/{applicant_id}")
async def get_applicant_history(applicant_id: str):
    """
    Get application history for a specific applicant

    Args:
        applicant_id: Applicant ID

    Returns:
        List of applications for this applicant
    """
    try:
        history = storage.get_applicant_history(applicant_id)
        return {
            "applicant_id": applicant_id,
            "total": len(history),
            "applications": history
        }
    except Exception as e:
        logger.error(f"Error fetching applicant history: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    from config.settings import settings

    uvicorn.run(
        app,
        host=settings.microservice_host,
        port=settings.microservice_port,
        log_level=settings.log_level.lower()
    )
