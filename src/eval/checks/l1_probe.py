"""Re-export. Implementation lives in app.services.checks."""

from app.services.checks.l1_probe import check_l1_probe

__all__ = ["check_l1_probe"]
