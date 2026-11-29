# Provider instructions

Keep imported and external rate data outside `core`, Qt, and financial formulas. Preserve original dates, exact Decimal values, units, source identity, content hash, and observation classification. A user-supplied source claim is not verified provenance. Reject malformed or ambiguous data without inventing values. Provider tests must be deterministic and offline; automatic network retrieval requires separately verified access rights and owner approval. The root `AGENTS.md` controls phase and Git authorization.
