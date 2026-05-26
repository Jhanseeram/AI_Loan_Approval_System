import json
import os
from datetime import datetime
from typing import List, Optional
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ApplicationStorage:
    """Simple file-based storage for loan application history"""

    def __init__(self, storage_dir: str = "data"):
        path = Path(storage_dir)
        if not path.is_absolute():
            path = _PROJECT_ROOT / path
        self.storage_dir = path
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.history_file = self.storage_dir / "application_history.json"
        
        # Initialize file if it doesn't exist
        if not self.history_file.exists():
            self._write_history([])
    
    def _read_history(self) -> List[dict]:
        """Read history from file"""
        try:
            with open(self.history_file, 'r') as f:
                return json.load(f)
        except Exception:
            return []
    
    def _write_history(self, history: List[dict]):
        """Write history to file"""
        with open(self.history_file, 'w') as f:
            json.dump(history, f, indent=2, default=str)
    
    def save_application(self, application_data: dict, response_data: dict):
        """
        Save a processed loan application
        
        Args:
            application_data: Original application data
            response_data: Processing result/response
        """
        history = self._read_history()
        
        # Create history entry
        entry = {
            "applicant_id": application_data.get("applicant_id"),
            "case_id": response_data.get("case_id"),
            "timestamp": response_data.get("timestamp", datetime.now().isoformat()),
            "classification": response_data.get("classification"),
            "risk_score": response_data.get("risk_score"),
            "confidence_level": response_data.get("confidence_level"),
            "loan_amount": application_data.get("loan_amount"),
            "credit_score": application_data.get("credit_score"),
            "income": application_data.get("income"),
            "explanation": response_data.get("explanation"),
            "key_decision_factors": response_data.get("key_decision_factors", [])
        }
        
        # Add to beginning (most recent first)
        history.insert(0, entry)
        
        # Keep only last 100 applications
        history = history[:100]
        
        self._write_history(history)
    
    def get_all_applications(self, limit: Optional[int] = 50) -> List[dict]:
        """
        Get all application history
        
        Args:
            limit: Maximum number of applications to return
            
        Returns:
            List of application history entries
        """
        history = self._read_history()
        return history[:limit] if limit else history
    
    def get_applicant_history(self, applicant_id: str) -> List[dict]:
        """
        Get application history for a specific applicant
        
        Args:
            applicant_id: Applicant ID
            
        Returns:
            List of applications for this applicant
        """
        history = self._read_history()
        return [app for app in history if app.get("applicant_id") == applicant_id]
    
    def get_application_by_case_id(self, case_id: str) -> Optional[dict]:
        """
        Get application by case ID
        
        Args:
            case_id: Case ID
            
        Returns:
            Application data or None
        """
        history = self._read_history()
        for app in history:
            if app.get("case_id") == case_id:
                return app
        return None


# Global storage instance
storage = ApplicationStorage()
