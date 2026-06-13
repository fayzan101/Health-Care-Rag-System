import json
from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.models import ChatMessage, Conversation, User
from app.security.encryption import decrypt_text, encrypt_text
from app.services.audit_service import AuditService
from app.services.rag_service import rag_service
from app.config import settings


class ConversationService:

    @staticmethod
    def get_conversation_activity_trend(db: Session, user_id: int, days: int = 30):
        """Return conversation creation counts per day for the last N days (for trend chart)"""
        from sqlalchemy import func
        from datetime import datetime, timedelta
        since = datetime.utcnow() - timedelta(days=days)
        q = db.query(
            func.date_trunc('day', Conversation.created_at).label('day'),
            func.count(Conversation.id)
        ).filter(
            Conversation.user_id == user_id,
            Conversation.created_at >= since
        ).group_by('day').order_by('day')
        return [{'date': str(row[0].date()), 'count': row[1]} for row in q.all()]

    @staticmethod
    def get_message_activity_trend(db: Session, user_id: int, days: int = 30):
        """Return message counts per day for the last N days (for trend chart)"""
        from sqlalchemy import func
        from datetime import datetime, timedelta
        from app.models import ChatMessage
        since = datetime.utcnow() - timedelta(days=days)
        q = db.query(
            func.date_trunc('day', ChatMessage.timestamp).label('day'),
            func.count(ChatMessage.id)
        ).join(Conversation).filter(
            Conversation.user_id == user_id,
            ChatMessage.timestamp >= since
        ).group_by('day').order_by('day')
        return [{'date': str(row[0].date()), 'count': row[1]} for row in q.all()]

    @staticmethod
    def get_conversation_length_distribution(db: Session, user_id: int):
        """Return distribution of conversation lengths (number of messages per conversation)"""
        from sqlalchemy import func
        from app.models import ChatMessage
        q = db.query(
            Conversation.id,
            func.count(ChatMessage.id).label('message_count')
        ).join(ChatMessage).filter(
            Conversation.user_id == user_id
        ).group_by(Conversation.id)
        # Return as a list of {conversation_id, message_count}
        return [{'conversation_id': row[0], 'message_count': row[1]} for row in q.all()]

    @staticmethod
    def count_user_conversations(db: Session, user_id: int) -> int:
        return db.query(Conversation).filter(Conversation.user_id == user_id).count()

    @staticmethod
    def count_user_messages(db: Session, user_id: int) -> int:
        from app.models import ChatMessage
        return db.query(ChatMessage).join(Conversation).filter(Conversation.user_id == user_id).count()

    @staticmethod
    def count_conversations(db: Session) -> int:
        return db.query(Conversation).count()

    @staticmethod
    def count_messages(db: Session) -> int:
        return db.query(ChatMessage).count()

    @staticmethod
    def search_conversations(
        db: Session,
        user_id: int,
        query: str = "",
        start_date: str = None,
        end_date: str = None,
        title: str = None,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Conversation]:
        q = db.query(Conversation).filter(Conversation.user_id == user_id)
        if title:
            q = q.filter(Conversation.title.ilike(f"%{title}%"))
        if query:
            subq = select(ChatMessage.conversation_id).where(
                ChatMessage.content.ilike(f"%{query}%")
            )
            q = q.filter(
                or_(
                    Conversation.title.ilike(f"%{query}%"),
                    Conversation.id.in_(subq),
                )
            ).order_by(Conversation.updated_at.desc())
        if start_date:
            try:
                q = q.filter(
                    Conversation.created_at >= datetime.fromisoformat(start_date)
                )
            except ValueError:
                pass
        if end_date:
            try:
                q = q.filter(
                    Conversation.created_at <= datetime.fromisoformat(end_date)
                )
            except ValueError:
                pass
        if not query:
            q = q.order_by(Conversation.updated_at.desc())
        return q.offset(skip).limit(limit).all()
    @staticmethod
    def create_conversation(
        db: Session,
        user_id: int,
        title: Optional[str] = None,
        organization_id: Optional[int] = None,
    ) -> Conversation:
        db_conversation = Conversation(
            user_id=user_id,
            title=title or "New Conversation",
            organization_id=organization_id,
        )
        
        try:
            db.add(db_conversation)
            db.commit()
            db.refresh(db_conversation)
            return db_conversation
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error creating conversation: {str(e)}"
            )
    
    @staticmethod
    def get_user_conversations(db: Session, user_id: int, skip: int = 0, limit: int = 100) -> List[Conversation]:
        """Get all conversations for a specific user"""
        return db.query(Conversation).filter(
            Conversation.user_id == user_id
        ).order_by(Conversation.updated_at.desc()).offset(skip).limit(limit).all()
    
    @staticmethod
    def get_conversation_by_id(db: Session, conversation_id: int, user_id: int) -> Optional[Conversation]:
        """Get a specific conversation by ID (user must own it)"""
        return db.query(Conversation).filter(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id
        ).first()
    
    @staticmethod
    def delete_conversation(db: Session, conversation_id: int, user_id: int) -> bool:
        """Delete a conversation and all its messages"""
        conversation = db.query(Conversation).filter(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id
        ).first()
        
        if not conversation:
            return False
        
        try:
            # Delete all messages first
            db.query(ChatMessage).filter(
                ChatMessage.conversation_id == conversation_id
            ).delete()
            
            # Delete conversation
            db.delete(conversation)
            db.commit()
            return True
            
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error deleting conversation: {str(e)}"
            )
    
    @staticmethod
    def add_message(
        db: Session,
        conversation_id: int,
        message_type: str,
        content: str,
        sources: Optional[str] = None,
    ) -> ChatMessage:
        db_message = ChatMessage(
            conversation_id=conversation_id,
            message_type=message_type,
            content=encrypt_text(content),
            sources=sources,
        )
        
        try:
            db.add(db_message)
            db.commit()
            db.refresh(db_message)
            return db_message
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error adding message: {str(e)}"
            )
    
    @staticmethod
    def get_conversation_messages(db: Session, conversation_id: int, user_id: int, skip: int = 0, limit: int = 100) -> List[ChatMessage]:
        """Get all messages for a specific conversation"""
        # First verify user owns the conversation
        conversation = db.query(Conversation).filter(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id
        ).first()
        
        if not conversation:
            return []
        
        return db.query(ChatMessage).filter(
            ChatMessage.conversation_id == conversation_id
        ).order_by(ChatMessage.timestamp.asc()).offset(skip).limit(limit).all()

    @staticmethod
    def get_decrypted_conversation_messages(
        db: Session, conversation_id: int, user_id: int, skip: int = 0, limit: int = 100
    ) -> List[ChatMessage]:
        messages = ConversationService.get_conversation_messages(
            db, conversation_id, user_id, skip, limit
        )
        for message in messages:
            message.content = decrypt_text(message.content)
        return messages
    
    @staticmethod
    def _build_conversation_history(
        messages: List[ChatMessage],
    ) -> List[dict]:
        return [
            {
                "role": message.message_type,
                "content": decrypt_text(message.content),
            }
            for message in messages
            if message.content
        ]

    @staticmethod
    def process_question(
        db: Session,
        user_id: int,
        question: str,
        conversation_id: Optional[int] = None,
        ip_address: Optional[str] = None,
    ) -> dict:
        """Process a question and return answer with conversation context"""
        try:
            user = db.query(User).filter(User.id == user_id).first()
            organization_id = user.organization_id if user else None

            conversation_history: List[dict] = []
            if conversation_id:
                conversation = db.query(Conversation).filter(
                    Conversation.id == conversation_id,
                    Conversation.user_id == user_id
                ).first()
                if not conversation:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Conversation not found"
                    )
                prior_messages = ConversationService.get_conversation_messages(
                    db, conversation_id, user_id, limit=settings.conversation_history_limit
                )
                conversation_history = ConversationService._build_conversation_history(
                    prior_messages
                )
            else:
                title = question[:50] + "..." if len(question) > 50 else question
                conversation = ConversationService.create_conversation(
                    db, user_id, title, organization_id=organization_id
                )
                conversation_id = conversation.id
            
            ConversationService.add_message(db, conversation_id, "user", question)
            
            rag_response = rag_service.process_question(
                question,
                user_id=user_id,
                conversation_history=conversation_history,
                organization_id=organization_id,
            )

            sources_json = None
            if rag_response["sources"]:
                sources_json = json.dumps(rag_response["sources"])
            
            ConversationService.add_message(
                db, 
                conversation_id, 
                "assistant", 
                rag_response["answer"],
                sources_json
            )
            
            # Update conversation timestamp
            conversation.updated_at = datetime.utcnow()
            db.commit()

            AuditService.log(
                db,
                action="rag.ask",
                user_id=user_id,
                resource_type="conversation",
                resource_id=str(conversation_id),
                ip_address=ip_address,
                details=f"method={rag_response.get('method', 'unknown')}",
            )
            
            return {
                "answer": rag_response["answer"],
                "sources": rag_response["sources"],
                "conversation_id": conversation_id,
                "confidence": rag_response.get("confidence", 0.0),
                "method": rag_response.get("method", "unknown"),
            }
            
        except Exception as e:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error processing question: {str(e)}"
            )
    
    @staticmethod
    def update_conversation_title(db: Session, conversation_id: int, user_id: int, title: str) -> bool:
        """Update conversation title"""
        conversation = db.query(Conversation).filter(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id
        ).first()
        
        if not conversation:
            return False
        
        conversation.title = title
        db.commit()
        return True
    
    @staticmethod
    def get_conversation_summary(db: Session, user_id: int) -> dict:
        """Get summary of user's conversations"""
        total_conversations = db.query(Conversation).filter(
            Conversation.user_id == user_id
        ).count()
        
        total_messages = db.query(ChatMessage).join(Conversation).filter(
            Conversation.user_id == user_id
        ).count()
        
        recent_conversations = db.query(Conversation).filter(
            Conversation.user_id == user_id
        ).order_by(Conversation.updated_at.desc()).limit(5).all()
        
        return {
            "total_conversations": total_conversations,
            "total_messages": total_messages,
            "recent_conversations": [
                {
                    "id": conv.id,
                    "title": conv.title,
                    "updated_at": conv.updated_at
                }
                for conv in recent_conversations
            ]
        }
