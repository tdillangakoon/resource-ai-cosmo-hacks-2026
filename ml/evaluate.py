"""Evaluate search quality on the labelled queries (spec 10.9): keyword-only vs semantic-only vs hybrid.

  cd ml && pip install -r requirements.txt
  python evaluate.py                          # keyword baseline only (no key needed)
  GEMINI_API_KEY=... python evaluate.py       # also semantic + hybrid (embeddings cached in data/)

Runs in memory with the same ranking code the API uses (backend/app/search/ranking.py).
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "backend"))

from app.ai.client import AIUnavailable, GeminiClient  # noqa: E402
from app.ai.embeddings import listing_text  # noqa: E402
from app.search.ranking import SEMANTIC_SHARE  # noqa: E402

DIM = 768
CACHE = HERE / "data" / "embeddings_cache.json"


def load():
    listings = json.loads((HERE / "data" / "sample_listings.json").read_text())
    queries = json.loads((HERE / "data" / "labelled_queries.json").read_text())
    return listings, queries


def keyword_scores(docs, queries):
    vec = TfidfVectorizer(stop_words="english", sublinear_tf=True, ngram_range=(1, 2))
    d = vec.fit_transform(docs)
    q = vec.transform(queries)
    return (q @ d.T).toarray()  # cosine, since TF-IDF rows are L2-normalised


def semantic_scores(client, docs, queries):
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}

    def emb(text, kind):
        key = f"{kind}|{client.embed_model}|{text}"
        if key not in cache:
            cache[key] = client.embed(text, kind)
        return cache[key]

    d = np.array([emb(t, "RETRIEVAL_DOCUMENT") for t in docs])
    q = np.array([emb(t, "RETRIEVAL_QUERY") for t in queries])
    CACHE.write_text(json.dumps(cache))
    return q @ d.T  # vectors are unit length, so this is cosine similarity


def minmax(row):
    lo, hi = row.min(), row.max()
    return (row - lo) / (hi - lo) if hi > lo else np.zeros_like(row)


def metrics(scores, ids, queries):
    p5, pk, hit1, hit5, rr = [], [], [], [], []
    for row, item in zip(scores, queries, strict=True):
        rel = set(item["relevant"])
        order = [ids[i] for i in np.argsort(-row)]
        top5 = order[:5]
        p5.append(sum(x in rel for x in top5) / 5)
        k = min(5, len(rel))  # P@5 can't reach 100% when fewer than 5 items are relevant
        pk.append(sum(x in rel for x in order[:k]) / k)
        hit1.append(order[0] in rel)
        hit5.append(any(x in rel for x in top5))
        rr.append(next((1 / (i + 1) for i, x in enumerate(order) if x in rel), 0.0))
    return {
        "P@5 (raw)": np.mean(p5),
        "P@k, k=min(5,|rel|)": np.mean(pk),
        "Hit@1": np.mean(hit1),
        "Hit@5": np.mean(hit5),
        "MRR": np.mean(rr),
    }


def main():
    listings, queries = load()
    ids = [x["id"] for x in listings]
    docs = [listing_text(x["title"], x["description"], x["category"]) for x in listings]
    qtexts = [q["query"] for q in queries]
    results = {"keyword-only (TF-IDF)": metrics(keyword_scores(docs, qtexts), ids, queries)}

    client = GeminiClient(
        os.environ.get("GEMINI_API_KEY", ""),
        os.environ.get("GEMINI_EMBED_MODEL", "gemini-embedding-001"),
        "unused",
        DIM,
    )
    if client.enabled:
        try:
            kw = keyword_scores(docs, qtexts)
            sem = semantic_scores(client, docs, qtexts)
            hyb = np.array([SEMANTIC_SHARE * minmax(s) + (1 - SEMANTIC_SHARE) * minmax(k) for s, k in zip(sem, kw, strict=True)])
            results["semantic-only"] = metrics(sem, ids, queries)
            results["hybrid"] = metrics(hyb, ids, queries)
        except AIUnavailable as e:
            print(f"Semantic evaluation skipped: {e}")
    else:
        print("GEMINI_API_KEY not set: showing the keyword baseline only.\n")

    cols = list(next(iter(results.values())))
    print(f"{len(queries)} queries, {len(listings)} listings\n")
    print(f"{'method':<24}" + "".join(f"{c:>22}" for c in cols))
    for name, m in results.items():
        print(f"{name:<24}" + "".join(f"{m[c]:>22.2f}" for c in cols))
    print("\nNote: labels are a starter set. Review and extend them by hand before quoting numbers.")


if __name__ == "__main__":
    main()
