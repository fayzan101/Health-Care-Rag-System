from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import LoginRequest, Token, User, UserCreate
from app.auth import get_current_active_user
from app.services.audit_service import AuditService
from app.services.user_service import UserService

router = APIRouter(prefix="/auth", tags=["authentication"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


@router.post("/register", response_model=User, status_code=status.HTTP_201_CREATED)
async def register(
    request: Request,
    user_create: UserCreate,
    db: Session = Depends(get_db),
):
    try:
        user = UserService.create_user(db, user_create)
        AuditService.log(
            db,
            action="user.register",
            user_id=user.id,
            resource_type="user",
            resource_id=str(user.id),
            ip_address=_client_ip(request),
        )
        return user
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error during registration: {str(exc)}",
        ) from exc


@router.post("/login", response_model=Token)
async def login(
    request: Request,
    login_request: LoginRequest,
    db: Session = Depends(get_db),
):
    try:
        user = UserService.authenticate_user(
            db,
            login_request.username,
            login_request.password,
        )

        if not user:
            AuditService.log(
                db,
                action="user.login",
                resource_type="user",
                ip_address=_client_ip(request),
                success=False,
                details=f"username={login_request.username}",
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Incorrect username or password",
                headers={"WWW-Authenticate": "Bearer"},
            )

        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Inactive user",
            )

        access_token = UserService.create_access_token_for_user(user)
        AuditService.log(
            db,
            action="user.login",
            user_id=user.id,
            resource_type="user",
            resource_id=str(user.id),
            ip_address=_client_ip(request),
        )

        return {"access_token": access_token, "token_type": "bearer"}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error during login: {str(exc)}",
        ) from exc


@router.get("/me", response_model=User)
async def get_current_user_info(current_user: User = Depends(get_current_active_user)):
    return current_user


@router.post("/logout")
async def logout():
    return {"message": "Successfully logged out"}
