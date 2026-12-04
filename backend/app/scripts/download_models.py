from __future__ import annotations

from backend.app.core.config import get_settings, load_scoring_config


def main() -> None:
    settings = get_settings()
    cfg = load_scoring_config()["retrieval"]
    emb_id = cfg["embedding_model"]
    rr_id = cfg["reranker_model"]

    from sentence_transformers import CrossEncoder, SentenceTransformer

    print(f"Caching embedding model: {emb_id} -> {settings.models_cache_dir}")
    SentenceTransformer(emb_id, cache_folder=str(settings.models_cache_dir))

    print(f"Caching reranker model: {rr_id} -> {settings.models_cache_dir}")
    CrossEncoder(rr_id, cache_folder=str(settings.models_cache_dir))
    print("All models cached locally.")


if __name__ == "__main__":
    main()
