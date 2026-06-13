from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Organization, User


class OrganizationService:
    @staticmethod
    def get_by_id(db: Session, organization_id: int) -> Optional[Organization]:
        return db.query(Organization).filter(Organization.id == organization_id).first()

    @staticmethod
    def get_by_name(db: Session, name: str) -> Optional[Organization]:
        return db.query(Organization).filter(Organization.name == name).first()

    @staticmethod
    def get_or_create(db: Session, name: str) -> Organization:
        normalized = name.strip()
        if not normalized:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Organization name cannot be empty",
            )

        existing = OrganizationService.get_by_name(db, normalized)
        if existing:
            return existing

        organization = Organization(name=normalized)
        try:
            db.add(organization)
            db.commit()
            db.refresh(organization)
            return organization
        except IntegrityError:
            db.rollback()
            existing = OrganizationService.get_by_name(db, normalized)
            if existing:
                return existing
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Could not create organization",
            ) from None

    @staticmethod
    def get_members(db: Session, organization_id: int) -> List[User]:
        return (
            db.query(User)
            .filter(User.organization_id == organization_id, User.is_active.is_(True))
            .all()
        )

    @staticmethod
    def ensure_user_in_organization(user: User, organization_id: int) -> None:
        if user.organization_id != organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized for this organization",
            )
