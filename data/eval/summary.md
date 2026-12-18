| run | stage | P@5 | P@10 | nDCG@5 | nDCG@10 | AP | RR | judged@10 |
|---|---|---|---|---|---|---|---|---|
| bm25_all | combined | 0.880 | 0.760 | 0.712 | 0.726 | 0.757 | 1.000 | 0.930 |
| bm25_meta | metadata | 0.420 | 0.320 | 0.433 | 0.418 | 0.311 | 0.700 | 0.900 |
| bm25_meta_norm | metadata | 0.760 | 0.640 | 0.659 | 0.655 | 0.540 | 0.833 | 1.000 |
| bm25_meta_wiki | wikipedia | 0.860 | 0.740 | 0.695 | 0.698 | 0.717 | 1.000 | 1.000 |
| bm25_mm_ollama | multimodal | 0.820 | 0.650 | 0.702 | 0.682 | 0.615 | 1.000 | 0.850 |
| bm25_mm_ollama_blind | multimodal | 0.740 | 0.660 | 0.647 | 0.678 | 0.590 | 1.000 | 0.810 |
| bm25_wiki_only | wikipedia | 0.740 | 0.600 | 0.635 | 0.597 | 0.488 | 0.933 | 1.000 |
| imslp_search | metadata | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |

**Category: abstract** (nDCG@10)

| run | nDCG@10 | P@10 |
|---|---|---|
| bm25_all | 0.618 | 0.725 |
| bm25_meta | 0.079 | 0.050 |
| bm25_meta_norm | 0.439 | 0.500 |
| bm25_meta_wiki | 0.562 | 0.650 |
| bm25_mm_ollama | 0.540 | 0.525 |
| bm25_mm_ollama_blind | 0.516 | 0.575 |
| bm25_wiki_only | 0.538 | 0.625 |
| imslp_search | 0.000 | 0.000 |

**Category: abstract/objective** (nDCG@10)

| run | nDCG@10 | P@10 |
|---|---|---|
| bm25_all | 0.730 | 0.800 |
| bm25_meta | 0.414 | 0.200 |
| bm25_meta_norm | 0.459 | 0.400 |
| bm25_meta_wiki | 0.743 | 0.900 |
| bm25_mm_ollama | 0.511 | 0.500 |
| bm25_mm_ollama_blind | 0.351 | 0.400 |
| bm25_wiki_only | 0.765 | 0.900 |
| imslp_search | 0.000 | 0.000 |

**Category: objective** (nDCG@10)

| run | nDCG@10 | P@10 |
|---|---|---|
| bm25_all | 0.780 | 0.750 |
| bm25_meta | 0.863 | 0.700 |
| bm25_meta_norm | 0.898 | 0.775 |
| bm25_meta_wiki | 0.766 | 0.750 |
| bm25_mm_ollama | 0.816 | 0.775 |
| bm25_mm_ollama_blind | 0.885 | 0.775 |
| bm25_wiki_only | 0.625 | 0.550 |
| imslp_search | 0.000 | 0.000 |

**Category: objective/abstract** (nDCG@10)

| run | nDCG@10 | P@10 |
|---|---|---|
| bm25_all | 0.938 | 0.900 |
| bm25_meta | 0.000 | 0.000 |
| bm25_meta_norm | 0.738 | 0.900 |
| bm25_meta_wiki | 0.928 | 0.900 |
| bm25_mm_ollama | 0.890 | 0.800 |
| bm25_mm_ollama_blind | 0.826 | 0.800 |
| bm25_wiki_only | 0.558 | 0.400 |
| imslp_search | 0.000 | 0.000 |
