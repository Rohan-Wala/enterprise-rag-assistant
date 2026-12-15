# Development hardware and model choices

Record measured numbers here as you go. They belong in the final README.

## Machine

| | |
| --- | --- |
| CPU | Intel Core i3-8100, 4 threads |
| RAM | 8 GB (plus 4 GB swap, too slow to rely on) |
| GPU | Intel UHD 630, not used for inference |

## Model plan

| Role | Model | Approx. RAM |
| --- | --- | --- |
| Dev LLM | `llama3.2:1b` | 1 to 1.5 GB |
| Demo and evaluation LLM | `llama3.2:3b` | 2 to 2.5 GB |
| Embeddings (Phase 3) | `all-MiniLM-L6-v2` or `bge-small-en-v1.5` | 100 to 200 MB |
| Reranker (Phase 6) | `cross-encoder/ms-marco-MiniLM-L-6-v2` | about 100 MB |

Use CPU-only PyTorch when embeddings are added to avoid a multi-GB CUDA download.

## Measurements (fill in)

| Date | Model | Context size | Time to first token | Tokens per second | Peak RAM |
| --- | --- | --- | --- | --- | --- |
| | | | | | |
