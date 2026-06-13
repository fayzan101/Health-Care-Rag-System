import logging
import os
import uuid
from typing import Any, Dict, List, Optional, Tuple

import PyPDF2
from langchain_core.documents import Document
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_text_splitters import RecursiveCharacterTextSplitter
from transformers import pipeline

from app.config import settings
from app.services.generative_llm import generative_llm
from app.utils.pdf_parser import extract_pdf_text

logger = logging.getLogger(__name__)


class RAGService:
    UNKNOWN_ANSWER = "I don't know based on the provided documents."
    SYNTHESIS_KEYWORDS = (
        "summarize",
        "summary",
        "compare",
        "difference",
        "explain",
        "overall",
        "relationship",
        "why",
        "how do",
        "describe",
    )

    def __init__(self):
        self.embeddings = None
        self.text_splitter = None
        self.vector_store = None
        self.qa_pipeline = None
        self.reranker = None
        self._initialized = False
        self._models_loading = False
        self._models_ready = False

    def _initialize(self):
        if self._initialized:
            return
        try:
            self.embeddings = HuggingFaceEmbeddings(
                model_name=settings.embedding_model_name,
                encode_kwargs={"normalize_embeddings": settings.normalize_embeddings},
            )
            self.text_splitter = RecursiveCharacterTextSplitter(
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
                length_function=len,
            )
            self._load_vector_store()
        except Exception as exc:
            logger.warning("Could not initialize embeddings: %s", exc)
            self.text_splitter = RecursiveCharacterTextSplitter(
                chunk_size=settings.chunk_size,
                chunk_overlap=settings.chunk_overlap,
                length_function=len,
            )
        self._initialized = True

    def _initialize_qa(self):
        if self.qa_pipeline is not None:
            return
        logger.info("Loading extractive QA model: %s", settings.qa_model_name)
        self.qa_pipeline = pipeline(
            "question-answering",
            model=settings.qa_model_name,
            tokenizer=settings.qa_model_name,
        )

    def _initialize_reranker(self):
        if not settings.enable_reranker or self.reranker is not None:
            return
        try:
            from sentence_transformers import CrossEncoder

            logger.info("Loading reranker model: %s", settings.reranker_model_name)
            self.reranker = CrossEncoder(settings.reranker_model_name)
        except Exception as exc:
            logger.warning("Could not load reranker: %s", exc)

    def _initialize_generative(self):
        generative_llm.load()

    def _load_vector_store(self):
        vector_store_path = settings.vector_store_path
        if os.path.exists(os.path.join(vector_store_path, "index.faiss")):
            try:
                self.vector_store = FAISS.load_local(
                    vector_store_path,
                    self.embeddings,
                    allow_dangerous_deserialization=True,
                )
                return
            except Exception as exc:
                logger.error("Error loading vector store: %s", exc)

        self.vector_store = FAISS.from_texts(
            ["__system_placeholder__"],
            self.embeddings,
            metadatas=[{
                "user_id": -1,
                "organization_id": -1,
                "source": "system",
                "document_id": -1,
            }],
            ids=["__system_placeholder__"],
        )
        self._save_vector_store()

    def _save_vector_store(self):
        if self.vector_store:
            self.vector_store.save_local(settings.vector_store_path)

    def health_status(self) -> dict:
        self._initialize()
        return {
            "embeddings_loaded": self.embeddings is not None,
            "embedding_model": settings.embedding_model_name,
            "vector_store_loaded": self.vector_store is not None,
            "extractive_qa_loaded": self.qa_pipeline is not None,
            "generative_qa_loaded": generative_llm.backend is not None,
            "generative_backend": generative_llm.backend,
            "generative_health": generative_llm.health(),
            "reranker_loaded": self.reranker is not None,
            "reranker_enabled": settings.enable_reranker,
            "models_ready": self._models_ready,
            "models_loading": self._models_loading,
        }

    def warmup_models(self):
        if self._models_ready:
            return
        self._models_loading = True
        try:
            self._initialize()
            self._initialize_qa()
            self._initialize_reranker()
            self._initialize_generative()
            self._models_ready = True
            logger.info("All RAG models loaded and ready")
        finally:
            self._models_loading = False

    def extract_text_from_pdf(self, file_path: str) -> str:
        try:
            return extract_pdf_text(file_path)
        except Exception as exc:
            logger.warning("PyMuPDF extraction failed, falling back to PyPDF2: %s", exc)
            try:
                with open(file_path, "rb") as file:
                    pdf_reader = PyPDF2.PdfReader(file)
                    return "\n".join(page.extract_text() or "" for page in pdf_reader.pages)
            except Exception as fallback_exc:
                raise Exception(f"Error extracting text from PDF: {fallback_exc}") from fallback_exc

    def extract_text_from_txt(self, file_path: str) -> str:
        try:
            with open(file_path, "r", encoding="utf-8") as file:
                return file.read()
        except Exception as exc:
            raise Exception(f"Error reading text file: {exc}") from exc

    def extract_text_from_docx(self, file_path: str) -> str:
        try:
            from docx import Document as DocxDocument

            doc = DocxDocument(file_path)
            return "\n".join(para.text for para in doc.paragraphs)
        except Exception as exc:
            raise Exception(f"Error extracting text from DOCX: {exc}") from exc

    def extract_text_from_csv(self, file_path: str) -> str:
        try:
            import csv

            with open(file_path, "r", encoding="utf-8") as file:
                reader = csv.reader(file)
                return "\n".join(", ".join(row) for row in reader)
        except Exception as exc:
            raise Exception(f"Error reading CSV file: {exc}") from exc

    def extract_text_from_image(self, file_path: str) -> str:
        try:
            from PIL import Image
            import pytesseract

            image = Image.open(file_path)
            return pytesseract.image_to_string(image)
        except Exception as exc:
            raise Exception(f"Error extracting text from image: {exc}") from exc

    def process_document(self, file_path: str, file_type: str) -> str:
        ft = file_type.lower()
        extractors = {
            "pdf": self.extract_text_from_pdf,
            "txt": self.extract_text_from_txt,
            "text": self.extract_text_from_txt,
            "docx": self.extract_text_from_docx,
            "csv": self.extract_text_from_csv,
            "jpg": self.extract_text_from_image,
            "jpeg": self.extract_text_from_image,
            "png": self.extract_text_from_image,
        }
        extractor = extractors.get(ft)
        if not extractor:
            raise ValueError(f"Unsupported file type: {file_type}")
        return extractor(file_path)

    def create_chunks(self, text: str) -> List[str]:
        self._initialize()
        if self.text_splitter:
            return self.text_splitter.split_text(text)
        words = text.split()
        chunks = []
        for i in range(0, len(words), settings.chunk_size):
            chunks.append(" ".join(words[i : i + settings.chunk_size]))
        return chunks

    def add_document_to_vector_store(
        self, text: str, metadata: Dict[str, Any]
    ) -> Tuple[List[str], List[str]]:
        self._initialize()
        chunks = self.create_chunks(text)
        chunk_ids: List[str] = []

        if not self.vector_store or not self.embeddings:
            return [str(uuid.uuid4()) for _ in chunks], chunks

        documents = []
        for chunk in chunks:
            chunk_id = str(uuid.uuid4())
            chunk_ids.append(chunk_id)
            documents.append(
                Document(
                    page_content=chunk,
                    metadata={**metadata, "chunk_id": chunk_id},
                )
            )

        if documents:
            self.vector_store.add_documents(documents, ids=chunk_ids)
            self._save_vector_store()

        return chunk_ids, chunks

    def remove_document_vectors(
        self,
        document_id: int,
        user_id: int,
        chunk_ids: Optional[List[str]] = None,
        organization_id: Optional[int] = None,
    ) -> int:
        self._initialize()
        if not self.vector_store:
            return 0

        ids_to_delete: List[str] = []
        docstore = self.vector_store.docstore._dict

        if chunk_ids:
            for chunk_id in chunk_ids:
                if chunk_id in docstore and chunk_id != "__system_placeholder__":
                    ids_to_delete.append(chunk_id)

        for docstore_id, doc in docstore.items():
            if docstore_id == "__system_placeholder__":
                continue
            meta = doc.metadata or {}
            if meta.get("document_id") != document_id:
                continue
            if organization_id is not None:
                if meta.get("organization_id") != organization_id:
                    continue
            elif meta.get("user_id") != user_id:
                continue
            if docstore_id not in ids_to_delete:
                ids_to_delete.append(docstore_id)

        if not ids_to_delete:
            return 0

        self.vector_store.delete(ids_to_delete)
        self._save_vector_store()
        logger.info(
            "Removed %s vectors for document_id=%s user_id=%s",
            len(ids_to_delete),
            document_id,
            user_id,
        )
        return len(ids_to_delete)

    def search_similar_chunks(
        self,
        query: str,
        user_id: int,
        organization_id: Optional[int] = None,
        top_k: int = 5,
    ) -> List[Dict[str, Any]]:
        self._initialize()

        if not self.vector_store or not self.embeddings:
            return []

        try:
            if organization_id is not None:
                search_filter = {"organization_id": organization_id}
            else:
                search_filter = {"user_id": user_id}

            candidate_count = (
                settings.retrieval_candidate_count
                if settings.enable_reranker
                else top_k * 3
            )
            results = self.vector_store.similarity_search_with_score(
                query,
                k=candidate_count,
                filter=search_filter,
            )
            filtered = []
            for doc, score in results:
                meta = doc.metadata or {}
                if organization_id is not None:
                    if meta.get("organization_id") != organization_id:
                        continue
                elif meta.get("user_id") != user_id:
                    continue
                filtered.append(
                    {
                        "content": doc.page_content,
                        "metadata": meta,
                        "score": score,
                    }
                )

            if settings.enable_reranker and filtered:
                self._initialize_reranker()

            if settings.enable_reranker and self.reranker and filtered:
                pairs = [[query, chunk["content"]] for chunk in filtered]
                rerank_scores = self.reranker.predict(pairs)
                for index, rerank_score in enumerate(rerank_scores):
                    filtered[index]["rerank_score"] = float(rerank_score)
                filtered.sort(key=lambda item: item["rerank_score"], reverse=True)

            return filtered[:top_k]
        except Exception as exc:
            logger.error("Error searching vector store: %s", exc)
            return []

    def _build_retrieval_query(
        self, question: str, conversation_history: Optional[List[Dict[str, str]]] = None
    ) -> str:
        if not conversation_history:
            return question

        recent_user_messages = [
            msg["content"]
            for msg in conversation_history[-settings.conversation_history_limit :]
            if msg.get("role") == "user" and msg.get("content")
        ]
        if not recent_user_messages:
            return question

        return f"{' '.join(recent_user_messages)} {question}".strip()

    def _needs_synthesis(self, question: str, context_chunks: List[Dict[str, Any]]) -> bool:
        q = question.lower()
        return any(keyword in q for keyword in self.SYNTHESIS_KEYWORDS)

    def _extractive_answer(
        self, question: str, context_chunks: List[Dict[str, Any]]
    ) -> Tuple[Optional[str], float]:
        self._initialize_qa()
        best_answer = None
        best_score = 0.0

        for chunk in context_chunks:
            result = self.qa_pipeline(question=question, context=chunk["content"])
            score = float(result.get("score", 0.0))
            answer = (result.get("answer") or "").strip()
            if score > best_score and answer:
                best_score = score
                best_answer = answer

        return best_answer, best_score

    def _generative_answer(
        self,
        question: str,
        context_chunks: List[Dict[str, Any]],
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        self._initialize_generative()
        context = "\n\n".join(chunk["content"] for chunk in context_chunks[:5])

        history_lines = []
        if conversation_history:
            for msg in conversation_history[-settings.conversation_history_limit :]:
                role = msg.get("role", "user")
                content = msg.get("content", "")
                if content:
                    history_lines.append(f"{role}: {content}")

        history_text = "\n".join(history_lines) if history_lines else "None"
        prompt = (
            "You are a medical assistant. Answer using ONLY the context below. "
            f"If the answer is not in the context, say: {self.UNKNOWN_ANSWER}\n\n"
            f"Previous conversation:\n{history_text}\n\n"
            f"Context:\n{context}\n\n"
            f"Question: {question}\nAnswer:"
        )

        result = generative_llm.generate(
            prompt, max_new_tokens=settings.generative_max_tokens
        )
        answer = result.strip()
        if self.UNKNOWN_ANSWER.lower() in answer.lower():
            return self.UNKNOWN_ANSWER
        return answer

    def generate_answer(
        self,
        question: str,
        context_chunks: List[Dict[str, Any]],
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> Tuple[str, float, str]:
        if not context_chunks:
            return self.UNKNOWN_ANSWER, 0.0, "none"

        extractive_answer, extractive_score = self._extractive_answer(
            question, context_chunks
        )
        use_generative = (
            extractive_score < settings.qa_confidence_threshold
            or self._needs_synthesis(question, context_chunks)
        )

        if not use_generative and extractive_answer:
            return extractive_answer, extractive_score, "extractive"

        generative_answer = self._generative_answer(
            question, context_chunks, conversation_history
        )
        if generative_answer and generative_answer != self.UNKNOWN_ANSWER:
            confidence = max(extractive_score, 0.35)
            return generative_answer, confidence, "generative"

        if extractive_answer and extractive_score >= settings.qa_confidence_threshold:
            return extractive_answer, extractive_score, "extractive"

        return self.UNKNOWN_ANSWER, extractive_score, "none"

    def _answer_supported_by_context(
        self, answer: str, context_chunks: List[Dict[str, Any]]
    ) -> bool:
        answer_lower = answer.lower().strip()
        if not answer_lower:
            return False

        for chunk in context_chunks:
            if answer_lower in chunk["content"].lower():
                return True

        words = [word for word in answer_lower.split() if len(word) > 3]
        if not words:
            return False

        for chunk in context_chunks:
            content = chunk["content"].lower()
            matches = sum(1 for word in words if word in content)
            if matches >= max(1, len(words) // 2):
                return True
        return False

    def process_question(
        self,
        question: str,
        user_id: int,
        conversation_history: Optional[List[Dict[str, str]]] = None,
        organization_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        retrieval_query = self._build_retrieval_query(question, conversation_history)
        similar_chunks = self.search_similar_chunks(
            retrieval_query,
            user_id=user_id,
            organization_id=organization_id,
            top_k=settings.rerank_top_k if settings.enable_reranker else 5,
        )

        if not similar_chunks:
            return {
                "answer": (
                    "I couldn't find relevant information in your uploaded documents to "
                    "answer your question. Please upload relevant medical documents or "
                    "try rephrasing your question."
                ),
                "sources": [],
                "confidence": 0.0,
                "method": "none",
            }

        answer, confidence, method = self.generate_answer(
            question, similar_chunks, conversation_history
        )

        if answer != self.UNKNOWN_ANSWER and not self._answer_supported_by_context(
            answer, similar_chunks
        ):
            answer = self.UNKNOWN_ANSWER
            confidence = 0.0
            method = "none"

        sources = []
        for chunk in similar_chunks:
            source = chunk.get("metadata", {}).get("source")
            if source and source not in sources:
                sources.append(source)

        if answer == self.UNKNOWN_ANSWER:
            confidence = 0.0
        else:
            distance = similar_chunks[0]["score"]
            retrieval_confidence = max(0.0, min(1.0, 1.0 / (1.0 + distance)))
            confidence = max(confidence, retrieval_confidence * 0.5)

        return {
            "answer": answer,
            "sources": sources,
            "confidence": round(confidence, 3),
            "method": method,
        }


rag_service = RAGService()
