import os
import hashlib
import pickle
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

CACHE_DIR = Path(__file__).parent.parent.parent / "cache"
LLM_CACHE_PATH = CACHE_DIR / "llm_cache.pkl"
EMB_CACHE_PATH = CACHE_DIR / "emb_cache.pkl"

_client = None


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    return _client


def _load_cache(path: Path) -> dict:
    if path.exists():
        with open(path, "rb") as f:
            return pickle.load(f)
    return {}


def _save_cache(cache: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        pickle.dump(cache, f)


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def call_llm(prompt: str, model: str = "gpt-4o-mini", temperature: float = 0) -> str:
    cache_key = _hash(f"{model}:{temperature}:{prompt}")
    cache = _load_cache(LLM_CACHE_PATH)

    if cache_key in cache:
        return cache[cache_key]

    response = _get_client().chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=temperature,
    )
    result = response.choices[0].message.content

    cache[cache_key] = result
    _save_cache(cache, LLM_CACHE_PATH)
    return result


def call_llm_json(prompt: str, model: str = "gpt-4o-mini", temperature: float = 0) -> dict:
    """Like call_llm but forces JSON output and returns a parsed dict."""
    import json

    cache_key = _hash(f"json:{model}:{temperature}:{prompt}")
    cache = _load_cache(LLM_CACHE_PATH)

    if cache_key in cache:
        return cache[cache_key]

    response = _get_client().chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=temperature,
        response_format={"type": "json_object"},
    )
    raw = response.choices[0].message.content
    result = json.loads(raw)

    cache[cache_key] = result
    _save_cache(cache, LLM_CACHE_PATH)
    return result


def get_embedding(text: str, model: str = "text-embedding-3-small") -> list[float]:
    cache_key = _hash(f"{model}:{text}")
    cache = _load_cache(EMB_CACHE_PATH)

    if cache_key in cache:
        return cache[cache_key]

    response = _get_client().embeddings.create(
        model=model,
        input=text,
    )
    result = response.data[0].embedding

    cache[cache_key] = result
    _save_cache(cache, EMB_CACHE_PATH)
    return result


def batch_embed_texts(
    texts: list[str],
    model: str = "text-embedding-3-small",
    batch_size: int = 100,
) -> list[list[float]]:
    """
    Embed a list of texts using batched API calls (one call per batch_size texts).
    Checks and updates the shared EMB_CACHE_PATH for each text.
    Returns embeddings in the same order as input texts.
    """
    cache = _load_cache(EMB_CACHE_PATH)
    keys = [_hash(f"{model}:{t}") for t in texts]
    results: list[list[float] | None] = [cache.get(k) for k in keys]

    # Find which indices need API calls
    missing_idx = [i for i, r in enumerate(results) if r is None]

    if missing_idx:
        # Process missing texts in batches
        for batch_start in range(0, len(missing_idx), batch_size):
            chunk_idx = missing_idx[batch_start : batch_start + batch_size]
            chunk_texts = [texts[i] for i in chunk_idx]

            response = _get_client().embeddings.create(model=model, input=chunk_texts)
            # API returns embeddings in input order
            for list_pos, orig_idx in enumerate(chunk_idx):
                emb = response.data[list_pos].embedding
                results[orig_idx] = emb
                cache[keys[orig_idx]] = emb

        _save_cache(cache, EMB_CACHE_PATH)

    return results  # type: ignore[return-value]
