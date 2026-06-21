# Step 24 — Top-10 Portfolio Labels

Labels: **core_fit** (7), **stretch** (2), **wildcard** (1)

Assigned from Step 18 hybrid ranking (before LLM rerank). Update ranks after running `--precompute`.

| Rank | Candidate | Title | Company | YOE | Adv Retrieval | Label | Justification |
|------|-----------|-------|---------|-----|--------------|-------|---------------|
| 1 | CAND_0081846 | Lead AI Engineer | Razorpay | 6.7 | 9 | **core_fit** | Exact stack match: IR, pgvector, LTR, Elasticsearch at Indian fintech product company. Growth trajectory, 30-day notice. |
| 2 | CAND_0077337 | Staff MLE | Paytm | 7.0 | 8 | **core_fit** | Qdrant + BM25 + Semantic Search in production at India's largest fintech. Strongest behavioral signals (resp_rate 0.95). |
| 3 | CAND_0018499 | Senior MLE | Zomato | 7.2 | 7 | **core_fit** | Weaviate + Pinecone + Milvus + LTR stack; 15-day notice makes them fastest-available strong candidate. |
| 4 | CAND_0071974 | Senior AI Engineer | Netflix | 7.8 | 9 | **core_fit** | Deepest retrieval specialisation in pool (LTR + Weaviate + BM25 + Pinecone + Qdrant). Lower behavioral score (open, 45d inactive) is the only gap. |
| 5 | CAND_0062247 | AI Engineer | Google | 7.3 | 6 | **stretch** | Strong technical profile with 6 adv retrieval skills, but mega-corp background (Google scale) may mean slower execution pace than startup Redrob needs. Missing 1-2 key IR tools vs core candidates. |
| 6 | CAND_0076163 | NLP Engineer | Ola | 6.9 | 6 | **core_fit** | Semantic search and embedding stack at high-scale Indian product company. Excellent behavioral signals (resp_rate 0.95). |
| 7 | CAND_0044855 | Senior Data Scientist | Flipkart | 6.6 | 7 | **core_fit** | "Data Scientist" title undersells retrieval depth — LTR + OpenSearch + IR descriptions confirm IR-first work at India's top e-commerce search platform. |
| 8 | CAND_0099806 | AI Engineer | Mad Street Den | 4.6 | 8 | **wildcard** | 8 advanced retrieval skills at only 4.6 YOE — exceptional retrieval depth for the experience level. Fast-ramp hire with high upside; the risk is below-minimum years (JD asks 5+). |
| 9 | CAND_0079387 | AI Engineer | Microsoft | 6.9 | 5 | **stretch** | Solid AI generalist with 5 adv retrieval skills, but fewer specialised IR tools than others at this rank. Microsoft culture/scale is different from Redrob's startup pace. |
| 10 | CAND_0075574 | MLE | Haptik | 5.7 | 7 | **core_fit** | Production retrieval at Haptik (conversational AI) directly mirrors HR-tech candidate search: same embedding + vector DB + semantic match stack. |

## Label Distribution
- **core_fit** (7): CAND_0081846, CAND_0077337, CAND_0018499, CAND_0071974, CAND_0076163, CAND_0044855, CAND_0075574
- **stretch** (2): CAND_0062247, CAND_0079387
- **wildcard** (1): CAND_0099806

## Decision Criteria

**core_fit**: ≥7 advanced retrieval skills OR (≥5 adv retrieval + product company + India-based + ≤60d notice). The role demands someone who has shipped retrieval in production — these candidates have all three components.

**stretch**: Strong technical profile but one meaningful gap: wrong company culture/scale, borderline retrieval skill count, or missing a key tool. Worth interviewing but needs validation.

**wildcard**: A profile that breaks the pattern but has one signal that's undeniably excellent. CAND_0099806's retrieval depth at 4.6 YOE suggests either extremely fast growth or unusual exposure to IR systems early in career — worth a phone screen to verify.
