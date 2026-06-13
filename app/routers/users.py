from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List

from app.auth import get_current_active_user, require_org_admin
from app.database import get_db
from app.schemas import User, UserUpdate
from app.services.conversation_service import ConversationService
from app.services.document_service import DocumentService
from app.services.membership_service import MembershipService
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/analytics/documents/trend")
async def get_document_upload_trend(
    days: int = 30,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    return DocumentService.get_document_upload_trend(db, current_user.id, days)


@router.get("/analytics/documents/type-distribution")
async def get_document_type_distribution(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    return DocumentService.get_document_type_distribution(db, current_user.id)


@router.get("/analytics/documents/processed-ratio")
async def get_document_processed_ratio(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    return DocumentService.get_processed_ratio(db, current_user.id)


@router.get("/analytics/conversations/trend")
async def get_conversation_activity_trend(
    days: int = 30,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    return ConversationService.get_conversation_activity_trend(db, current_user.id, days)


@router.get("/analytics/messages/trend")
async def get_message_activity_trend(
    days: int = 30,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    return ConversationService.get_message_activity_trend(db, current_user.id, days)


@router.get("/analytics/conversations/length-distribution")
async def get_conversation_length_distribution(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    return ConversationService.get_conversation_length_distribution(
        db, current_user.id
    )


@router.get("/analytics/me")
async def get_my_analytics(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    doc_stats = DocumentService.get_document_stats(db, current_user.id)
    conv_count = ConversationService.count_user_conversations(db, current_user.id)
    msg_count = ConversationService.count_user_messages(db, current_user.id)
    return {
        "documents": doc_stats,
        "conversations": conv_count,
        "messages": msg_count,
    }


@router.get("/analytics/summary")
async def get_analytics_summary(
    current_user: User = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    return {
        "users": UserService.count_users(db),
        "documents": DocumentService.count_documents(db),
        "conversations": ConversationService.count_conversations(db),
        "messages": ConversationService.count_messages(db),
    }


@router.get("/audit/logs")
async def get_audit_logs(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    from app.models import AuditLog

    logs = (
        db.query(AuditLog)
        .order_by(AuditLog.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [
        {
            "id": log.id,
            "user_id": log.user_id,
            "action": log.action,
            "resource_type": log.resource_type,
            "resource_id": log.resource_id,
            "ip_address": log.ip_address,
            "success": log.success,
            "details": log.details,
            "created_at": log.created_at,
        }
        for log in logs
    ]


@router.get("/", response_model=List[User])
async def get_users(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(require_org_admin),
    db: Session = Depends(get_db),
):
    return UserService.get_all_users(db, skip=skip, limit=limit)


@router.get("/profile/me", response_model=User)
async def get_my_profile(current_user: User = Depends(get_current_active_user)):
    return current_user


@router.put("/profile/me", response_model=User)
async def update_my_profile(
    user_update: UserUpdate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    user = UserService.update_user(db, current_user.id, user_update)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return user


@router.get("/{user_id}", response_model=User)
async def get_user(
    user_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    if current_user.id != user_id and not MembershipService.is_clinical_user(
        current_user, db
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view this user",
        )
    user = UserService.get_user_by_id(db, user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return user


@router.put("/{user_id}", response_model=User)
async def update_user(
    user_id: int,
    user_update: UserUpdate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    if current_user.id != user_id and not MembershipService.is_clinical_user(
        current_user, db
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update this user",
        )
    user = UserService.update_user(db, user_id, user_update)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return user


@router.delete("/{user_id}")
async def delete_user(
    user_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    if current_user.id != user_id and not MembershipService.is_admin_user(
        current_user, db
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to delete this user",
        )
    success = UserService.deactivate_user(db, user_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return {"message": "User deactivated successfully"}

