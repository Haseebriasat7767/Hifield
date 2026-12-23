# Hifield Model Research & Training Programme

## Current state
Hifield orchestrates external model providers. This repository does not contain a proprietary image, video, speech or foundation model, and no foundation model training is claimed.

## Recommended progression
1. Rights-cleared datasets, consent/provenance records, deletion workflows and evaluation splits.
2. Task-specific benchmarks for screenplay structure, character identity consistency, shot quality, speech alignment and temporal continuity.
3. Baseline external providers and small open-weight models on fixed held-out sets.
4. Fine-tune small task-specific models/adapters only where measurable quality, latency or cost benefits justify it.
5. Evaluate safety, bias, memorization, copyright, licensing and robustness before release.
6. Consider foundation-model pretraining only after a documented compute, data, research staffing and financing plan.

## Infrastructure
- Versioned object storage and dataset manifests
- GPU orchestration and experiment tracking
- Reproducible training containers and pinned dependencies
- Evaluation harness and model registry
- Data governance, legal review and safety red-teaming

Configuration keys: HIFIELD_MODEL_ROUTES for task-specific candidate order, HIFIELD_MODEL_FALLBACKS for default fallback model IDs, HIFIELD_MODEL_PRICING_USD for internal unit prices. Prices are estimates unless reconciled with provider invoices.
