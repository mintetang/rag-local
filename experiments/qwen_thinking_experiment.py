"""Prepared Qwen3.5 thinking ON/OFF experiment.

Safe by default: prints the frozen request plan and performs no inference.
Use --execute only after explicit approval.
"""
from __future__ import annotations

import argparse
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "http://localhost:11434/api/chat"
MODEL = "qwen3.5:4b"
TEMPERATURE = 0.1
STREAM = False
RESULTS = ROOT / "logs" / "qwen_thinking_experiment.jsonl"

# Frozen copy of app/rag/qa.py SYSTEM_PROMPT for this isolated experiment.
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

EVIDENCE = """[Evidence source: Mendix Workflow deep introduction.pdf | Page: 21]
Mendix Microflow is a core Mendix capability for logic and flow control. It uses graphical activities and connections to define execution order, including conditions, loops, database operations, CRUD, REST/SOAP calls, calculations, notifications, and integrations. It is commonly triggered by button clicks, form submissions, or workflow tasks. Workflow handles the larger business process, including cross-department and cross-system automation; Microflow handles business logic at an individual step.

---

[Evidence source: Mendix Workflow deep introduction.pdf | Page: 7]
Workflow elements include Start event, End event, Decision, Parallel split, Wait for notification, Timer, User task, Multi-user task, Call microflow, and Call workflow.

---

[Evidence source: Mendix Workflow deep introduction.pdf | Page: 5]
Mendix Workflow supports task automation, workflow templates, visual workflow modeling, customizable workflows, and event-driven workflows. The document describes connecting core systems and external services.
"""

DIRECT_QUESTION = "What is a Mendix Microflow, and what role does it play in a Mendix application?"
DETAILED_QUESTION = (
    "Explain the respective roles of Mendix Microflows and Workflows, how they can work together, "
    "and what the supplied evidence does and does not establish about an enterprise example."
)
FOLLOWUP_QUESTION = "Can you clarify how the Microflow and Workflow responsibilities fit together?"
PRIOR_HISTORY = [
    {"role": "user", "content": "What are Mendix Microflows and Workflows?"},
    {"role": "assistant", "content": (
        "The supplied notes describe Workflow as coordinating a larger business process and "
        "Microflow as handling logic at an individual step. They list User task, Multi-user task, "
        "Call microflow, and Call workflow elements."
    )},
]


def ordinary_user_prompt(question: str) -> str:
    return f"""Retrieved evidence (use only this evidence; source labels are authoritative):
{EVIDENCE}

Question:
{question}

Answer directly and concisely while preserving all material information needed to answer the question. Prefer a short paragraph or a compact bullet list; avoid repetition and unnecessary background. Do not impose arbitrary word or item limits.

Follow the system grounding rules. Do not include inline citations, source filenames, page numbers, source labels, or citation markers in the answer; the application displays supporting sources separately below it. If the evidence supports only part of the question, answer only that part and explicitly state the limitation. If sources conflict, explain the conflict without inline citations. Do not add unsupported facts. For application/system/solution lists, enumerate every distinct item explicitly supported by the supplied evidence; do not invent missing items."""


def contextual_user_prompt() -> str:
    history = "\n\n".join(
        f'{item["role"].upper()}: {item["content"]}' for item in PRIOR_HISTORY
    )
    return f"""Conversation history (context for resolving references only; not authoritative document evidence):
{history}

Retrieved evidence (use only this evidence; source labels are authoritative):
{EVIDENCE}

Question:
{FOLLOWUP_QUESTION}

Use the conversation history to resolve the follow-up, but base new factual details only on the retrieved evidence. Answer the original current question below.

Answer directly and concisely while preserving all material information needed to answer the question. Prefer a short paragraph or a compact bullet list; avoid repetition and unnecessary background. Do not impose arbitrary word or item limits.

Follow the system grounding rules. Do not include inline citations, source filenames, page numbers, source labels, or citation markers in the answer; the application displays supporting sources separately below it. If the evidence supports only part of the question, answer only that part and explicitly state the limitation. If sources conflict, explain the conflict without inline citations. Do not add unsupported facts."""

REQUESTS = [
    (1, "direct_factual", "ON", DIRECT_QUESTION, ordinary_user_prompt(DIRECT_QUESTION)),
    (2, "direct_factual", "OFF", DIRECT_QUESTION, ordinary_user_prompt(DIRECT_QUESTION)),
    (3, "detailed_explanation", "ON", DETAILED_QUESTION, ordinary_user_prompt(DETAILED_QUESTION)),
    (4, "detailed_explanation", "OFF", DETAILED_QUESTION, ordinary_user_prompt(DETAILED_QUESTION)),
    (5, "contextual_followup", "ON", FOLLOWUP_QUESTION, contextual_user_prompt()),
]


def payload_for(mode: str, user_prompt: str) -> dict:
    payload = {
        "model": MODEL,
        "stream": STREAM,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "options": {"temperature": TEMPERATURE},
    }
    if mode == "OFF":
        payload["think"] = False  # Ollama API top-level field, deliberately outside options.
    return payload


def run() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true", help="Send the five planned inference requests.")
    args = parser.parse_args()
    print("Prepared plan only. No requests sent." if not args.execute else "Executing five prepared requests.")
    print(f"model={MODEL}; endpoint={ENDPOINT}; temperature={TEMPERATURE}; stream={STREAM}; results={RESULTS}")
    for number, kind, mode, question, user_prompt in REQUESTS:
        payload = payload_for(mode, user_prompt)
        print(f"\nREQUEST {number} type={kind} thinking={mode} id=assigned-at-execution")
        print("TOP_LEVEL_THINK=" + ("false" if mode == "OFF" else "omitted"))
        print("QUESTION=" + question)
        print("SYSTEM_PROMPT=" + SYSTEM_PROMPT)
        print("USER_PROMPT=" + user_prompt)
        if args.execute:
            started = time.perf_counter()
            response = requests.post(ENDPOINT, json=payload, timeout=600)
            total_ms = (time.perf_counter() - started) * 1000
            response.raise_for_status()
            body = response.json()
            message = body.get("message") or {}
            thinking = message.get("thinking")
            stats = {
                key: body.get(key)
                for key in ("total_duration", "load_duration", "prompt_eval_duration", "eval_duration", "prompt_eval_count", "eval_count")
                if isinstance(body.get(key), (int, float)) and not isinstance(body.get(key), bool)
            }
            eval_count = stats.get("eval_count")
            eval_duration = stats.get("eval_duration")
            result = {
                "request_id": str(uuid.uuid4()),
                "request_number": number,
                "question_type": kind,
                "thinking_mode": mode,
                "created_at_utc": datetime.now(timezone.utc).isoformat(),
                "total_request_duration_ms": round(total_ms, 3),
                "ollama": stats,
                "answer_characters": len(message.get("content") or ""),
                "thinking_field_exists": "thinking" in message,
                "thinking_characters": len(thinking) if isinstance(thinking, str) else None,
                "derived_tokens_per_second": (
                    round(eval_count / (eval_duration / 1_000_000_000), 3)
                    if isinstance(eval_count, (int, float)) and isinstance(eval_duration, (int, float)) and eval_duration > 0
                    else None
                ),
                "eval_count_semantics": "May include thinking and final-answer tokens; not established.",
                "answer": message.get("content") or "",
            }
            RESULTS.parent.mkdir(parents=True, exist_ok=True)
            with RESULTS.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(result, ensure_ascii=False) + "\n")
            # Never print or save raw message.thinking.
            print(f"RECORDED {result['request_id']} answer_chars={result['answer_characters']} thinking_present={result['thinking_field_exists']} thinking_chars={result['thinking_characters']}")


if __name__ == "__main__":
    run()
