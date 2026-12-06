import pytest
from pydantic import ValidationError
from app.main import FeedbackIn
from app.rag import chunk_resume

def test_chunk_bounds():
    chunks = chunk_resume("\n\n".join(["x" * 300] * 10), size=700)
    assert len(chunks) >= 2
    assert all(len(c) <= 700 for c in chunks)

def test_chunk_empty():
    assert chunk_resume("") == []

def test_feedback_signal_literal():
    FeedbackIn(vacancy_id="superjob:1", signal="up")
    with pytest.raises(ValidationError):
        FeedbackIn(vacancy_id="superjob:1", signal="meh")