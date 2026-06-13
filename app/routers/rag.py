from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from typing import List

from app.auth import get_current_active_user
from app.database import get_db
from app.models import User
from app.schemas import ChatMessage, Conversation, QuestionRequest, QuestionResponse
from app.services.conversation_service import ConversationService

router = APIRouter(prefix="/rag", tags=["retrieval-augmented-generation"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"

@router.get("/conversations/search", response_model=List[Conversation])
async def search_conversations(
    q: str = "",
    title: str = None,
    start_date: str = None,
    end_date: str = None,
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Advanced search for conversations by title, message content, and date range"""
    conversations = ConversationService.search_conversations(
        db=db,
        user_id=current_user.id,
        query=q,
        title=title,
        start_date=start_date,
        end_date=end_date,
        skip=skip,
        limit=limit
    )
    return conversations


@router.post("/ask", response_model=QuestionResponse)
async def ask_question(
    request: Request,
    question_request: QuestionRequest,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    try:
        response = ConversationService.process_question(
            db=db,
            user_id=current_user.id,
            question=question_request.question,
            conversation_id=question_request.conversation_id,
            ip_address=_client_ip(request),
        )

        return QuestionResponse(
            answer=response["answer"],
            sources=response["sources"],
            conversation_id=response["conversation_id"],
            confidence=response.get("confidence"),
            method=response.get("method"),
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing question: {str(e)}"
        )


@router.get("/conversations", response_model=List[Conversation])
async def get_my_conversations(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Get current user's conversations"""
    conversations = ConversationService.get_user_conversations(
        db, current_user.id, skip, limit
    )
    return conversations


@router.get("/conversations/summary")
async def get_conversation_summary(
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Get conversation summary for current user"""
    summary = ConversationService.get_conversation_summary(db, current_user.id)
    return summary


@router.post("/conversations/new")
async def create_new_conversation(
    title: str = "New Conversation",
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Create a new empty conversation"""
    conversation = ConversationService.create_conversation(
        db, current_user.id, title
    )
    return {
        "message": "Conversation created successfully",
        "conversation_id": conversation.id,
        "title": conversation.title
    }


@router.get("/conversations/{conversation_id}", response_model=Conversation)
async def get_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Get a specific conversation by ID"""
    conversation = ConversationService.get_conversation_by_id(
        db, conversation_id, current_user.id
    )
    if not conversation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found"
        )
    
    return conversation


@router.get("/conversations/{conversation_id}/messages", response_model=List[ChatMessage])
async def get_conversation_messages(
    conversation_id: int,
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Get all messages for a specific conversation"""
    messages = ConversationService.get_decrypted_conversation_messages(
        db, conversation_id, current_user.id, skip, limit
    )
    return messages


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Delete a conversation and all its messages"""
    success = ConversationService.delete_conversation(
        db, conversation_id, current_user.id
    )
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found"
        )
    
    return {"message": "Conversation deleted successfully"}


@router.put("/conversations/{conversation_id}/title")
async def update_conversation_title(
    conversation_id: int,
    title: str,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    """Update conversation title"""
    success = ConversationService.update_conversation_title(
        db, conversation_id, current_user.id, title
    )
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found"
        )
    
    return {"message": "Conversation title updated successfully"}

