import os
import uuid
from datetime import datetime
from typing import List, Optional

from sqlalchemy import func, or_
from sqlalchemy.orm import Session
from fastapi import HTTPException, status, UploadFile

from app.models import Document, DocumentChunk
from app.services.rag_service import rag_service
from app.services.audit_service import AuditService
from app.security.encryption import decrypt_text, encrypt_text
from app.config import settings
from app.database import SessionLocal


class DocumentService:
    @staticmethod
    def _encrypt_content(content: Optional[str]) -> Optional[str]:
        if content is None:
            return None
        return encrypt_text(content)

    @staticmethod
    def _decrypt_content(content: Optional[str]) -> Optional[str]:
        if content is None:
            return None
        return decrypt_text(content)

    @staticmethod
    def get_document_upload_trend(db: Session, user_id: int, days: int = 30):
        from datetime import timedelta

        since = datetime.utcnow() - timedelta(days=days)
        q = (
            db.query(
                func.date_trunc("day", Document.uploaded_at).label("day"),
                func.count(Document.id),
            )
            .filter(Document.user_id == user_id, Document.uploaded_at >= since)
            .group_by("day")
            .order_by("day")
        )
        return [{"date": str(row[0].date()), "count": row[1]} for row in q.all()]

    @staticmethod
    def get_document_type_distribution(db: Session, user_id: int):
        q = (
            db.query(Document.file_type, func.count(Document.id))
            .filter(Document.user_id == user_id)
            .group_by(Document.file_type)
        )
        return [{"file_type": row[0], "count": row[1]} for row in q.all()]

    @staticmethod
    def get_processed_ratio(db: Session, user_id: int):
        total = (
            db.query(func.count(Document.id))
            .filter(Document.user_id == user_id)
            .scalar()
            or 0
        )
        processed = (
            db.query(func.count(Document.id))
            .filter(Document.user_id == user_id, Document.processed.is_(True))
            .scalar()
            or 0
        )
        return {
            "processed": processed,
            "unprocessed": total - processed,
            "total": total,
            "processing_rate": (processed / total * 100) if total > 0 else 0,
        }

    @staticmethod
    def count_documents(db: Session) -> int:
        return db.query(Document).count()

    @staticmethod
    def search_documents(
        db: Session,
        user_id: int,
        query: str = "",
        start_date: str = None,
        end_date: str = None,
        file_type: str = None,
        processed: bool = None,
        min_size: int = None,
        max_size: int = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Document]:
        q = db.query(Document).filter(Document.user_id == user_id)
        if query:
            q = q.filter(
                or_(
                    Document.filename.ilike(f"%{query}%"),
                    Document.original_filename.ilike(f"%{query}%"),
                )
            ).order_by(Document.uploaded_at.desc())
        if file_type:
            q = q.filter(Document.file_type == file_type)
        if processed is not None:
            q = q.filter(Document.processed == processed)
        if min_size is not None:
            q = q.filter(Document.file_size >= min_size)
        if max_size is not None:
            q = q.filter(Document.file_size <= max_size)
        if start_date:
            try:
                q = q.filter(Document.uploaded_at >= datetime.fromisoformat(start_date))
            except ValueError:
                pass
        if end_date:
            try:
                q = q.filter(Document.uploaded_at <= datetime.fromisoformat(end_date))
            except ValueError:
                pass
        if not query:
            q = q.order_by(Document.uploaded_at.desc())

        documents = q.offset(skip).limit(limit).all()
        for document in documents:
            document.content = DocumentService._decrypt_content(document.content)
        return documents

    @staticmethod
    def save_uploaded_file(content: bytes, original_filename: str, user_id: int) -> tuple:
        file_extension = os.path.splitext(original_filename)[1]
        unique_filename = f"{uuid.uuid4()}{file_extension}"
        file_path = os.path.join(settings.upload_dir, unique_filename)
        os.makedirs(settings.upload_dir, exist_ok=True)

        try:
            with open(file_path, "wb") as buffer:
                buffer.write(content)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error saving file: {str(exc)}",
            ) from exc

        return file_path, unique_filename

    @staticmethod
    def create_document(
        db: Session,
        file_path: str,
        filename: str,
        original_filename: str,
        file_size: int,
        file_type: str,
        user_id: int,
        organization_id: Optional[int] = None,
    ) -> Document:
        db_document = Document(
            filename=filename,
            original_filename=original_filename,
            file_path=file_path,
            file_size=file_size,
            file_type=file_type,
            user_id=user_id,
            organization_id=organization_id,
            processed=False,
        )

        try:
            db.add(db_document)
            db.commit()
            db.refresh(db_document)
            return db_document
        except Exception as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error creating document record: {str(exc)}",
            ) from exc

    @staticmethod
    def process_document_content(
        db: Session, document_id: int, user_id: Optional[int] = None
    ) -> bool:
        try:
            query = db.query(Document).filter(Document.id == document_id)
            if user_id is not None:
                query = query.filter(Document.user_id == user_id)
            document = query.first()
            if not document:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Document not found",
                )

            content = rag_service.process_document(
                document.file_path, document.file_type
            )
            document.content = DocumentService._encrypt_content(content)

            metadata = {
                "document_id": document_id,
                "filename": document.original_filename,
                "user_id": document.user_id,
                "organization_id": document.organization_id,
                "source": document.original_filename,
            }

            chunk_ids, chunk_texts = rag_service.add_document_to_vector_store(
                content, metadata
            )

            for i, (chunk_id, chunk_text) in enumerate(zip(chunk_ids, chunk_texts)):
                db.add(
                    DocumentChunk(
                        document_id=document_id,
                        chunk_text=DocumentService._encrypt_content(chunk_text),
                        chunk_index=i,
                        embedding_id=chunk_id,
                    )
                )

            document.processed = True
            db.commit()
            return True
        except HTTPException:
            raise
        except Exception as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error processing document: {str(exc)}",
            ) from exc

    @staticmethod
    def process_document_background(document_id: int, user_id: int):
        db = SessionLocal()
        try:
            DocumentService.process_document_content(db, document_id, user_id)
        finally:
            db.close()

    @staticmethod
    def get_user_documents(
        db: Session, user_id: int, skip: int = 0, limit: int = 100
    ) -> List[Document]:
        documents = (
            db.query(Document)
            .filter(Document.user_id == user_id)
            .offset(skip)
            .limit(limit)
            .all()
        )
        for document in documents:
            document.content = DocumentService._decrypt_content(document.content)
        return documents

    @staticmethod
    def get_document_by_id(
        db: Session, document_id: int, user_id: int
    ) -> Optional[Document]:
        document = (
            db.query(Document)
            .filter(Document.id == document_id, Document.user_id == user_id)
            .first()
        )
        if document:
            document.content = DocumentService._decrypt_content(document.content)
        return document

    @staticmethod
    def delete_document(
        db: Session,
        document_id: int,
        user_id: int,
        ip_address: Optional[str] = None,
    ) -> bool:
        document = (
            db.query(Document)
            .filter(Document.id == document_id, Document.user_id == user_id)
            .first()
        )

        if not document:
            return False

        try:
            chunks = (
                db.query(DocumentChunk)
                .filter(DocumentChunk.document_id == document_id)
                .all()
            )
            chunk_ids = [chunk.embedding_id for chunk in chunks if chunk.embedding_id]

            removed = rag_service.remove_document_vectors(
                document_id=document_id,
                user_id=user_id,
                chunk_ids=chunk_ids,
                organization_id=document.organization_id,
            )

            if os.path.exists(document.file_path):
                os.remove(document.file_path)

            db.delete(document)
            db.commit()

            AuditService.log(
                db,
                action="document.delete",
                user_id=user_id,
                resource_type="document",
                resource_id=str(document_id),
                ip_address=ip_address,
                details=f"removed_vectors={removed}",
            )
            return True
        except Exception as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error deleting document: {str(exc)}",
            ) from exc

    @staticmethod
    def get_document_chunks(
        db: Session, document_id: int, user_id: int
    ) -> List[DocumentChunk]:
        document = (
            db.query(Document)
            .filter(Document.id == document_id, Document.user_id == user_id)
            .first()
        )
        if not document:
            return []

        chunks = (
            db.query(DocumentChunk)
            .filter(DocumentChunk.document_id == document_id)
            .all()
        )
        for chunk in chunks:
            chunk.chunk_text = DocumentService._decrypt_content(chunk.chunk_text)
        return chunks

    @staticmethod
    def get_document_stats(db: Session, user_id: int) -> dict:
        total_documents = (
            db.query(Document).filter(Document.user_id == user_id).count()
        )
        processed_documents = (
            db.query(Document)
            .filter(Document.user_id == user_id, Document.processed.is_(True))
            .count()
        )
        total_chunks = (
            db.query(DocumentChunk)
            .join(Document)
            .filter(Document.user_id == user_id)
            .count()
        )

        return {
            "total_documents": total_documents,
            "processed_documents": processed_documents,
            "total_chunks": total_chunks,
            "processing_rate": (
                (processed_documents / total_documents * 100)
                if total_documents > 0
                else 0
            ),
        }
