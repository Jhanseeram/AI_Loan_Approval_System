from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """Centralized configuration for the loan approval system"""

    # Anthropic API
    anthropic_api_key: str

    # Microservice
    microservice_host: str = "localhost"
    microservice_port: int = 8000

    # Agent Services
    agent_base_url: str = "http://localhost"
    applicant_agent_port: int = 8001
    risk_agent_port: int = 8002
    decision_agent_port: int = 8003
    compliance_agent_port: int = 8004

    # Streamlit
    streamlit_port: int = 8501

    # Logging
    log_level: str = "INFO"

    class Config:
        env_file = ".env"
        case_sensitive = False

    @property
    def applicant_agent_url(self) -> str:
        return f"{self.agent_base_url}:{self.applicant_agent_port}"

    @property
    def risk_agent_url(self) -> str:
        return f"{self.agent_base_url}:{self.risk_agent_port}"

    @property
    def decision_agent_url(self) -> str:
        return f"{self.agent_base_url}:{self.decision_agent_port}"

    @property
    def compliance_agent_url(self) -> str:
        return f"{self.agent_base_url}:{self.compliance_agent_port}"

    @property
    def microservice_url(self) -> str:
        return f"http://{self.microservice_host}:{self.microservice_port}"


settings = Settings()
