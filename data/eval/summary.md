| run | stage | P@5 | P@10 | nDCG@5 | nDCG@10 | AP | RR | judged@10 |
|---|---|---|---|---|---|---|---|---|
| bm25_all | combined | 0.800 | 0.750 | 0.620 | 0.650 | 0.696 | 0.882 | 1.000 |
| bm25_meta | metadata | 0.450 | 0.350 | 0.425 | 0.431 | 0.336 | 0.653 | 0.917 |
| bm25_meta_norm | metadata | 0.767 | 0.667 | 0.626 | 0.633 | 0.538 | 0.778 | 1.000 |
| bm25_meta_wiki | wikipedia | 0.767 | 0.692 | 0.618 | 0.630 | 0.632 | 0.944 | 1.000 |
| bm25_mm_ollama | multimodal | 0.833 | 0.742 | 0.666 | 0.688 | 0.621 | 0.917 | 1.000 |
| bm25_mm_ollama_blind | multimodal | 0.817 | 0.750 | 0.670 | 0.713 | 0.632 | 1.000 | 1.000 |
| bm25_wiki_only | wikipedia | 0.667 | 0.575 | 0.594 | 0.564 | 0.429 | 0.889 | 1.000 |
| imslp_search | metadata | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |

**Category: abstract** (nDCG@10)

| run | nDCG@10 | P@10 |
|---|---|---|
| bm25_all | 0.656 | 0.825 |
| bm25_meta | 0.079 | 0.050 |
| bm25_meta_norm | 0.432 | 0.500 |
| bm25_meta_wiki | 0.552 | 0.650 |
| bm25_mm_ollama | 0.607 | 0.650 |
| bm25_mm_ollama_blind | 0.575 | 0.675 |
| bm25_wiki_only | 0.528 | 0.625 |
| imslp_search | 0.000 | 0.000 |

**Category: abstract/objective** (nDCG@10)

| run | nDCG@10 | P@10 |
|---|---|---|
| bm25_all | 0.656 | 0.900 |
| bm25_meta | 0.359 | 0.200 |
| bm25_meta_norm | 0.398 | 0.400 |
| bm25_meta_wiki | 0.644 | 0.900 |
| bm25_mm_ollama | 0.584 | 0.800 |
| bm25_mm_ollama_blind | 0.468 | 0.600 |
| bm25_wiki_only | 0.664 | 0.900 |
| imslp_search | 0.000 | 0.000 |

**Category: objective** (nDCG@10)

| run | nDCG@10 | P@10 |
|---|---|---|
| bm25_all | 0.593 | 0.633 |
| bm25_meta | 0.750 | 0.633 |
| bm25_meta_norm | 0.788 | 0.783 |
| bm25_meta_wiki | 0.630 | 0.650 |
| bm25_mm_ollama | 0.722 | 0.767 |
| bm25_mm_ollama_blind | 0.820 | 0.800 |
| bm25_wiki_only | 0.572 | 0.517 |
| imslp_search | 0.000 | 0.000 |

**Category: objective/abstract** (nDCG@10)

| run | nDCG@10 | P@10 |
|---|---|---|
| bm25_all | 0.968 | 1.000 |
| bm25_meta | 0.000 | 0.000 |
| bm25_meta_norm | 0.738 | 0.900 |
| bm25_meta_wiki | 0.928 | 0.900 |
| bm25_mm_ollama | 0.917 | 0.900 |
| bm25_mm_ollama_blind | 0.863 | 0.900 |
| bm25_wiki_only | 0.558 | 0.400 |
| imslp_search | 0.000 | 0.000 |
