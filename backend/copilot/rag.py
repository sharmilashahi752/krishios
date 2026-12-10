"""Retrieval-augmented generation pieces: text extraction, chunking,
embeddings (Gemini) and hybrid search (pgvector or NumPy cosine + keywords)."""
import io
import logging
import math
import re
from collections import Counter

import numpy as np
from django.conf import settings
from django.db import connection
from django.db.models import Q

from .fields import pgvector_enabled
from .models import EMBED_DIM, DocumentChunk, KnowledgeDocument

log = logging.getLogger(__name__)

# ---------------------------------------------------------------- extraction


def extract_pages(name: str, data: bytes) -> list[tuple[int | None, str]]:
    """Return (page number, text) pairs from a PDF, Markdown or text file."""
    if name.lower().endswith(".pdf"):
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return [(i + 1, p.extract_text() or "") for i, p in enumerate(reader.pages)]
    return [(None, data.decode("utf-8", errors="ignore"))]


def chunk_text(pages, size=900, overlap=150):
    """Split into ~size-character chunks on paragraph/sentence boundaries."""
    chunks = []
    # Markdown documents: keep each "## section" separate and remember its heading,
    # so one passage never mixes two topics (e.g. two diseases).
    sectioned = []
    for page, text in pages:
        if re.search(r"^##\s", text, flags=re.M):
            for sec in re.split(r"(?m)^(?=##\s)", text):
                head = re.match(r"##\s*(.+)", sec)
                body = re.sub(r"(?m)^#+\s*.*$", "", sec).strip()
                if body:
                    sectioned.append((page, body, head.group(1).strip() if head else ""))
        else:
            sectioned.append((page, text, ""))
    for page, text, heading in sectioned:
        before = len(chunks)
        _chunk_one(chunks, page, text, size, overlap)
        if heading:
            chunks[before:] = [(p, f"{heading}. {t}") for p, t in chunks[before:]]
    return chunks


def _chunk_one(chunks, page, text, size, overlap):
    """Pack whole sentences into ~size-character chunks; the next chunk repeats
    the last sentence(s) (up to `overlap` characters) for context."""
    text = re.sub(r"[ \t]+", " ", text).strip()
    if not text:
        return
    sentences = [x.strip() for x in re.split(r"(?<=[.!?।])\s+|\n{2,}", text) if x.strip()]
    buf: list[str] = []
    for sent in sentences:
        while len(sent) > size * 1.5:  # a very long "sentence" (tables, lists)
            chunks.append((page, sent[:size]))
            sent = sent[size - overlap:]
        if buf and len(" ".join(buf)) + len(sent) + 1 > size:
            chunks.append((page, " ".join(buf)))
            keep = []
            for prev in reversed(buf):
                if len(" ".join(keep)) + len(prev) > overlap:
                    break
                keep.insert(0, prev)
            buf = keep
        buf.append(sent)
    if buf:
        chunks.append((page, " ".join(buf)))


# ---------------------------------------------------------------- embeddings


def gemini_client():
    key = getattr(settings, "GEMINI_API_KEY", "")
    if not key:
        return None
    from google import genai

    return genai.Client(api_key=key)


def embed(texts: list[str], task: str = "RETRIEVAL_DOCUMENT") -> list[list[float]] | None:
    """Embeddings from Gemini, normalised to unit length. None when not configured or failing."""
    client = gemini_client()
    if client is None or not texts:
        return None
    from google.genai import types

    out = []
    try:
        for i in range(0, len(texts), 50):
            r = client.models.embed_content(
                model=settings.GEMINI_EMBED_MODEL,
                contents=texts[i:i + 50],
                config=types.EmbedContentConfig(task_type=task, output_dimensionality=EMBED_DIM),
            )
            for e in r.embeddings:
                v = np.array(e.values, dtype=np.float32)
                n = np.linalg.norm(v)
                out.append((v / n if n else v).tolist())
    except Exception as e:  # network, quota, bad key
        log.warning("Embedding failed: %s", e)
        return None
    return out


def ingest(doc: KnowledgeDocument, data: bytes, filename: str):
    """(Re)build a document's chunks and embeddings."""
    doc.chunks.all().delete()
    try:
        chunks = chunk_text(extract_pages(filename, data))
    except Exception as e:
        doc.status, doc.error = KnowledgeDocument.Status.FAILED, f"Could not read file: {e}"[:255]
        doc.save()
        return doc
    if not chunks:
        doc.status, doc.error = KnowledgeDocument.Status.FAILED, "No text found (scanned PDFs need OCR first)."
        doc.save()
        return doc
    vectors = embed([f"{doc.title}\n{t}" for _, t in chunks])
    DocumentChunk.objects.bulk_create([
        DocumentChunk(document=doc, index=i, page=p, text=t, embedding=vectors[i] if vectors else None)
        for i, (p, t) in enumerate(chunks)
    ])
    doc.status, doc.error = KnowledgeDocument.Status.READY, ""
    doc.chunk_count, doc.embedded = len(chunks), vectors is not None
    doc.save()
    return doc


# ---------------------------------------------------------------- search

TOKEN = re.compile(r"[\wऀ-ॿ]+", re.UNICODE)
STOP = set("the a an and or of to in on for is are was were be how what why which when my i do does can with it this that "
           "at by from as your you me our we have has".split())


def tokens(text):
    return [t for t in TOKEN.findall(text.lower()) if t not in STOP and len(t) > 1]


def visible_chunks(org_id):
    return DocumentChunk.objects.filter(
        Q(document__organization__isnull=True) | Q(document__organization_id=org_id),
        document__status=KnowledgeDocument.Status.READY,
    ).select_related("document")


def _keyword_rank(query, chunks):
    q = tokens(query)
    if not q:
        return []
    docs = [Counter(tokens(c.text + " " + c.document.title)) for c in chunks]
    n = len(docs)
    avg = sum(sum(d.values()) for d in docs) / max(n, 1)
    df = Counter(t for d in docs for t in set(d))
    scores = []
    for c, d in zip(chunks, docs):
        length = sum(d.values()) or 1
        s = 0.0
        for t in q:
            if t in d:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * d[t] * 2.2 / (d[t] + 1.2 * (0.25 + 0.75 * length / avg))
        if s > 0:
            scores.append((s, c))
    scores.sort(key=lambda x: -x[0])
    return [c for _, c in scores]


def _vector_rank(query_vec, org_id, limit=20):
    if pgvector_enabled(connection):
        vec = "[" + ",".join(f"{x:.7g}" for x in query_vec) + "]"
        ids = list(
            visible_chunks(org_id).exclude(embedding__isnull=True)
            .extra(select={"dist": "embedding <=> %s::vector"}, select_params=[vec], order_by=["dist"])
            .values_list("id", flat=True)[:limit]
        )
        by_id = {c.id: c for c in visible_chunks(org_id).filter(id__in=ids)}
        return [by_id[i] for i in ids if i in by_id]
    chunks = [c for c in visible_chunks(org_id) if c.embedding]
    if not chunks:
        return []
    m = np.array([c.embedding for c in chunks], dtype=np.float32)
    sims = m @ np.array(query_vec, dtype=np.float32)
    return [chunks[i] for i in np.argsort(-sims)[:limit]]


def search(query: str, org_id: int, k: int = 5):
    """Hybrid search: vector similarity and BM25 keywords fused by reciprocal rank."""
    chunks = list(visible_chunks(org_id))
    if not chunks:
        return []
    ranked_lists = [_keyword_rank(query, chunks)[:20]]
    qv = embed([query], task="RETRIEVAL_QUERY")
    if qv:
        ranked_lists.append(_vector_rank(qv[0], org_id))
    fused = {}
    for lst in ranked_lists:
        for rank, c in enumerate(lst):
            score, _ = fused.get(c.id, (0.0, c))
            fused[c.id] = (score + 1 / (60 + rank), c)
    best = sorted(fused.values(), key=lambda x: -x[0])[:k]
    return [
        {"chunk": c.id, "document": c.document_id, "title": c.document.title, "source": c.document.source,
         "page": c.page, "text": c.text, "shared": c.document.organization_id is None}
        for _, c in best
    ]
