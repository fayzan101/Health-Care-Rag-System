import pytest

from tests.conftest import (
    ASPIRIN_DOC,
    LISINOPRIL_DOC,
    METFORMIN_DOC,
    answer_contains_keywords,
    index_text,
)


ACCURACY_CASES = [
    {
        "name": "metformin_side_effects",
        "document": METFORMIN_DOC,
        "question": "What are the common side effects of Metformin?",
        "expected_keywords": ["nausea", "diarrhea", "vomiting"],
        "forbidden_keywords": [],
    },
    {
        "name": "metformin_meals",
        "document": METFORMIN_DOC,
        "question": "When should patients take Metformin?",
        "expected_keywords": ["meals", "with meals"],
        "forbidden_keywords": [],
    },
    {
        "name": "aspirin_dose",
        "document": ASPIRIN_DOC,
        "question": "What is the standard low-dose aspirin regimen?",
        "expected_keywords": ["81", "milligrams", "daily"],
        "forbidden_keywords": [],
    },
    {
        "name": "lisinopril_class",
        "document": LISINOPRIL_DOC,
        "question": "What type of medication is Lisinopril?",
        "expected_keywords": ["ace inhibitor", "ace"],
        "forbidden_keywords": [],
    },
]


@pytest.mark.parametrize("case", ACCURACY_CASES, ids=[c["name"] for c in ACCURACY_CASES])
def test_rag_answer_accuracy(isolated_vector_store, case):
    user_id = 880001
    index_text(
        isolated_vector_store,
        case["document"],
        user_id=user_id,
        source=f"{case['name']}.txt",
    )

    response = isolated_vector_store.process_question(case["question"], user_id=user_id)

    assert response["confidence"] > 0.0, f"Low confidence for {case['name']}"
    assert answer_contains_keywords(response["answer"], case["expected_keywords"]), (
        f"Expected keywords {case['expected_keywords']} in answer: {response['answer']}"
    )
    for forbidden in case["forbidden_keywords"]:
        assert forbidden.lower() not in response["answer"].lower()


def test_rag_retrieval_returns_user_scoped_chunks(isolated_vector_store):
    user_a = 880010
    user_b = 880011

    index_text(isolated_vector_store, METFORMIN_DOC, user_a, "user_a_metformin.txt")
    index_text(isolated_vector_store, ASPIRIN_DOC, user_b, "user_b_aspirin.txt")

    user_a_chunks = isolated_vector_store.search_similar_chunks(
        "What are Metformin side effects?", user_id=user_a
    )
    user_b_chunks = isolated_vector_store.search_similar_chunks(
        "What are Metformin side effects?", user_id=user_b
    )

    assert len(user_a_chunks) > 0
    assert all(chunk["metadata"]["user_id"] == user_a for chunk in user_a_chunks)
    assert all(chunk["metadata"]["user_id"] == user_b for chunk in user_b_chunks)
    assert not any(chunk["metadata"]["user_id"] == user_a for chunk in user_b_chunks)
    assert not any("metformin" in chunk["content"].lower() for chunk in user_b_chunks)


def test_rag_user_isolation_in_answers(isolated_vector_store):
    user_a = 880020
    user_b = 880021

    index_text(isolated_vector_store, METFORMIN_DOC, user_a, "private_metformin.txt")

    response = isolated_vector_store.process_question(
        "What are the common side effects of Metformin?",
        user_id=user_b,
    )

    assert "couldn't find relevant information" in response["answer"].lower()
    assert response["confidence"] == 0.0


def test_rag_unknown_answer_when_context_missing(isolated_vector_store):
    user_id = 880030
    index_text(isolated_vector_store, METFORMIN_DOC, user_id, "metformin.txt")

    response = isolated_vector_store.process_question(
        "What is the capital of France?",
        user_id=user_id,
    )

    assert (
        "don't know" in response["answer"].lower()
        or "couldn't find" in response["answer"].lower()
    )


def test_rag_sources_attributed(isolated_vector_store):
    user_id = 880040
    source_name = "metformin_guide.txt"
    index_text(isolated_vector_store, METFORMIN_DOC, user_id, source_name)

    response = isolated_vector_store.process_question(
        "What medication treats type 2 diabetes?",
        user_id=user_id,
    )

    assert source_name in response["sources"]
