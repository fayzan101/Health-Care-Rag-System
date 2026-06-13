from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException, status
from app.models import User
from app.schemas import UserCreate, UserUpdate
from app.auth import get_password_hash, verify_password, create_access_token
from app.services.organization_service import OrganizationService
from app.services.membership_service import MembershipService
from typing import Optional



class UserService:
    @staticmethod
    def count_users(db: Session) -> int:
        return db.query(User).count()

    @staticmethod
    def create_user(db: Session, user_create: UserCreate) -> User:
        """Create a new user"""
        # Check if username already exists
        existing_user = db.query(User).filter(User.username == user_create.username).first()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username already registered"
            )
        # Check if email already exists
        existing_email = db.query(User).filter(User.email == user_create.email).first()
        if existing_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered"
            )
        # Create new user
        hashed_password = get_password_hash(user_create.password)
        organization_id = None
        if user_create.organization_name:
            organization = OrganizationService.get_or_create(
                db, user_create.organization_name
            )
            organization_id = organization.id

        db_user = User(
            email=user_create.email,
            username=user_create.username,
            full_name=user_create.full_name,
            hashed_password=hashed_password,
            is_doctor=user_create.is_doctor,
            organization_id=organization_id or user_create.organization_id,
        )
        try:
            db.add(db_user)
            db.commit()
            db.refresh(db_user)

            if organization_id:
                role = MembershipService.resolve_registration_role(
                    db, organization_id, user_create.is_doctor
                )
                MembershipService.add_member(
                    db, db_user.id, organization_id, role
                )
                db_user.is_doctor = user_create.is_doctor or role in {
                    "clinician",
                    "org_admin",
                    "system_admin",
                }
                db.commit()
                db.refresh(db_user)

            return db_user
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Error creating user"
            )

    @staticmethod
    def authenticate_user(db: Session, username: str, password: str) -> Optional[User]:
        """Authenticate user with username and password"""
        user = db.query(User).filter(User.username == username).first()
        if not user:
            return None
        if not verify_password(password, user.hashed_password):
            return None
        return user

    @staticmethod
    def get_user_by_id(db: Session, user_id: int) -> Optional[User]:
        """Get user by ID"""
        return db.query(User).filter(User.id == user_id).first()

    @staticmethod
    def get_user_by_username(db: Session, username: str) -> Optional[User]:
        """Get user by username"""
        return db.query(User).filter(User.username == username).first()

    @staticmethod
    def get_user_by_email(db: Session, email: str) -> Optional[User]:
        """Get user by email"""
        return db.query(User).filter(User.email == email).first()

    @staticmethod
    def update_user(db: Session, user_id: int, user_update: UserUpdate) -> Optional[User]:
        """Update user information"""
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return None
        # Update fields
        if user_update.full_name is not None:
            user.full_name = user_update.full_name
        if user_update.is_doctor is not None:
            user.is_doctor = user_update.is_doctor
        try:
            db.commit()
            db.refresh(user)
            return user
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Error updating user"
            )

    @staticmethod
    def deactivate_user(db: Session, user_id: int) -> bool:
        """Deactivate a user"""
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            return False
        user.is_active = False
        db.commit()
        return True

    @staticmethod
    def get_all_users(db: Session, skip: int = 0, limit: int = 100):
        """Get all users with pagination"""
        return db.query(User).offset(skip).limit(limit).all()

    @staticmethod
    def create_access_token_for_user(user: User) -> str:
        """Create access token for user"""
        return create_access_token(data={"sub": user.username})

