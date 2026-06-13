from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy.orm import Session
from typing import List

from app.auth import get_current_active_user
from app.config import settings
from app.database import get_db
from app.models import User
from app.schemas import Document, FileUploadResponse
from app.services.audit_service import AuditService
from app.services.document_service import DocumentService
from app.utils.file_validation import validate_upload_content

router = APIRouter(prefix="/documents", tags=["documents"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


@router.get("/search", response_model=List[Document])
async def search_documents(
    q: str = "",
    start_date: str = None,
    end_date: str = None,
    file_type: str = None,
    processed: bool = None,
    min_size: int = None,
    max_size: int = None,
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    return DocumentService.search_documents(
        db=db,
        user_id=current_user.id,
        query=q,
        start_date=start_date,
        end_date=end_date,
        file_type=file_type,
        processed=processed,
        min_size=min_size,
        max_size=max_size,
        skip=skip,
        limit=limit,
    )


@router.post("/upload", response_model=FileUploadResponse)
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    allowed_types = ["pdf", "txt", "docx", "csv", "jpg", "jpeg", "png"]
    file_extension = file.filename.split(".")[-1].lower() if "." in file.filename else ""

    if file_extension not in allowed_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File type not supported. Allowed types: {', '.join(allowed_types)}",
        )

    content = await file.read()
    if len(content) > settings.max_file_size:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File size too large. Maximum size: 10MB",
        )

    validate_upload_content(content, file_extension)

    try:
        file_path, filename = DocumentService.save_uploaded_file(
            content, file.filename, current_user.id
        )

        document = DocumentService.create_document(
            db=db,
            file_path=file_path,
            filename=filename,
            original_filename=file.filename,
            file_size=len(content),
            file_type=file_extension,
            user_id=current_user.id,
            organization_id=current_user.organization_id,
        )

        background_tasks.add_task(
            DocumentService.process_document_background,
            document.id,
            current_user.id,
        )

        AuditService.log(
            db,
            action="document.upload",
            user_id=current_user.id,
            resource_type="document",
            resource_id=str(document.id),
            ip_address=_client_ip(request),
            details=f"filename={file.filename}",
        )

        return FileUploadResponse(
            filename=filename,
            original_filename=file.filename,
            file_size=len(content),
            message="Document uploaded successfully and queued for processing",
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error uploading document: {str(exc)}",
        ) from exc


@router.get("/", response_model=List[Document])
async def get_my_documents(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    return DocumentService.get_user_documents(db, current_user.id, skip, limit)


@router.get("/{document_id}", response_model=Document)
async def get_document(
    request: Request,
    document_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    document = DocumentService.get_document_by_id(db, document_id, current_user.id)
    if not document:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    AuditService.log(
        db,
        action="document.read",
        user_id=current_user.id,
        resource_type="document",
        resource_id=str(document_id),
        ip_address=_client_ip(request),
    )
    return document


@router.delete("/{document_id}")
async def delete_document(
    request: Request,
    document_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    success = DocumentService.delete_document(
        db, document_id, current_user.id, ip_address=_client_ip(request)
    )
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )
    return {"message": "Document deleted successfully"}


@router.post("/{document_id}/process")
async def process_document(
    request: Request,
    document_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    try:
        success = DocumentService.process_document_content(
            db, document_id, current_user.id
        )
        if success:
            AuditService.log(
                db,
                action="document.process",
                user_id=current_user.id,
                resource_type="document",
                resource_id=str(document_id),
                ip_address=_client_ip(request),
            )
            return {"message": "Document processed successfully"}
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing document: {str(exc)}",
        ) from exc


@router.get("/stats/summary")
async def get_document_stats(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    return DocumentService.get_document_stats(db, current_user.id)


@router.get("/{document_id}/chunks")
async def get_document_chunks(
    document_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    chunks = DocumentService.get_document_chunks(db, document_id, current_user.id)
    return {"chunks": chunks, "total": len(chunks)}
