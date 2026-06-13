import logging
from typing import Optional

from sqlalchemy.orm import Session

from app.models import AuditLog

logger = logging.getLogger(__name__)


class AuditService:
    @staticmethod
    def log(
        db: Session,
        *,
        action: str,
        user_id: Optional[int] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        success: bool = True,
        details: Optional[str] = None,
    ) -> None:
        entry = AuditLog(
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip_address,
            user_agent=user_agent,
            success=success,
            details=details,
        )
        try:
            db.add(entry)
            db.commit()
        except Exception as exc:
            db.rollback()
            logger.error("Failed to write audit log: %s", exc)

        logger.info(
            "audit action=%s user_id=%s resource=%s:%s success=%s",
            action,
            user_id,
            resource_type,
            resource_id,
            success,
        )
