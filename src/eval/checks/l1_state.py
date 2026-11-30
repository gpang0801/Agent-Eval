"""Re-export. Implementation lives in app.services.checks."""

from app.services.checks.l1_state import check_l1_state

__all__ = ["check_l1_state"]
