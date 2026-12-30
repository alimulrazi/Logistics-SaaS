# Exercise 5: AI document processing

```mermaid
flowchart LR
  U[Upload] --> F[Check size, type, duplicate]
  F --> E[LLM extracts to fixed schema]
  E -- failure --> M[FAILED: type values by hand]
  E --> V[Rule-based validation]
  V --> R[NEEDS_REVIEW]
  R --> H{Person}
  M --> H
  H -- approve, re-validated --> A[APPROVED, optionally complete job]
  H -- reject --> X[REJECTED]
```

## Extractors

- `mock` (default): offline, reads `Label: value` lines. It is **not AI**; it exists so
  the workflow and tests run without a key.
- `claude`: set `EXTRACTOR=claude` and `ANTHROPIC_API_KEY`. Sends PDF, image or text and
  requires a reply matching the `DeliveryNote` schema. Tested against a fake server only,
  so **try it with a real key and real documents before presenting it**.

## Design points

- **Schema guarantees shape, not truth.** So rules check job reference, dates, weight,
  customer, duplicates and signature against the database.
- **Errors block, warnings need a tick.** Nothing is auto-approved.
- **Model confidence is self-reported.** Treat it as a hint, never as a gate to skip review.
- **Prompt injection:** document text is untrusted. The model has no tools and no write
  access; output is schema-limited; rules and a person sit between it and any change.
  A forged document can still contain plausible false values.
- **Audit:** original extraction (`extracted`) and approved values (`final`) are both kept,
  with reviewer, time and note.
- **Privacy:** delivery notes hold personal data. Check the provider's retention and
  processing terms before sending real ones.

## For production

Queue with retries, object storage, virus scan, page limits, document preview beside
the review form, side-by-side diff, per-tenant cost limits, and an evaluation set of
labelled documents to measure field accuracy before changing model or prompt.
Track how often reviewers correct each field.
