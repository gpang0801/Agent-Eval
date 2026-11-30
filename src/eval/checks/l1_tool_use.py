"""Re-export. Implementation lives in app.services.checks."""

from app.services.checks.l1_tool_use import check_l1_tool_use

__all__ = ["check_l1_tool_use"]
