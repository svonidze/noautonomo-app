"""Account/backup application services shared by CLI and HTTP."""

from typing import Any
from ..account_settings import read_settings, save_profile, save_backups


class SettingsService:
    def settings(self) -> dict[str, Any]:
        return read_settings(self.config.database, self.config.private_root)

    def edit_profile(self, payload: dict, *, actor: str | None = None) -> dict:
        return save_profile(self.config.database, payload, actor=actor)

    def save_backup_settings(self, payload: dict) -> dict:
        return save_backups(self.config.database, self.config.private_root, payload)

    def google_tasks(self, operation: str, payload=None, *, scheduled=False):
        from ..google_tasks_sync import execute, SyncError
        from .common import ServiceApiError

        if self.config.public_demo:
            raise ServiceApiError(404, "not_found", "Not available")
        try:
            return execute(self, operation, payload, scheduled=scheduled)
        except SyncError as exc:
            code = str(exc)
            raise ServiceApiError(409 if code in {"stale","busy","changed"} else 503,
                                  "google_tasks_" + code, "Google Tasks: " + code) from None
        except Exception:
            raise ServiceApiError(503, "google_tasks_internal", "Google Tasks unavailable") from None
