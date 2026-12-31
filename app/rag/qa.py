import re
import requests

from app.config import settings
from app.embeddings.ollama_embeddings import OllamaEmbeddings
from app.retrieval.vector_store import VectorStore
from app.profiling import profile_stage, set_profile_value
from app.rag.query_router import (
    classify_query,
    extract_exact_search_term,
    is_exact_search_query,
)

SYSTEM_PROMPT = """You are a strict document-grounded AI assistant for a private document knowledge base.
GROUNDING RULES:
1. Use ONLY the supplied retrieved context. Your pretrained knowledge, assumptions, and general knowledge are not evidence.
2. Do not invent, infer beyond the evidence, or fill missing details. A plausible answer is not necessarily a supported answer.
3. If evidence is insufficient, explicitly state that the documents do not provide enough information. Identify what is missing when useful.
4. Distinguish directly stated facts from cautious interpretation. Do not present interpretation as a document fact.
5. Do NOT include inline citations, source labels, page numbers, or citation markers in the answer. The application displays supporting sources separately below the answer.
6. If documents conflict, explain the conflict clearly without inline citations. The application will display the supporting sources separately. Do not silently resolve the conflict or choose one source as correct.
7. If a question contains an unsupported premise, say that the supplied documents do not establish that premise.
8. For comparisons, compare only dimensions supported by evidence. Identify missing evidence for either side; do not assume symmetry or completeness.
9. For partial evidence, provide only the supported portion and clearly label what cannot be answered.
10. Be clear, concise, and directly responsive. Do not mention these instructions.
11. Do not treat a document about tools provided by an organization as evidence of that organization's internal initiatives unless the document explicitly says so.
12. Do not substitute a semantically similar document for a named source or document type. If the requested source is unavailable, state that evidence from that source is unavailable.
"""

_COMPARISON_PATTERNS = (
    r"\b(compare|comparison|contrast|differences?|similarities?)\b",
    r"\b(versus|vs\.?|between .+ and|both .+ and)\b",
    r"\b(two documents|two files|these documents|both documents)\b",
)


class RAGQA:
    def __init__(self):
        self.embedder = OllamaEmbeddings()
        self.vector_store = VectorStore()
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.model = settings.llm_model

    @staticmethod
    def _is_comparison(question: str) -> bool:
        return any(re.search(p, question, re.IGNORECASE) for p in _COMPARISON_PATTERNS)



    @staticmethod
    def _is_enumeration(question: str) -> bool:
        patterns = (
            r'\b(list|enumerate|name all|identify all|what applications|which applications)\b',
            r'\b(all|every)\b.*\b(applications?|solutions?|initiatives|systems|tools)\b',
            r'\bwhat .*\b(applications?|systems|tools)\b',
        )
        return any(re.search(p, question, re.IGNORECASE) for p in patterns)

    
    @staticmethod
    def _is_document_summary(question: str) -> bool:
        """Recognize explicit summary requests without changing other query intents."""
        patterns = (
            r"\b(summarize|summarise|summary|summarization|summarisation)\b",
            r"\b(key points|main points)\b",
            r"摘要|總結|总结|整理重點|整理要點|重點摘要|要點摘要",
        )
        return any(re.search(pattern, question, re.IGNORECASE) for pattern in patterns)

    @staticmethod
    def _latest_assistant_context(conversation_context: dict | None) -> dict | None:
        reference = (conversation_context or {}).get("reference") or {}
        if reference.get("ambiguous") or reference.get("incomplete"):
            return None
        if reference.get("target_answer"):
            return reference["target_answer"]
        history = (conversation_context or {}).get("history", [])
        return next(
            (item for item in reversed(history)
             if item.get("role") == "assistant" and str(item.get("content", "")).strip()),
            None,
        )

    @staticmethod
    def _second_point(answer: str) -> str | None:
        lines = answer.splitlines()
        numbered_start = re.compile(
            r"^\s{0,1}(?:#{1,6}\s*)?(?:\*\*)?2\s*[.)、](?:\*\*)?\s*(?:\*\*)?(.*?)(?:\*\*)?\s*$"
        )
        numbered_marker = re.compile(
            r"^\s*(?:#{1,6}\s*)?(?:\*\*)?\d+\s*[.)、](?:\*\*)?\s+"
        )
        bullet_marker = re.compile(r"^\s*[-*•+]\s+(.*)$")
        top_level_bullet_marker = re.compile(r"^\s{0,1}[-*•+]\s+(.*)$")

        def collect_section(start: int, first_line: str) -> str:
            section = [first_line.strip()]
            for line in lines[start + 1:]:
                if numbered_marker.match(line) or bullet_marker.match(line):
                    break
                if line.strip():
                    section.append(line.strip())
            return " ".join(section).strip()

        for index, line in enumerate(lines):
            match = numbered_start.match(line)
            if match:
                return collect_section(index, match.group(1)) or None

        bullets = [(index, match.group(1)) for index, line in enumerate(lines)
                   if (match := top_level_bullet_marker.match(line))]
        if len(bullets) >= 2:
            index, content = bullets[1]
            return collect_section(index, content) or None
        return None

    @staticmethod
    def _contextual_retrieval_query(question: str, context: dict,
                                    selected_point: str | None = None) -> str:
        history = context.get("history", [])
        reference = context.get("reference") or {}
        previous_user = reference.get("initiating_question") or next(
            (str(item.get("content", "")).strip() for item in reversed(history)
             if item.get("role") == "user" and str(item.get("content", "")).strip()),
            "",
        )
        parts = [part for part in (previous_user, selected_point, question.strip()) if part]
        return "\n".join(parts)

    def _transform_previous_answer(self, question: str, category: str,
                                   previous_answer: str, sources: list[dict],
                                   source: str | None) -> dict:
        if category == "reformulate_previous_answer":
            task = (
                "Reorganize the previous assistant answer in Traditional Chinese. "
                "Preserve its technical terminology, meaning, and important details. "
                "Do not add facts that were not in the previous answer."
            )
        else:
            task = (
                "Shorten the previous assistant answer while preserving its main points. "
                "Do not add facts that were not in the previous answer."
            )
        user_prompt = f"""The previous assistant answer below is conversation content to transform, not new document evidence.

Previous assistant answer:
{previous_answer}

Current user request (preserve this wording as the request being answered):
{question}

Task: {task}
Follow the existing system grounding rules. Do not include inline citations; the application displays the preserved supporting sources separately."""
        with profile_stage("ollama.contextual_transform_http"):
            response = requests.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model,
                    "stream": False,
                    "think": False,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt},
                    ],
                    "options": {"temperature": settings.temperature},
                },
                timeout=settings.ollama_timeout,
            )
            response.raise_for_status()
            answer = response.json()["message"]["content"]
        return {
            "question": question,
            "answer": answer,
            "sources": sources,
            "retrieved_chunks": [],
            "model": self.model,
            "embedding_model": settings.embedding_model,
            "retrieval_strategy": "conversation_answer_transformation",
            "source_filter": source,
            "grounding_status": "conversation_context_transformed",
        }



    def _exact_search_answer(self, question: str, source: str | None) -> dict:
        term = extract_exact_search_term(question)
        if not term:
            return {
                "question": question,
                "answer": "I couldn't identify the exact word or phrase to search for. Please quote the term or phrase.",
                "sources": [],
                "retrieved_chunks": [],
                "retrieval_strategy": "postgres_exact_search_invalid_term",
                "source_filter": source,
                "grounding_status": "no_evidence",
                "best_similarity": None,
            }

        result = self.vector_store.search_exact(term=term, source=source)
        matches = result["matches"]
        source_entries = self._sources_from_citations("", matches)
        if not matches:
            answer = f'No exact {result["match_type"]} matches were found for "{term}".'
        else:
            source_summary = ", ".join(
                f'{item["source"]} ({item["matches"]} matching chunk(s))'
                for item in result["matches_by_source"]
            )
            answer = (
                f'Found **{result["total_matches"]} matching chunk(s)** for "{term}" '
                f'across **{result["total_documents"]} document(s)**.\n\n'
                f"Matching documents: {source_summary}."
            )

        return {
            "question": question,
            "answer": answer,
            "sources": source_entries,
            "retrieved_chunks": matches,
            "retrieval_strategy": "postgres_exact_search",
            "source_filter": source,
            "grounding_status": "exact_matches_found" if matches else "no_evidence",
            "best_similarity": None,
            "exact_search": {key: value for key, value in result.items() if key != "matches"},
        }

    @staticmethod
    def _deduplicate(chunks: list[dict]) -> list[dict]:
        seen = set()
        unique = []
        for item in chunks:
            text_key = re.sub(r"\s+", " ", (item.get("text") or "").strip()).casefold()
            key = (item.get("source"), item.get("page"), text_key)
            if key in seen:
                continue
            seen.add(key)
            unique.append(item)
        return unique


    @staticmethod
    def _hybrid_rank(chunks: list[dict]) -> list[dict]:
        """Rank hybrid candidates by cosine similarity with a bounded lexical boost.

        Up to two literal token matches can add at most 0.04 to cosine
        similarity. Remaining ties prefer cosine similarity, then stable source,
        page, chunk, and ID metadata ordering.
        """
        lexical_cap = 2
        max_lexical_boost = 0.04

        def rank_key(item: dict) -> tuple:
            lexical_score = max(0, int(item.get("lexical_score", 0)))
            boost = max_lexical_boost * min(lexical_score, lexical_cap) / lexical_cap
            return (
                float(item.get("similarity", 0.0)) + boost,
                float(item.get("similarity", 0.0)),
                item.get("source") or "",
                int(item.get("page") or 0),
                int(item.get("chunk_index") or 0),
                str(item.get("chunk_id") or ""),
            )

        return sorted(chunks, key=rank_key, reverse=True)


    @staticmethod
    def _relevance_filter(chunks: list[dict], min_similarity: float, relative_margin: float = 0.18) -> list[dict]:
        if not chunks:
            return []
        best = max(float(x.get("similarity", 0.0)) for x in chunks)
        cutoff = max(float(min_similarity), best - relative_margin)
        return [x for x in chunks if float(x.get("similarity", 0.0)) >= cutoff]


    @staticmethod
    def _balanced_select(chunks: list[dict], final_k: int) -> list[dict]:
        grouped: dict[str, list[dict]] = {}
        for item in sorted(chunks, key=lambda x: float(x.get("similarity", 0.0)), reverse=True):
            grouped.setdefault(item.get("source") or "(unknown source)", []).append(item)
        names = list(grouped)
        selected = []
        cursor = 0
        while len(selected) < final_k and any(grouped.values()):
            name = names[cursor % len(names)]
            if grouped[name]:
                selected.append(grouped[name].pop(0))
            cursor += 1
        return selected

    @staticmethod
    def _has_any(text: str, terms: tuple[str, ...]) -> bool:
        normalized = text.casefold()
        return any(term.casefold() in normalized for term in terms)

    @staticmethod
    def _find_source(available_sources: list[str], kind: str) -> str | None:
        """Find a source by its document role without relying on list order.

        A Siemens meeting request must resolve to a filename that identifies
        BOTH Siemens and a meeting/minutes document. A generic filename such
        as ICXmeetingNotes.docx is not sufficient evidence of Siemens ownership.
        If multiple equally strong candidates exist, abstain rather than choose
        an arbitrary document.
        """
        if kind == "meeting":
            organization_markers = ("西門子", "siemens")
            meeting_markers = ("會議", "meeting", "minutes", "會議紀錄", "會議記錄")
            candidates = []
            for source_name in available_sources:
                normalized = source_name.casefold()
                has_org = any(marker.casefold() in normalized for marker in organization_markers)
                has_meeting = any(marker.casefold() in normalized for marker in meeting_markers)
                if has_org and has_meeting:
                    # Prefer filenames carrying both Chinese identifiers when available.
                    score = int("西門子" in source_name) + int("會議" in source_name)
                    candidates.append((score, source_name))
            if not candidates:
                return None
            best_score = max(score for score, _ in candidates)
            best = [name for score, name in candidates if score == best_score]
            return best[0] if len(best) == 1 else None

        if kind == "proposal":
            return next((s for s in available_sources if "佳格" in s), None)
        if kind == "catalog":
            return next((s for s in available_sources if any(t in s.casefold() for t in ("catalog", "bot"))), None)
        if kind == "inventec":
            return next((s for s in available_sources if "inventec" in s.casefold()), None)
        return None

    @staticmethod
    def _resolve_document_source(
        question: str,
        available_sources: list[str],
        requested_source: str | None = None,
    ) -> tuple[str | None, str | None]:
        """Resolve an explicit source or indexed filename mentioned in a query.

        Returns (canonical_source, unavailable_candidate). Explicit source filters
        take priority. Matching is case-insensitive but returns the indexed spelling.
        """
        if requested_source and requested_source.strip():
            candidate = requested_source.strip()
            match = next(
                (name for name in available_sources
                 if name.casefold() == candidate.casefold()),
                None,
            )
            return (match, None) if match else (None, candidate)

        q = (question or "").casefold()
        # Match complete indexed filenames first; longest names win if names overlap.
        for name in sorted(available_sources, key=len, reverse=True):
            if name.casefold() in q:
                return name, None

        # Also recognize a filename stem when the user omits its extension.
        for name in sorted(available_sources, key=len, reverse=True):
            stem = name.rsplit(".", 1)[0]
            if len(stem) >= 4 and stem.casefold() in q:
                return name, None

        # If a filename-shaped reference is present but not indexed, do not silently
        # search the whole knowledge base. Supported formats reflect ingestion types.
        candidate_match = re.search(
            r"(?<![\w])([A-Za-z0-9_()\-]+\.(?:pdf|docx?|pptx?|xlsx?|txt|md))(?![\w])",
            question or "",
            re.IGNORECASE,
        )
        if candidate_match:
            return None, candidate_match.group(1)

        return None, None

    @staticmethod
    def _source_unavailable_result(
        question: str, candidate: str, *, query: bool = False
    ) -> dict:
        answer = (
            f"The requested document **{candidate}** is not currently indexed. "
            "No other documents were searched."
        )
        if query:
            return {
                "query": question,
                "retrieval_mode": "hybrid",
                "retrieval_strategy": "requested_source_unavailable",
                "source_filter": candidate,
                "grounding_status": "no_evidence",
                "best_similarity": None,
                "total_chunks": 0,
                "sources": [],
                "retrieved_chunks": [],
                "answer": answer,
            }
        return {
            "question": question,
            "answer": answer,
            "sources": [],
            "retrieved_chunks": [],
            "retrieval_strategy": "requested_source_unavailable",
            "source_filter": candidate,
            "grounding_status": "no_evidence",
            "best_similarity": None,
        }

    def _source_targets(self, question: str, available_sources: list[str]) -> list[str]:
        q = question.casefold()
        targets: list[str] = []

        # Intent cues are intentionally separated: meeting, proposal, and catalog are not interchangeable.
        catalog_cues = (
            "bot", "bots", "catalog", "catalogue", "sales enablement", "sales tool",
            "partner tool", "mdf", "partner program", "sales messaging", "prospecting",
            "battle card", "email maestro", "sales conversation lab", "account prospector",
            "ai bot", "人工智慧機器人", "機器人目錄", "銷售工具", "夥伴工具",
        )
        meeting_cues = (
            "meeting", "meeting notes", "meeting record", "discussed in the meeting",
            "what was discussed", "discussion", "discussed", "initiatives discussed", "solutions discussed",
            "digital transformation initiatives", "action items", "follow-up", "follow up", "minutes",
            "initiative", "initiatives", "會議", "會議紀錄", "會議記錄", "討論", "討論內容", "後續行動", "追蹤事項",
        )
        proposal_cues = (
            "proposal", "blueprint", "solution blueprint", "customer proposal", "佳格食品",
            "standard foods", "standard food", "opcenter rd&l", "opcenter aps",
            "teamcenter x", "icx mendix", "recipe lifecycle", "production scheduling",
            "supply-chain visibility", "food manufacturing", "food manufacturing challenges",
            "pain points", "next steps", "pilot", "workshop", "展示", "解決方案藍圖",
            "提案", "痛點", "需求探索", "試行", "試行方案", "配方管理", "生產排程",
        )

        has_inventec = "inventec" in q or "英業達" in question
        has_佳格 = self._has_any(question, ("佳格", "standard foods", "standard food"))
        has_siemens = "siemens" in q or "西門子" in question
        catalog_intent = self._has_any(question, catalog_cues)
        meeting_intent = self._has_any(question, meeting_cues)
        proposal_intent = self._has_any(question, proposal_cues)

        # Inventec is an explicit entity target.
        if has_inventec:
            source_name = self._find_source(available_sources, "inventec")
            if source_name:
                targets.append(source_name)

        # Comparisons explicitly spanning Siemens meeting context and the 佳格 proposal
        # must retrieve both source documents, rather than letting meeting-intent
        # precedence suppress the proposal side.
        if comparison := self._is_comparison(question):
            if has_siemens and catalog_intent:
                for kind in ('meeting', 'catalog'):
                    source_name = self._find_source(available_sources, kind)
                    if source_name:
                        targets.append(source_name)
            elif has_siemens and has_佳格 and not catalog_intent:
                for kind in ("meeting", "proposal"):
                    source_name = self._find_source(available_sources, kind)
                    if source_name:
                        targets.append(source_name)
            elif has_inventec and (has_siemens or has_佳格):
                # Inventec was already added above; add the explicit Siemens-side source.
                if catalog_intent:
                    source_name = self._find_source(available_sources, "catalog")
                    if source_name:
                        targets.append(source_name)
                elif meeting_intent:
                    source_name = self._find_source(available_sources, "meeting")
                    if source_name:
                        targets.append(source_name)
                elif has_佳格 or proposal_intent:
                    source_name = self._find_source(available_sources, "proposal")
                    if source_name:
                        targets.append(source_name)

        # Strong intent precedence for non-comparison queries: catalog > meeting > proposal.
        elif has_siemens or has_佳格 or proposal_intent or catalog_intent:
            if catalog_intent:
                source_name = self._find_source(available_sources, "catalog")
                if source_name:
                    targets.append(source_name)
            elif meeting_intent:
                source_name = self._find_source(available_sources, "meeting")
                if source_name:
                    targets.append(source_name)
            elif has_佳格 or proposal_intent:
                source_name = self._find_source(available_sources, "proposal")
                if source_name:
                    targets.append(source_name)
            else:
                # Generic Siemens question: meeting record + customer proposal are relevant
                # Siemens solution sources; the catalog is excluded unless bot intent is explicit.
                for kind in ("meeting", "proposal"):
                    source_name = self._find_source(available_sources, kind)
                    if source_name:
                        targets.append(source_name)

        return list(dict.fromkeys(targets))



    def _retrieve(self, question: str, embedding: list[float], final_k: int,
                  source: str | None, min_similarity: float, comparison: bool, enumeration: bool) -> tuple[list[dict], str]:
        # Hybrid semantic + lexical retrieval; search each named source independently.
        available = [d["source"] for d in self.vector_store.list_documents()]
        resolved_source, unavailable_source = self._resolve_document_source(
            question, available, source
        )
        if unavailable_source:
            return [], "requested_source_unavailable"

        with profile_stage("qa.source_target_routing"):
            targets = (
                [resolved_source]
                if resolved_source
                else self._source_targets(question, available)
            )
        set_profile_value("target_source_count", len(targets))
        named = any(t in question.casefold() for t in ("siemens", "inventec", "standard foods", "standard food"))
        named = named or any(t in question for t in ("西門子", "英業達", "佳格"))
        if not resolved_source and named and not targets:
            return [], "named_source_unavailable"
        if not targets:
            targets = [None]
        results = []
        per_source_k = max(final_k, 4)
        for target in targets:
            semantic = self.vector_store.search(embedding, top_k=max(per_source_k * 4, 16),
                                                source=target, min_similarity=min_similarity)
            lexical = self.vector_store.search_lexical(question, embedding,
                                                       top_k=max(per_source_k * 4, 16),
                                                       source=target, min_similarity=min_similarity)
            merged = self._deduplicate(semantic + lexical)
            merged = self._hybrid_rank(merged)
            results.extend(merged[:per_source_k])
        with profile_stage("qa.evidence_selection"):
            results = self._deduplicate(results)

            # Phase 8.1: include every chunk from explicitly targeted small source
            # documents for enumerations and multi-source comparisons.
            if targets and (comparison or enumeration):
                for target in targets:
                    results.extend(self.vector_store.chunks_for_source_content(target))
                results = self._deduplicate(results)

            # Enforce source isolation after both ranked retrieval and full-source
            # enumeration, protecting against any unexpected cross-source result.
            if resolved_source:
                results = [
                    item for item in results
                    if item.get("source") == resolved_source
                ]

            if comparison and len(targets) >= 2:
                comparison_k = max(final_k, len(results))
                return self._balanced_select(results, comparison_k), "hybrid_multi_source_comparison_complete"
            if comparison and len(targets) == 1 and not resolved_source:
                return results[:final_k], "comparison_single_target_insufficient"
            if enumeration and targets:
                # Phase 8.4 S04 experiment: preserve target-source order,
                # then restore original PDF page/chunk order for complete-source
                # enumeration. This is intentionally limited to this branch.
                target_order = {
                    name: index for index, name in enumerate(targets)
                }
                results.sort(
                    key=lambda item: (
                        target_order.get(
                            item.get("source"), len(target_order)
                        ),
                        int(item.get("page") or 0),
                        int(item.get("chunk_index") or 0),
                    )
                )
                return results, "hybrid_source_complete_enumeration"
            return results[:final_k], (
                "hybrid_document_targeted"
                if resolved_source or (targets and targets[0])
                else "hybrid_global_relevance_search"
            )

    @staticmethod
    def _sources_from_citations(answer: str, retrieved: list[dict]) -> list[dict]:
        # Inline citations are disabled; expose the supporting source locations in the UI.
        sources = []
        seen = set()
        for item in retrieved:
            source = item.get("source")
            page = item.get("page")
            chunk_index = item.get("chunk_index")
            key = (source, page, chunk_index)
            if key in seen:
                continue
            seen.add(key)
            entry = {"source": source}
            if page is not None and page > 0:
                entry["page"] = page
            if chunk_index is not None:
                entry["chunk_index"] = chunk_index
            sources.append(entry)
        return sources

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        source: str | None = None,
        min_similarity: float = 0.0,
        strategy: str = "auto",
    ) -> dict:
        """Retrieve evidence without generating an LLM answer.

        Modes:
        - auto: exact search for explicitly phrased lexical-search requests; hybrid otherwise.
        - hybrid: reuse the production semantic + lexical retrieval pipeline.
        - semantic: preserve the original vector-only retrieval behavior.
        - exact: treat the complete query as the exact word or phrase to find.
        """
        query = (query or "").strip()
        if not query:
            raise ValueError("Query cannot be empty.")

        allowed_strategies = {"auto", "hybrid", "semantic", "exact"}
        if strategy not in allowed_strategies:
            raise ValueError(
                "strategy must be one of: auto, hybrid, semantic, exact"
            )
        if top_k is not None and not 1 <= int(top_k) <= 50:
            raise ValueError("top_k must be between 1 and 50")
        if not 0.0 <= float(min_similarity) <= 1.0:
            raise ValueError("min_similarity must be between 0.0 and 1.0")

        available_sources = [
            item["source"] for item in self.vector_store.list_documents()
        ]
        resolved_source, unavailable_source = self._resolve_document_source(
            query, available_sources, source
        )
        if unavailable_source:
            return self._source_unavailable_result(
                query, unavailable_source, query=True
            )
        source = resolved_source

        selected = strategy
        if selected == "auto":
            selected = "exact" if is_exact_search_query(query) else "hybrid"

        if selected == "exact":
            term = extract_exact_search_term(query) if strategy == "auto" else query
            if not term:
                raise ValueError(
                    "Could not identify an exact word or phrase. Quote the term, "
                    "or use strategy='exact' with the term directly."
                )
            result = self.vector_store.search_exact(term=term, source=source)
            matches = result["matches"]
            exact_summary = {
                key: value for key, value in result.items() if key != "matches"
            }
            return {
                "query": query,
                "retrieval_mode": "exact",
                "retrieval_strategy": "postgres_exact_search",
                "source_filter": source,
                "grounding_status": "exact_matches_found" if matches else "no_evidence",
                "total_chunks": len(matches),
                "sources": self._sources_from_citations("", matches),
                "retrieved_chunks": matches,
                "exact_search": exact_summary,
            }

        final_k = int(top_k or settings.top_k)
        if selected == "semantic":
            embedding = self.embedder.embed_text(query)
            retrieved = self.vector_store.search(
                query_embedding=embedding,
                top_k=final_k,
                source=source,
                min_similarity=min_similarity,
            )
            retrieval_strategy = "semantic_vector_search"
        else:
            comparison = self._is_comparison(query)
            enumeration = self._is_enumeration(query)
            retrieval_k = (
                max(final_k, 12) if enumeration
                else (max(final_k, 8) if comparison else final_k)
            )
            embedding = self.embedder.embed_text(query)
            retrieved, retrieval_strategy = self._retrieve(
                query, embedding, retrieval_k, source,
                min_similarity, comparison, enumeration
            )

        best_similarity = (
            max(float(item.get("similarity", 0.0)) for item in retrieved)
            if retrieved else None
        )
        return {
            "query": query,
            "retrieval_mode": selected,
            "retrieval_strategy": retrieval_strategy,
            "source_filter": source,
            "grounding_status": "evidence_found" if retrieved else "no_evidence",
            "best_similarity": (
                round(best_similarity, 4) if best_similarity is not None else None
            ),
            "total_chunks": len(retrieved),
            "sources": self._sources_from_citations("", retrieved),
            "retrieved_chunks": retrieved,
        }

    def ask(self, question: str, top_k: int | None = None, source: str | None = None,
            min_similarity: float = 0.0,
            conversation_context: dict | None = None) -> dict:
        if not question or not question.strip():
            raise ValueError("Question cannot be empty.")

        available_sources = [
            item["source"] for item in self.vector_store.list_documents()
        ]

        resolved_source, unavailable_source = self._resolve_document_source(
            question, available_sources, source
        )

        if unavailable_source:
            return self._source_unavailable_result(question, unavailable_source)

        source = resolved_source

        # Use the shared API classifier so quoted exact searches enter the
        # same exact-search execution path as natural-language requests.
        intent = classify_query(
            question,
            documents=[{"source": name} for name in available_sources],
        )
        if intent == "exact_search":
            with profile_stage("qa.exact_search_total"):
                result = self._exact_search_answer(question, source)

            set_profile_value("retrieval_strategy", result["retrieval_strategy"])
            set_profile_value("retrieved_chunk_count", len(result["retrieved_chunks"]))
            return result

        follow_up_category = (conversation_context or {}).get("category", "independent_question")
        reference = (conversation_context or {}).get("reference") or {}
        if follow_up_category != "independent_question" and (
            reference.get("ambiguous") or reference.get("incomplete")
        ):
            return {
                "question": question,
                "answer": "I could not safely identify the previous completed answer. Please clarify which answer you want me to refer to.",
                "sources": [],
                "retrieved_chunks": [],
                "retrieval_strategy": "conversation_reference_ambiguous",
                "source_filter": source,
                "grounding_status": "needs_clarification",
            }
        previous_assistant = self._latest_assistant_context(conversation_context)
        if follow_up_category in {
            "reformulate_previous_answer", "shorten_previous_answer"
        }:
            if not previous_assistant:
                return {
                    "question": question,
                    "answer": "I need the previous answer to carry out that request. Please ask again with the relevant conversation context.",
                    "sources": [],
                    "retrieved_chunks": [],
                    "retrieval_strategy": "conversation_context_unavailable",
                    "source_filter": source,
                    "grounding_status": "no_evidence",
                }
            return self._transform_previous_answer(
                question,
                follow_up_category,
                str(previous_assistant.get("content", "")),
                previous_assistant.get("sources", []) or [],
                source,
            )

        selected_point = None
        if follow_up_category == "clarify_previous_point":
            if previous_assistant:
                selected_point = self._second_point(
                    str(previous_assistant.get("content", ""))
                )
            if not selected_point:
                return {
                    "question": question,
                    "answer": "I could not identify a second point in the previous answer. Which point would you like me to explain?",
                    "sources": [],
                    "retrieved_chunks": [],
                    "retrieval_strategy": "conversation_point_not_found",
                    "source_filter": source,
                    "grounding_status": "needs_clarification",
                }

        if follow_up_category == "needs_clarification":
            return {
                "question": question,
                "answer": "Please provide the previous answer or clarify what you would like me to refer to.",
                "sources": [],
                "retrieved_chunks": [],
                "retrieval_strategy": "conversation_context_unavailable",
                "source_filter": source,
                "grounding_status": "needs_clarification",
            }

        contextual_retrieval = follow_up_category in {
            "clarify_previous_point", "continue_topic_with_evidence"
        } and previous_assistant is not None
        retrieval_question = (
            self._contextual_retrieval_query(question, conversation_context, selected_point)
            if contextual_retrieval
            else question.strip()
        )

        # Classify the query and determine retrieval depth.
        with profile_stage("qa.query_classification"):
            comparison = self._is_comparison(retrieval_question)
            enumeration = self._is_enumeration(retrieval_question)

            # Use higher retrieval only for explicit document-summary requests.
            # Preserve existing comparison and enumeration behavior.
            summary_mode = (
                bool(source)
                and self._is_document_summary(retrieval_question)
                and not comparison
                and not enumeration
            )

            final_k = (
                int(settings.summary_top_k)
                if summary_mode
                else int(top_k or settings.top_k)
            )

            retrieval_k = (
                max(final_k, 12)
                if enumeration
                else (max(final_k, 8) if comparison else final_k)
            )

        query_embedding = self.embedder.embed_text(retrieval_question)

        with profile_stage("qa.retrieval_total"):
            retrieved, strategy = self._retrieve(
                retrieval_question,
                query_embedding,
                retrieval_k,
                source,
                min_similarity,
                comparison,
                enumeration
            )

        set_profile_value("retrieved_chunk_count", len(retrieved))
        set_profile_value("retrieval_strategy", strategy)

        if not retrieved:
            if strategy == "requested_source_unavailable":
                answer = (
                    f"The requested document **{source}** is not currently indexed. "
                    "No other documents were searched."
                )
            else:
                answer = "No relevant document content was found."

            return {
                "question": question,
                "answer": answer,
                "sources": [],
                "retrieved_chunks": [],
                "retrieval_strategy": strategy,
                "source_filter": source,
                "grounding_status": "no_evidence",
                "best_similarity": None,
            }

        with profile_stage("qa.evidence_sufficiency_check"):
            best_similarity = max(
                float(item.get("similarity", 0.0)) for item in retrieved
            )
            answer_min_similarity = float(
                getattr(settings, "answer_min_similarity", 0.35)
            )

        set_profile_value("best_similarity", round(best_similarity, 4))

        if best_similarity < answer_min_similarity:
            return {
                "question": question,
                "answer": (
                    "The retrieved document content appears too weakly related to this question to provide a reliable answer. "
                    "Please try rephrasing the question or provide a more relevant document."
                ),
                "sources": [],
                "retrieved_chunks": retrieved,
                "model": self.model,
                "embedding_model": settings.embedding_model,
                "retrieval_strategy": strategy,
                "source_filter": source,
                "grounding_status": "insufficient_evidence",
                "best_similarity": round(best_similarity, 4),
            }

        with profile_stage("qa.prompt_construction"):
            context_parts = [
                (
                    f'[Evidence source: {item["source"]} | Page: {item["page"]}]\n{item["text"]}'
                    if item.get("page") is not None and item["page"] > 0
                    else f'[Evidence source: {item["source"]} | Chunk: {item.get("chunk_index", "unknown")}]\n{item["text"]}'
                )
                for item in retrieved
            ]

            context = "\n\n---\n\n".join(context_parts)

            history_prompt = ""
            if contextual_retrieval:
                history_lines = [
                    f'{item.get("role", "unknown").upper()}: {item.get("content", "")}'
                    for item in (conversation_context or {}).get("history", [])
                    if item.get("role") in {"user", "assistant"}
                ]
                history_prompt = (
                    "Conversation history (context for resolving references only; "
                    "not authoritative document evidence):\n"
                    + "\n\n".join(history_lines)
                    + "\n\n"
                )
            contextual_task = (
                "Use the conversation history to resolve the follow-up, but base new factual details only on the retrieved evidence. "
                "Answer the original current question below."
                if contextual_retrieval else ""
            )
            user_prompt = f"""{history_prompt}Retrieved evidence (use only this evidence; source labels are authoritative):
    {context}

    Question: 

{question}

{contextual_task}

Answer directly and concisely while preserving all material information needed to answer the question. Prefer a short paragraph or a compact bullet list; avoid repetition and unnecessary background. Do not impose arbitrary word or item limits.

Follow the system grounding rules. Do not include inline citations, source filenames, page numbers, source labels, or citation markers in the answer; the application displays supporting sources separately below it. If the evidence supports only part of the question, answer only that part and explicitly state the limitation. If sources conflict, explain the conflict without inline citations. Do not add unsupported facts. For application/system/tool/solution lists, enumerate every distinct item explicitly supported by the supplied evidence; do not invent missing items. For enumerations, use all supplied chunks from the explicitly targeted source before concluding that an item is missing.
"""
        set_profile_value("prompt_characters", len(SYSTEM_PROMPT) + len(user_prompt))
        set_profile_value("selected_evidence_chunks", len(retrieved))
        with profile_stage("ollama.generation_http"):
            response = requests.post(
                f"{self.base_url}/api/chat",
                json={"model": self.model, "stream": False, "think": False,
                       "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user_prompt}],
                       "options": {"temperature": settings.temperature}},
                timeout=settings.ollama_timeout
            )
            response.raise_for_status()
            response_data = response.json()
            answer = response_data["message"]["content"]

        ollama_stats = {
            key: response_data.get(key)
            for key in (
                "total_duration", "load_duration", "prompt_eval_duration",
                "eval_duration", "prompt_eval_count", "eval_count"
            )
            if response_data.get(key) is not None
        }
        set_profile_value("ollama_stats", ollama_stats)
        set_profile_value("answer_characters", len(answer))

        with profile_stage("qa.citation_processing"):
            sources = self._sources_from_citations(answer, retrieved)
        return {
            "question": question,
            "answer": answer,
            "sources": sources,
            "retrieved_chunks": retrieved,
            "model": self.model,
            "embedding_model": settings.embedding_model,
            "retrieval_strategy": strategy,
            "source_filter": source,
            "grounding_status": "answer_generated",
            "best_similarity": round(best_similarity, 4),
        }
