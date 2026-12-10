# ADR 0003 — A deterministic answer baseline as the default provider

Status: accepted (2026-12-10)

## Context

The platform must run with no paid API and no large model download. Sentence
transformers and Ollama are excellent but require a download and, for generation,
a model of several gigabytes.

## Decision

Ship two defaults that need no download:

* `EmbeddingProvider=hashing` — signed feature hashing over word unigrams/bigrams,
  384 dimensions, L2 normalised. Lexical, deterministic, honest about its limits.
* `LLMProvider=extractive` — selects source sentences that overlap the question and
  returns them with `[n]` markers. It cannot invent facts.

Both sit behind interfaces, so `ollama` and `sentence_transformers` adapters are
one setting away.

## Consequences

* The full pipeline is verifiable on a laptop in seconds.
* Recall is lexical: synonyms are missed ("backups" vs "backed up"). Documented in
  the README and the ingestion guide.
* Answers are extracts, not prose. The UI labels the provider.
* Switching to neural embeddings requires re-indexing and a matching dimension
  migration (384 in v1).
