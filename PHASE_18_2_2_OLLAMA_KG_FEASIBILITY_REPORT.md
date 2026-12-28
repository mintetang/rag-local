# Phase 18.2.2 — Ollama-Based Knowledge Graph Extraction Feasibility Assessment

**Assessment date:** 2026-12-24  
**Scope:** Read-only environment inspection and direct local Ollama requests. No application/database changes or corpus-wide extraction.

## 1. Executive summary

**Recommendation: CONDITIONAL GO for a controlled prototype; not yet a quality GO for production extraction.** The currently configured local model is available, the Ollama API is reachable, and Ollama 0.40.19 accepted both JSON mode and a JSON Schema through its `format` parameter. In these limited probes, schema-constrained responses were parseable and the empty-result case returned empty arrays.

The probes also show why schema validity is not enough: in one response the model promoted tentative wording (“may use”) into a relationship with confidence 0.9, and classified “warehouse team” as an organization. Ordinary JSON mode returned valid JSON with the wrong field shapes. These observations indicate that prompts and schema constraints alone do not establish factual precision.

The requested document-level extraction assessment could not be completed. `FlexSim_vs_SIMUL8.pdf` and `Green Warehouse KPIs.pdf` were not found in the inspected local project files. The only available local text candidate, `data/text/kgraph.md`, is a README for a knowledge-graph prototype and does not contain representative manufacturing facts. No user-provided sample text was available. Consequently, entity/relationship accuracy, duplicate rate, naming consistency, unsupported-relationship rate, and provenance retention on actual project documents remain unmeasured.

The local instance requires no external paid LLM for the probes. The configured RAG settings point to `http://localhost:11434`, `qwen3.5:4b`, and `embeddinggemma-2:740m`; both models are listed locally. This is evidence of technical reachability and structured-response feasibility, not evidence that extraction quality is adequate for the user’s documents.

## 2. Verified Ollama environment

| Item | Result | Evidence |
|---|---|---|
| Installed Ollama version | `0.40.19` | `ollama --version` and `GET /api/version` both returned this version. |
| Service reachable | Yes | Direct requests to `http://localhost:11434/api/version`, `/api/tags`, and `/api/chat` succeeded. |
| Configured base URL | `http://localhost:11434` | Effective `app.config.settings.ollama_base_url`; only non-secret settings were printed. |
| Configured LLM | `qwen3.5:4b` | Effective `app.config.settings.llm_model`. |
| Configured embedding model | `embeddinggemma-2:740m` | Effective `app.config.settings.embedding_model`. |
| Configured LLM locally available | Yes | `/api/tags` and `ollama list` included `qwen3.5:4b`. |
| Other local models | `qwen3:4b-instruct`, `qwen3:8b` | `/api/tags` and `ollama list`. |
| GPU snapshot | NVIDIA RTX A2000 Laptop GPU, 8 GB; 6,222 MiB reported in use; Ollama `llama-server.exe` visible | Read-only `nvidia-smi` snapshot. This is system-wide reported usage, not a model-specific allocation benchmark. |

No credentials or secret values were included in this report.

## 3. Model and structured JSON test results

### Test method

Sent direct, synchronous HTTP POST requests to `/api/chat` with `model: qwen3.5:4b`, `stream: false`, `think: false`, and temperature 0. Used a short, explicitly supplied synthetic sentence for schema-behavior testing (not a document-derived sample). Tested (a) `format: "json"`, (b) an explicit JSON Schema requiring entity and relationship object fields, and (c) an empty-result request with the same schema.

### Results

| Test | HTTP / latency | JSON syntax | Shape / observation |
|---|---:|---|---|
| JSON mode | 200 / 11.43 s | Valid JSON object | Wrong required item shapes: `entities` contained strings and `relationships` contained 3-element arrays. This does not meet the requested entity/relationship structure. |
| Schema-constrained output | 200 / 5.49 s | Valid JSON object | Returned entity objects with `id/name/type` and relationship objects with `subject/predicate/object/evidence/confidence`. However, “warehouse team” was labeled an organization, and a relationship using predicate `used by` was emitted from a source sentence saying the team “may use” FlexSim. This is an unsupported certainty/relationship for a strict factual graph. |
| Schema-constrained empty result | 200 / 2.59 s | Valid JSON object | Returned `{"entities": [], "relationships": []}` with both values as arrays. No explanatory text outside the JSON content. |

Representative JSON-mode output:

```json
{"entities": ["FlexSim", "warehouse team"], "relationships": [["FlexSim", "model", "material flow"]]}
```

Representative schema-mode output (as returned):

```json
{"entities": [{"id": "FlexSim", "name": "FlexSim", "type": "software"}, {"id": "warehouse team", "name": "warehouse team", "type": "organization"}], "relationships": [{"subject": "FlexSim", "predicate": "used by", "object": "warehouse team", "evidence": "A warehouse team may use FlexSim to model material flow.", "confidence": 0.9}, {"subject": "FlexSim", "predicate": "is", "object": "3D simulation software product", "evidence": "FlexSim is a 3D simulation software product.", "confidence": 0.9}]}
```

The schema probe confirms that the current Ollama server/model accepted the schema argument in these calls and returned JSON matching the tested outer/nested key and primitive types. The full JSON Schema is available in the temporary command used during the assessment; it was not saved into the project. No repeated-run or broad adversarial schema study was performed, so this is not a statistical schema-reliability claim. The returned `confidence` values are model-generated and are not calibrated measurements.

## 4. Entity extraction results

Actual document-level entity extraction was **not tested**. The supplied synthetic sentence produced candidate names “FlexSim” and “warehouse team”; the model labeled these as software and organization respectively. The second classification is questionable in this context: the text only says “a warehouse team,” without identifying a named organization. Because the sample is synthetic and not one of the requested document texts, this is a prompt/schema behavior observation only.

No duplicate-entity rate or naming-consistency score can be calculated from one response on non-document text. No silent cleanup or normalization was applied to the returned data.

## 5. Relationship extraction results

Actual relationship accuracy on project documents was **not tested**. In the synthetic probe, the source sentence said: “A warehouse team may use FlexSim to model material flow.” The schema-constrained output emitted a `FlexSim used by warehouse team` relationship with confidence 0.9. The evidence quote is present, but the relationship strips the source modality “may” and turns a possible use into an asserted edge. This is a representative unsupported-certainty failure under the brief’s requirement not to infer unsupported relationships.

The same response also represented “FlexSim is a 3D simulation software product” with an exact supporting quote. That is a structurally usable example, but it does not establish document-level precision.

## 6. Provenance assessment

The direct probes supplied no source filename, chunk ID, page, or chunk index, and the tested schema did not include those fields. Therefore, this assessment did not demonstrate end-to-end provenance retention. It must not be counted as satisfying acceptance criterion A6.

Previous source inspection found that RAG Local stores indexed chunks with `chunk_id`, `source`, `page`, `chunk_index`, and `content`, and exposes them through `VectorStore.chunks_for_source_content(source)` / `GET /documents/content`. That provides a plausible provenance payload for a future extraction test, but this phase did not access PostgreSQL or call the application endpoint. No provenance identifiers have been fabricated.

## 7. Quality and performance assessment

### Observed

- All three direct model calls returned HTTP 200 and JSON parse succeeded.
- JSON mode did not enforce the requested inner data shapes in its response.
- Schema mode returned the requested fields in the two non-empty objects and handled an empty-result case.
- One schema-mode relationship lost the uncertainty in “may use”; the model-generated confidence of 0.9 did not prevent this issue.
- Wall-clock times were 11.43 seconds for the first JSON-mode request, 5.49 seconds for the schema-mode request, and 2.59 seconds for the empty-result request. First-request timing included a reported Ollama load duration of about 8.44 seconds; the schema-mode response reported about 0.013 seconds of load duration. The first call likely paid model loading cost, but this interpretation is an inference.
- GPU status at inspection time showed 6,222 MiB of 8,192 MiB in use, with the Ollama process present. No controlled memory, throughput, concurrency, or sustained-load benchmark was run.

### Assessment

The setup is technically capable of producing structured JSON under an explicit schema in these examples. It is not yet shown to be reliable enough for unattended graph assertion persistence. A future prototype should treat every model response as untrusted, validate the schema, preserve modality/negation, require exact evidence spans, and either reject uncertain assertions or retain them with explicit modality/status. Human review or a conservative verification pass is advisable until actual-document precision is measured.

Per-chunk extraction is a reasonable initial experiment because RAG already exposes chunk text with source/page/chunk identifiers and because it bounds prompt size. Whether to batch chunks depends on measured latency/context and provenance behavior. Existing RAG calls are synchronous and have no persistent background job framework; if extraction runs across many documents, a durable job mechanism would likely be needed to provide progress/recovery without blocking requests. KG extraction can remain an optional path if implemented separately; this phase did not test application integration or its effect on normal RAG behavior.

## 8. Limitations and unresolved questions

- The named PDFs `FlexSim_vs_SIMUL8.pdf` and `Green Warehouse KPIs.pdf` were not found in the inspected project files. No live application or database access was attempted under the brief’s constraints.
- No representative manufacturing/technical terminology document was available. `data/text/kgraph.md` is prototype documentation and was not substituted as evidence of manufacturing extraction quality.
- The exact requested tasks—entity and relationship accuracy, duplicate rate, naming consistency, unsupported relationship rate and evidence traceability—remain unresolved for actual documents.
- Only one run per non-empty JSON format and one empty-result run were performed. Results do not establish repeatability across prompts, chunks, temperature, model reloads, or longer context.
- No test with provenance fields in the prompt/schema was performed.
- No concurrency, timeout, context-window, sustained GPU memory, or load test was performed. Current GPU memory usage is only a point-in-time snapshot.
- Ollama locally serving the model avoids use of an external paid LLM for these probes; operational integrations, telemetry, or future alternatives were not assessed.
- No external model/API or paid service was used.

## 9. Acceptance criteria checklist

| ID | Criterion | Status | Evidence / limitation |
|---|---|---|---|
| A1 | Existing Ollama instance can be reached. | **PASS** | Version, tags and chat endpoints returned successfully at localhost. |
| A2 | Configured local LLM is available. | **PASS** | Effective setting is `qwen3.5:4b`; tags/list include it. |
| A3 | Model can produce valid structured JSON. | **PARTIAL** | Schema mode returned parseable correctly shaped examples, including empty arrays; JSON mode produced wrong inner shapes and only a few calls were tested. |
| A4 | Meaningful entities can be extracted from actual document text. | **NOT TESTED** | Requested documents/text samples unavailable. |
| A5 | Relationships are supported by source evidence. | **NOT ESTABLISHED** | Synthetic schema response included a quote but overstated a “may use” sentence as an asserted relation. No requested source document was tested. |
| A6 | Extraction output can retain source/chunk/page provenance when supplied. | **NOT TESTED** | No provenance fields were supplied in the probe. Existing RAG fields are known from source inspection only. |
| A7 | Duplicate entities and unsupported relationships can be evaluated. | **PARTIAL** | One unsupported-certainty behavior observed; no duplicate-rate evaluation possible without repeated actual-document extraction. |
| A8 | No OpenAI API or external paid LLM is required. | **PASS for these probes** | Direct requests went to local Ollama only. |
| A9 | Existing RAG Local source code and database remain unchanged. | **PASS** | No source/config edits, SQL, DB calls, or application requests were made. Only direct Ollama inference requests and read-only inspection were performed. |
| A10 | Findings support a clear GO / CONDITIONAL GO / NO-GO decision. | **PASS** | Conditional GO for a bounded prototype; production-quality extraction remains unproven. |

## 10. GO / CONDITIONAL GO / NO-GO recommendation

**CONDITIONAL GO.** Proceed only to a controlled, non-production prototype after representative source text is provided or safely made available. The local environment supports direct model access and schema-constrained JSON responses, but current evidence is insufficient to approve unattended extraction or persistence. JSON mode alone is unsuitable for the tested structure, and schema-constrained output still showed a factual-modality error.

## 11. Recommended next milestone

Run a small, repeatable extraction benchmark on user-approved text from the two named PDFs and one manufacturing/technical document. Preserve each original text segment and its real `source`, `chunk_id`, `page`, and `chunk_index`; run multiple schema-constrained extractions without post-hoc correction; score entity duplicates, relationship direction, modality/negation, unsupported assertions, exact evidence spans, JSON validity, latency, and provenance recall. Agree on acceptance thresholds before implementation. Keep the trial isolated from application and database writes.

## 12. Production-change confirmation

No Python, React, configuration, `.env`, database schema, table, index, or record was changed. No package was installed or altered. No RAG Local service was started, stopped, or restarted. No database connection or SQL execution occurred. This report is the only file created in the project for this phase. The temporary probe was executed inline and was not saved as a project artifact.
