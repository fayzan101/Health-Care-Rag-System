from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import get_current_active_user, require_org_admin
from app.constants.roles import ALL_ROLES, ROLE_ORG_ADMIN
from app.database import get_db
from app.models import User
from app.schemas import (
    Organization,
    OrganizationCreate,
    OrganizationMemberResponse,
    OrganizationMemberRoleUpdate,
)
from app.services.membership_service import MembershipService
from app.services.organization_service import OrganizationService

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.post("/", response_model=Organization, status_code=status.HTTP_201_CREATED)
async def create_organization(
    payload: OrganizationCreate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    if current_user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User already belongs to an organization",
        )
    organization = OrganizationService.get_or_create(db, payload.name)
    current_user.organization_id = organization.id
    db.commit()
    db.refresh(current_user)
    MembershipService.add_member(
        db,
        current_user.id,
        organization.id,
        ROLE_ORG_ADMIN,
    )
    return organization


@router.get("/me", response_model=Organization)
async def get_my_organization(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    if not current_user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User is not assigned to an organization",
        )
    organization = OrganizationService.get_by_id(db, current_user.organization_id)
    if not organization:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )
    return organization


@router.get("/me/members", response_model=List[OrganizationMemberResponse])
async def get_organization_members(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    if not current_user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User is not assigned to an organization",
        )
    return MembershipService.list_members_with_roles(
        db, current_user.organization_id
    )


@router.patch(
    "/me/members/{user_id}/role",
    response_model=OrganizationMemberResponse,
)
async def update_member_role(
    user_id: int,
    payload: OrganizationMemberRoleUpdate,
    current_user: User = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    if payload.role not in ALL_ROLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role. Allowed: {', '.join(sorted(ALL_ROLES))}",
        )
    if not current_user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User is not assigned to an organization",
        )
    membership = MembershipService.update_member_role(
        db,
        current_user.organization_id,
        user_id,
        payload.role,
    )
    member_user = next(
        (
            member
            for member in OrganizationService.get_members(db, current_user.organization_id)
            if member.id == user_id
        ),
        None,
    )
    if not member_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found",
        )
    return {
        "id": member_user.id,
        "email": member_user.email,
        "username": member_user.username,
        "full_name": member_user.full_name,
        "role": membership.role,
        "joined_at": membership.joined_at,
    }


@router.delete("/me/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_organization_member(
    user_id: int,
    current_user: User = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    if not current_user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User is not assigned to an organization",
        )
    if user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use account settings to leave the organization",
        )
    removed = MembershipService.remove_member(
        db, current_user.organization_id, user_id
    )
    if not removed:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Member not found",
        )
