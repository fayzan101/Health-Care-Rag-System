from typing import Optional, Tuple

from fastapi import HTTPException, status

MAGIC_SIGNATURES: dict[str, list[Tuple[bytes, int]]] = {
    "pdf": [(b"%PDF", 0)],
    "png": [(b"\x89PNG\r\n\x1a\n", 0)],
    "jpg": [(b"\xff\xd8\xff", 0)],
    "jpeg": [(b"\xff\xd8\xff", 0)],
    "docx": [(b"PK\x03\x04", 0)],
    "csv": [],
    "txt": [],
    "text": [],
}

EXTENSION_ALIASES = {"jpeg": "jpg", "text": "txt"}


def normalize_file_type(file_type: str) -> str:
    ft = file_type.lower()
    return EXTENSION_ALIASES.get(ft, ft)


def detect_file_type_from_bytes(content: bytes) -> Optional[str]:
    for file_type, signatures in MAGIC_SIGNATURES.items():
        if not signatures:
            continue
        for magic, offset in signatures:
            end = offset + len(magic)
            if len(content) >= end and content[offset:end] == magic:
                return file_type
    return None


def validate_upload_content(content: bytes, declared_extension: str) -> str:
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )

    declared = normalize_file_type(declared_extension)
    detected = detect_file_type_from_bytes(content)

    text_types = {"txt", "csv"}
    if declared in text_types:
        if detected and detected != declared and declared != "csv":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"File content does not match declared type '{declared_extension}'. "
                    f"Detected: {detected}"
                ),
            )
        return declared

    if detected is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Could not verify file type for '.{declared_extension}' from content",
        )

    if normalize_file_type(detected) != declared:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"File content does not match declared type '{declared_extension}'. "
                f"Detected: {detected}"
            ),
        )

    return declared
