"""Re-export. Implementation lives in app.config."""

from app.config import load_config, repo_root

__all__ = ["load_config", "repo_root"]
