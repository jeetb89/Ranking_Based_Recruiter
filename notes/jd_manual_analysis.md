# JD Manual Analysis — Senior AI Engineer @ Redrob AI

## What does this role actually need?

After reading the JD twice, this is not a generic "ML engineer" role.

**Core mandate**: Own the intelligence layer — ranking, retrieval, and matching — for a talent platform. The specific stack is embeddings + hybrid search + LLM re-ranking. The JD explicitly says their current system is "BM25 + rule-based scoring, working but not great." The new hire upgrades that.

---

## The non-negotiables (hard disqualifiers if missing)

1. **Production embeddings-based retrieval** — sentence-transformers, BGE, E5, OpenAI embeddings — and has dealt with embedding drift, index refresh, retrieval-quality regression in production. Not "knows what embeddings are." Has *operated* them.

2. **Production vector DB / hybrid search experience** — Pinecone, Weaviate, Qdrant, Milvus, OpenSearch, Elasticsearch, FAISS. The specific tech doesn't matter; the operational experience does.

3. **Evaluation framework design for ranking systems** — must have thought about NDCG, MRR, MAP, offline-to-online correlation, A/B test interpretation. This is listed as a hard requirement, not nice-to-have.

4. **Strong Python + code quality** — explicitly called out. Not notebook-level.

5. **Production deployment, not research** — the JD explicitly bans pure academics: *"if you've spent your career in pure research environments without any production deployment — we will not move forward."*

---

## What would disqualify someone (even with the right title)

- **Services/consulting only** — TCS, Infosys, Wipro, Accenture, Cognizant, Capgemini named explicitly as disqualifying background. *Services + AI title = red flag.*
- **Pure academia / postdoc** — explicitly banned. Zero exceptions.
- **"AI experience" = recent LangChain tutorials** — disqualified unless substantial pre-LLM production experience exists.
- **Not writing code for 18+ months** — moved to EM/architect. Wrong track.
- **CV / speech / robotics without NLP/IR** — wrong domain, would be relearning fundamentals.
- **Only closed-source proprietary work** — no external validation signal.
- **Title mismatch** — HR Manager, Mechanical Engineer, Content Writer regardless of skill keywords listed. The dataset is full of this trap.
- **Too junior** — under 4 years is too little experience. Under 5 is a significant risk.

---

## Nice-to-have signals (push someone up the ranking)

- LLM fine-tuning (LoRA, QLoRA, PEFT)
- Learning-to-rank models (XGBoost, neural)
- HR-tech or marketplace product experience (directly adjacent)
- Distributed systems / large-scale inference
- Open-source contributions in AI/ML (GitHub score, external signal)
- Located in or willing to relocate to India (Pune/Noida preferred)
- Active on Redrob platform (open to work, low notice period, high response rate)

---

## Behavioral signals — how to use redrob_signals

The JD explicitly calls out: *"a perfect-on-paper candidate who hasn't logged in for 6 months and has a 5% response rate is, for hiring purposes, not actually available."*

Priority signals:
- `open_to_work_flag` — strong positive
- `last_active_date` — recency matters. > 90 days inactive = down-weight significantly
- `recruiter_response_rate` — < 0.2 is a red flag even for strong candidates
- `notice_period_days` — JD says sub-30d preferred, can buy out up to 30d; >90d = penalty
- `github_activity_score` — positive signal for AI/ML role; -1 (no GitHub) = mild negative
- `willing_to_relocate + India location` — extra weight for Pune/Noida candidates

Secondary / verification:
- `verified_email + verified_phone` — legitimacy check
- `interview_completion_rate` — below 0.5 = reliability concern

---

## Key insight from reading the JD twice

**This JD is specifically about retrieval + ranking for a product company, not general ML.**

The ideal profile it describes:
- 6-8 years, of which 4-5 in applied ML at **product companies**
- Shipped an end-to-end **ranking, search, or recommendation system** to real users at scale
- Thinks about **retrieval architecture** (hybrid vs dense), **evaluation** (offline vs online), **LLM integration** (fine-tune vs prompt)
- Based in India, willing to go to Noida/Pune

This means: a great ML Engineer who only did CV/time-series at a product company is a weaker fit than a mediocre NLP/search engineer at a startup. The domain specificity matters.

---

## The keyword stuffing trap (critical)

The dataset contains:
- HR Managers, Content Writers, Accountants with 8-10 AI skills listed
- The sample submission naively ranks these #1-2 by AI skill count — that is the wrong approach
- A candidate whose *title + career history* shows zero ML/AI work is a no-fit regardless of skills section

The ranking must weight **title + career history domain** heavily, not just the skills list.

---

## Honeypot warning

~80 candidates have "subtly impossible" profiles:
- 8 years exp at a company founded 3 years ago
- "expert" proficiency in 10 skills with 0 duration_months
- These have relevance tier 0 in ground truth

Natural avoidance: focus on career history consistency and skill duration coherence.
