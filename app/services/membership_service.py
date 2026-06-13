from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.constants.roles import (
    ADMIN_ROLES,
    CLINICAL_ROLES,
    DEFAULT_ROLE,
    ROLE_ORG_ADMIN,
    ROLE_SYSTEM_ADMIN,
    role_from_legacy_is_doctor,
)
from app.models import OrganizationMember, User


class MembershipService:
    @staticmethod
    def get_membership(
        db: Session, user_id: int, organization_id: Optional[int] = None
    ) -> Optional[OrganizationMember]:
        query = db.query(OrganizationMember).filter(OrganizationMember.user_id == user_id)
        if organization_id is not None:
            query = query.filter(OrganizationMember.organization_id == organization_id)
        return query.first()

    @staticmethod
    def get_role(db: Session, user: User) -> str:
        if not user.organization_id:
            return DEFAULT_ROLE
        membership = MembershipService.get_membership(
            db, user.id, user.organization_id
        )
        if membership:
            return membership.role
        return role_from_legacy_is_doctor(user.is_doctor)

    @staticmethod
    def add_member(
        db: Session,
        user_id: int,
        organization_id: int,
        role: str,
        invited_by: Optional[int] = None,
    ) -> OrganizationMember:
        existing = MembershipService.get_membership(db, user_id, organization_id)
        if existing:
            existing.role = role
            db.commit()
            db.refresh(existing)
            return existing

        membership = OrganizationMember(
            user_id=user_id,
            organization_id=organization_id,
            role=role,
            invited_by=invited_by,
        )
        db.add(membership)
        db.commit()
        db.refresh(membership)
        return membership

    @staticmethod
    def update_member_role(
        db: Session,
        organization_id: int,
        target_user_id: int,
        new_role: str,
    ) -> OrganizationMember:
        membership = MembershipService.get_membership(
            db, target_user_id, organization_id
        )
        if not membership:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Member not found in organization",
            )
        membership.role = new_role
        db.commit()
        db.refresh(membership)
        return membership

    @staticmethod
    def remove_member(db: Session, organization_id: int, target_user_id: int) -> bool:
        membership = MembershipService.get_membership(
            db, target_user_id, organization_id
        )
        if not membership:
            return False
        if membership.role == ROLE_ORG_ADMIN:
            admin_count = (
                db.query(OrganizationMember)
                .filter(
                    OrganizationMember.organization_id == organization_id,
                    OrganizationMember.role == ROLE_ORG_ADMIN,
                )
                .count()
            )
            if admin_count <= 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot remove the last organization admin",
                )
        user = db.query(User).filter(User.id == target_user_id).first()
        if user:
            user.organization_id = None
        db.delete(membership)
        db.commit()
        return True

    @staticmethod
    def list_members_with_roles(
        db: Session, organization_id: int
    ) -> List[dict]:
        rows = (
            db.query(User, OrganizationMember)
            .join(
                OrganizationMember,
                (OrganizationMember.user_id == User.id)
                & (OrganizationMember.organization_id == organization_id),
            )
            .filter(User.is_active.is_(True))
            .all()
        )
        return [
            {
                "id": user.id,
                "email": user.email,
                "username": user.username,
                "full_name": user.full_name,
                "role": membership.role,
                "joined_at": membership.joined_at,
            }
            for user, membership in rows
        ]

    @staticmethod
    def user_has_role(user: User, db: Session, allowed_roles: set[str]) -> bool:
        role = MembershipService.get_role(db, user)
        if role in allowed_roles:
            return True
        return role == ROLE_SYSTEM_ADMIN

    @staticmethod
    def is_clinical_user(user: User, db: Session) -> bool:
        return MembershipService.user_has_role(user, db, CLINICAL_ROLES)

    @staticmethod
    def is_admin_user(user: User, db: Session) -> bool:
        return MembershipService.user_has_role(user, db, ADMIN_ROLES)

    @staticmethod
    def resolve_registration_role(
        db: Session, organization_id: int, is_doctor: bool
    ) -> str:
        member_count = (
            db.query(OrganizationMember)
            .filter(OrganizationMember.organization_id == organization_id)
            .count()
        )
        if member_count == 0:
            return ROLE_ORG_ADMIN
        return role_from_legacy_is_doctor(is_doctor)
