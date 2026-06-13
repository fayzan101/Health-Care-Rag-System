"""PHI handling policies and access control rules."""

PHI_DATA_CLASSES = frozenset(
    {
        "document_content",
        "document_chunk",
        "chat_message",
        "uploaded_file",
    }
)

AUDIT_REQUIRED_ACTIONS = frozenset(
    {
        "document.upload",
        "document.read",
        "document.delete",
        "document.process",
        "rag.ask",
        "conversation.read",
        "conversation.delete",
        "user.login",
        "user.register",
    }
)

DATA_RETENTION_DAYS = 365

ALLOWED_PHI_EXPORT_ROLES = frozenset({"doctor"})


def requires_audit(action: str) -> bool:
    return action in AUDIT_REQUIRED_ACTIONS


def can_export_phi(is_doctor: bool) -> bool:
    return is_doctor
