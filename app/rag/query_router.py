"""Deterministic routing for document metadata questions vs. knowledge questions."""
import re
from typing import Any



_METADATA_PATTERNS = {
    "list_documents": [
        r"\b(list|show|display)\b.*\b(documents?|files?|pdfs?)\b",
        r"\b(what|which)\b.*\b(documents?|files?|pdfs?)\b.*\b(uploaded|available|indexed|stored)\b",
        r"\bavailable documents\b",
        r"\bdocuments? (available|uploaded|indexed|stored)\b",
    ],
    "count_documents": [
        r"\bhow many\b.*\b(documents?|files?|pdfs?)\b",
        r"\b(count|number of)\b.*\b(documents?|files?|pdfs?)\b",
    ],
    "count_chunks": [
        r"\bhow many\b.*\bchunks?\b",
        r"\b(count|number of)\b.*\bchunks?\b",
        r"\bchunks? per (document|file)\b",
        r"\b(chunk|chunks) (count|statistics|stats)\b",
    ],
    "document_stats": [
        r"\b(document|file) (statistics|stats|summary)\b",
        r"\b(index|indexed) (statistics|stats|summary)\b",
        r"\b(show|display) .*\b(document|file) .*\bstatistics\b",
    ],
}


def _matches(intent: str, question: str) -> bool:
    return any(re.search(pattern, question, re.IGNORECASE) for pattern in _METADATA_PATTERNS[intent])



def _extract_filename(question: str) -> str | None:
    match = re.search(r"(?<!\w)([A-Za-z0-9_()\-]+\.(?:pdf|docx?|pptx?|xlsx?))\b", question, re.IGNORECASE)
    if match:
        return match.group(1).strip().strip('"\'`')
    return None




_EXACT_SEARCH_CUES = (
    r"\b(find|search|look\s+for|locate)\b.*\b(occurrences?|instances?|word|phrase|term|matches?)\b",
    r"\b(which|what)\s+(documents?|files?)\s+(mention|contain|include|consist)\b",
    r"\b(find|search|look\s+for|locate)\b.*\b(documents?|files?)\b.*\b(mention(?:ing)?|contain(?:ing)?|include)\b",
    r"\bare\s+there\s+(?:any\s+)?(?:documents?|files?)\s+(?:mention(?:ing)?|contain(?:ing)?|include)\b",
    r"\b(any|all|every)\s+words?\b.*\b(documents?|files?|knowledge\s*base|knowledgebase)\b",
    r"\b(mention|contain|include)\b.*\b(in|across)\s+(all|any|the)\s+(documents?|files?)\b",
    r"\bhow many\b.*\b(documents?|files?|pdfs?)\b.*\b(contain|mention|include)\b",
    r"\b(search|find)\b.+\b(in|across)\s+(all|any|the)\s+(documents?|files?)\b",
)

_MATCHING_DOCUMENT_COUNT_CUES = (
    r"\bhow many\b.*\b(?:documents?|files?|pdfs?)\b.*\b(?:contain(?:ing)?|mention(?:ing)?|include)\b",
    r"\bcount\b.*\b(?:documents?|files?|pdfs?)\b.*\b(?:that\s+)?(?:contain(?:ing)?|mention(?:ing)?|include)\b",
)


def is_exact_search_query(question: str) -> bool:
    """Recognize explicit lexical search requests, not ordinary semantic questions."""
    q = (question or "").strip()
    return bool(q) and any(re.search(pattern, q, re.IGNORECASE) for pattern in _EXACT_SEARCH_CUES)


def is_matching_document_count_query(question: str) -> bool:
    q = (question or "").strip()
    return bool(q) and any(re.search(pattern, q, re.IGNORECASE) for pattern in _MATCHING_DOCUMENT_COUNT_CUES)


def _first_quoted_term(question: str) -> str | None:
    for match in re.finditer(r'"([^"\n]*)"|\'([^\'\n]*)\'', question):
        term = (match.group(1) or match.group(2) or "").strip()
        if term:
            return term
    return None


def extract_exact_search_term(question: str) -> str | None:
    """Extract a quoted term/phrase first, otherwise parse common unquoted forms."""
    q = (question or "").strip()
    quoted_term = _first_quoted_term(q)
    if is_matching_document_count_query(q):
        if quoted_term:
            return quoted_term
    elif _matches("count_documents", q):
        return None
    elif quoted_term:
        return quoted_term
    elif re.search(r'"[^"\n]*"|\'[^\'\n]*\'', q):
        return None
    elif not is_exact_search_query(q):
        return None

    count_match = re.search(
        r"\b(?:how many|count)\b.*?\b(?:documents?|files?|pdfs?)\b.*?\b(?:contain(?:ing)?|mention(?:ing)?|include)\b\s+(?:(?:the|this)\s+)?(?:(?:word|phrase|term)\s+)?(.+?)[?.!]*$",
        q,
        re.IGNORECASE,
    )
    if count_match:
        term = count_match.group(1).strip().strip(" \t\r\n?.!,;:")
        return term or None

    patterns = (
        r"\b(?:find|search|look\s+for|locate)\b.*?\b(?:documents?|files?)\s+(?:mention(?:ing)?|contain(?:ing)?|include)\s+(.+?)[?.!]*$",
        r"\bare\s+there\s+(?:any\s+)?(?:documents?|files?)\s+(?:mention(?:ing)?|contain(?:ing)?|include)\s+(.+?)[?.!]*$",
        r"\b(?:find|search|look\s+for|locate)\s+(?:every|all|any)?\s*(?:occurrences?|instances?|matches?)\s+(?:of\s+)?(.+?)(?:\s+(?:in|across|throughout)\s+(?:all|any|the)?\s*(?:documents?|files?|knowledge\s*base|knowledgebase).*)?$",
        r"\b(?:find|search|look\s+for|locate)\s+(?:for\s+)?(?:the\s+)?(?:word|phrase|term)\s+(.+?)(?:\s+(?:in|across|throughout)\s+.*)?$",
        r"\b(?:which|what)\s+(?:documents?|files?)\s+(?:mention|contain|include)\s+(.+?)\s*[?.!]*$",
        r"\b(?:search|find)\s+(?:for\s+)?(.+?)\s+(?:in|across)\s+(?:all|any|the)\s+(?:documents?|files?).*$",
        r"\b(?:any|all|every)\s+words?\s+(.+?)\s+in\s+(?:any|all|the)\s+(?:documents?|files?|knowledge\s*base|knowledgebase).*$",
        r"\b(?:mention|contain|include)\s+(.+?)\s+in\s+(?:all|any|the)\s+(?:documents?|files?).*$",
        r"\bhow many\b.*?\b(?:documents?|files?|pdfs?)\b.*?\b(?:contain|mention|include)\b\s+(?:(?:the|this)\s+)?(?:(?:word|phrase|term)\s+)?(.+?)[?.!]*$",
    )
    for pattern in patterns:
        match = re.search(pattern, q, re.IGNORECASE)
        if match:
            term = match.group(1).strip().strip(" \t\r\n?.!,;:")
            if term:
                return term
    return None


def classify_query(question: str, documents: list[dict] | None = None) -> str:
    """Return metadata intent or 'knowledge'. Strong signals only to avoid false routing."""
    q = question.strip()
    if not q:
        return "knowledge"

    if is_matching_document_count_query(q):
        return "count_matching_documents"

    if _matches("count_documents", q):
        return "count_documents"

    if _first_quoted_term(q):
        return "exact_search"

    if is_exact_search_query(q):
        return "exact_search"

    # Exact known filename mentions combined with metadata/existence language.
    known_sources = [d.get("source", "") for d in (documents or []) if d.get("source")]
    filename_mentioned = next((s for s in known_sources if re.search(re.escape(s), q, re.IGNORECASE)), None)
    if not filename_mentioned:
        filename_mentioned = next((s for s in known_sources
                                  if re.search(re.escape(re.sub(r"\.[^.]+$", "", s)), q, re.IGNORECASE)), None)
    filename_candidate = filename_mentioned or _extract_filename(q)
    # Chunk count questions should not capture knowledge quantities (e.g., bots).
    if _matches("count_chunks", q):
        if filename_candidate or filename_mentioned:
            return "count_chunks_for_document"
        return "count_chunks"
    # Require explicit status/existence wording; generic "is/are" causes false
    # positives in ordinary content questions (e.g., "What are the challenges?").
    if filename_candidate and re.search(
        r"\b(exists?|exist|uploaded|stored|indexed|in (the )?(database|db|library)|"
        r"(is|are) (the )?(document|file|pdf) (available|uploaded|stored|indexed)|"
        r"(is|are) (currently )?(available|uploaded|stored|indexed)|"
        r"has been (uploaded|stored|indexed)|"
        r"(upload|store|index) status)\b",
        q, re.IGNORECASE,
    ):
        return "document_exists"

    if _matches("document_stats", q):
        return "document_stats"
    if _matches("count_documents", q):
        return "count_documents"
    if _matches("list_documents", q):
        return "list_documents"
    return "knowledge"


def metadata_answer(question: str, intent: str, vector_store: Any,
                    source: str | None = None) -> dict:
    """Generate a direct answer and compatible response payload for metadata intents."""
    documents = vector_store.list_documents()
    answer = ""
    if intent == "document_exists":
        candidate = next((d["source"] for d in documents
                         if re.search(re.escape(d["source"]), question, re.IGNORECASE)
                         or re.search(re.escape(re.sub(r"\.[^.]+$", "", d["source"])), question, re.IGNORECASE)), None)
        candidate = candidate or _extract_filename(question)
        if not candidate:
            answer = "I couldn't identify a filename in your question. Please include the exact filename."
        else:
            exists = vector_store.document_exists(candidate)
            if exists:
                chunks = vector_store.chunks_for_source(candidate)
                answer = f"Yes. **{candidate}** is indexed in the database and has {chunks} chunk(s)."
            else:
                answer = f"No. **{candidate}** is not currently indexed in the database."
    elif intent == "list_documents":
        if not documents:
            answer = "No documents are currently indexed."
        else:
            lines = [f"- **{d['source']}** — {d['chunks']} chunks" for d in documents]
            answer = f"Currently indexed documents ({len(documents)}):\n\n" + "\n".join(lines)
    elif intent == "count_documents":
        count = vector_store.count_documents()
        answer = f"There are **{count} document(s)** currently indexed."
    elif intent == "count_matching_documents":
        term = extract_exact_search_term(question)
        if not term:
            raise ValueError("Could not identify the keyword or phrase to count.")
        result = vector_store.search_exact(term=term, source=source)
        count = len(result.get("matches_by_source", []))
        answer = f'Found **{count}** document(s) containing the exact term "{term}".'
    elif intent == "count_chunks_for_document":
        candidate = next((d["source"] for d in documents
                        if re.search(re.escape(d["source"]), question, re.IGNORECASE)
                        or re.search(re.escape(re.sub(r"\.[^.]+$", "", d["source"])), question, re.IGNORECASE)), None)
        candidate = candidate or _extract_filename(question)
        if candidate and vector_store.document_exists(candidate):
            answer = f"**{candidate}** has **{vector_store.chunks_for_source(candidate)} chunk(s)** indexed."
        elif candidate:
            answer = f"**{candidate}** is not currently indexed, so it has no stored chunks."
        else:
            answer = "I couldn't identify the document. Please include its filename or name."
    elif intent == "count_chunks":
        if re.search(r"\b(per document|each document|by document|for each)\b", question, re.IGNORECASE):
            if not documents:
                answer = "No document chunks are currently indexed."
            else:
                lines = [f"- **{d['source']}** — {d['chunks']} chunks" for d in documents]
                total = sum(d["chunks"] for d in documents)
                answer = f"Chunk counts by document (total **{total}**):\n\n" + "\n".join(lines)
        else:
            answer = f"There are **{vector_store.count_chunks()} chunk(s)** currently indexed."
    elif intent == "document_stats":
        total_chunks = sum(d["chunks"] for d in documents)
        if not documents:
            answer = "No documents are currently indexed."
        else:
            lines = [f"- **{d['source']}** — {d['chunks']} chunks" for d in documents]
            answer = f"Indexed document summary: **{len(documents)} document(s), {total_chunks} chunk(s)**.\n\n" + "\n".join(lines)

    return {
        "question": question,
        "answer": answer,
        "sources": [],
        "retrieved_chunks": [],
        "route": "metadata",
        "metadata_intent": intent,
    }
