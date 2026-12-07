# Experiment Protocol

## Split and training supervision

Use `data/manifests/split_manifest.json` as the source of split assignments.
Training uses only answerable train queries and their accepted positive qrels.
The MiniLM smoke sample uses seed 42 to select 80 of the 284 train pairs
for which a single chunk fully covers the verified answer span.

Use validation for checkpoint selection and retrieval comparisons.
Keep test questions, qrels, reference answers, and metrics out of training,
mining, and model selection.

## Corpus and labels

BM25, Dense, and Hybrid use the same fixed chunk corpus for retrieval.
A document's presence in the search corpus is separate from its use as
training supervision.

DATA-003 qrels are known positive document labels traced to original TechQA
human annotations. They may omit other relevant documents. The NVIDIA
source contexts are not gold labels.

## Gate B evidence

- `uv run --locked pytest -q`: 34 passed.
- `reports/baseline_results.md`: matching hashes for all four evaluation
  inputs and matching per-query labels across BM25, Dense, and Hybrid.
- Validation: 136 total, 89 scored, 45 impossible, and 2 missing positive qrels.
- The training-pair audit confirmed agreement between queries and the split
  manifest, no group crossing splits, and 417 train question–document pairs.
