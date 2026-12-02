"""Simple retrieval over note chunks for the study assistant.

Chunks are embedded as TF-IDF vectors (word + bigram) and ranked by cosine
similarity to the question. This runs locally with no extra API key; swap
`embed` for a hosted embedding model if you need semantic matching.
"""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from academics.models import NoteChunk


def search(question, subjects, k=6, min_score=0.03):
    chunks = list(NoteChunk.objects.filter(note__subject__in=subjects).select_related("note__subject"))
    if not chunks:
        return []
    vectorizer = TfidfVectorizer(ngram_range=(1, 2), stop_words="english", sublinear_tf=True)
    try:
        matrix = vectorizer.fit_transform([c.text for c in chunks])
    except ValueError:  # empty vocabulary
        return []
    q = vectorizer.transform([question])
    scores = cosine_similarity(q, matrix)[0]
    ranked = sorted(zip(scores, chunks), key=lambda t: t[0], reverse=True)
    return [(float(s), c) for s, c in ranked[:k] if s >= min_score]
