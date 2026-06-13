
from pydantic import BaseModel, EmailStr
from typing import Optional, List
from datetime import datetime

# Organization schemas
class OrganizationBase(BaseModel):
    name: str

class OrganizationCreate(OrganizationBase):
    pass

class Organization(OrganizationBase):
    id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    class Config:
        from_attributes = True


class OrganizationMemberResponse(BaseModel):
    id: int
    email: EmailStr
    username: str
    full_name: Optional[str] = None
    role: str
    joined_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class OrganizationMemberRoleUpdate(BaseModel):
    role: str


# User schemas
class UserBase(BaseModel):
    email: EmailStr
    username: str
    full_name: Optional[str] = None
    is_doctor: bool = False
    organization_id: Optional[int] = None


class UserCreate(UserBase):
    password: str
    organization_name: Optional[str] = None


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    is_doctor: Optional[bool] = None


class User(UserBase):
    id: int
    is_active: bool
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


# Authentication schemas
class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    username: Optional[str] = None


class LoginRequest(BaseModel):
    username: str
    password: str


# Document schemas
class DocumentBase(BaseModel):
    original_filename: str
    file_type: str
    organization_id: Optional[int] = None


class DocumentCreate(DocumentBase):
    pass


class Document(DocumentBase):
    id: int
    filename: str
    file_path: str
    file_size: int
    content: Optional[str] = None
    user_id: int
    uploaded_at: datetime
    processed: bool
    
    class Config:
        from_attributes = True


class DocumentChunk(BaseModel):
    id: int
    chunk_text: str
    chunk_index: int
    embedding_id: Optional[str] = None
    
    class Config:
        from_attributes = True


# Conversation schemas
class ConversationBase(BaseModel):
    title: Optional[str] = None
    organization_id: Optional[int] = None


class ConversationCreate(ConversationBase):
    pass


class Conversation(ConversationBase):
    id: int
    user_id: int
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


# Chat message schemas
class ChatMessageBase(BaseModel):
    content: str
    message_type: str  # "user" or "assistant"


class ChatMessageCreate(ChatMessageBase):
    conversation_id: int


class ChatMessage(ChatMessageBase):
    id: int
    conversation_id: int
    timestamp: datetime
    sources: Optional[str] = None
    
    class Config:
        from_attributes = True


# RAG schemas
class QuestionRequest(BaseModel):
    question: str
    conversation_id: Optional[int] = None


class QuestionResponse(BaseModel):
    answer: str
    sources: List[str]
    conversation_id: int
    confidence: Optional[float] = None
    method: Optional[str] = None


# File upload schemas
class FileUploadResponse(BaseModel):
    filename: str
    original_filename: str
    file_size: int
    message: str


# Health check schema
class HealthCheck(BaseModel):
    status: str
    timestamp: datetime

