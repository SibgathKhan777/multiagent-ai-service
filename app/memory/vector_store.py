import logging
import uuid
from typing import Optional

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    PointIdsList,
    PointStruct,
    VectorParams,
)
from sentence_transformers import SentenceTransformer

from app.config import settings

logger = logging.getLogger(__name__)

_COLLECTION = "successful_generations"
_MODEL_NAME = "all-MiniLM-L6-v2"
_DIM = 384

_client: Optional[QdrantClient] = None
_model: Optional[SentenceTransformer] = None


def _get_client() -> QdrantClient:
    global _client
    if _client is not None:
        return _client

    url = settings.QDRANT_URL
    api_key = settings.QDRANT_API_KEY

    if url and url.startswith("https://") and api_key:
        _client = QdrantClient(url=url, api_key=api_key)
        logger.info("Connected to Qdrant Cloud: %s", url)
    else:
        _client = QdrantClient(":memory:")
        logger.info("Using in-memory Qdrant (set QDRANT_URL + QDRANT_API_KEY for cloud)")

    _ensure_collection(_client)
    return _client


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        logger.info("Loading sentence-transformers model: %s", _MODEL_NAME)
        _model = SentenceTransformer(_MODEL_NAME)
    return _model


def _ensure_collection(client: QdrantClient) -> None:
    existing = {c.name for c in client.get_collections().collections}
    if _COLLECTION not in existing:
        client.create_collection(
            collection_name=_COLLECTION,
            vectors_config=VectorParams(size=_DIM, distance=Distance.COSINE),
        )
        logger.info("Created Qdrant collection: %s", _COLLECTION)


def _embed(text: str) -> list[float]:
    return _get_model().encode(text, convert_to_tensor=False).tolist()


# ── Public API ────────────────────────────────────────────────────────────────

def store_generation(idea: str, code: str, metadata: dict) -> str:
    """Embed `idea` and store the generation in Qdrant. Returns the point UUID."""
    client = _get_client()
    point_id = str(uuid.uuid4())
    vector = _embed(idea)
    payload = {
        "idea": idea,
        "code": code[:4000],  # cap at 4k chars to stay within payload limits
        **metadata,
    }
    client.upsert(
        collection_name=_COLLECTION,
        points=[PointStruct(id=point_id, vector=vector, payload=payload)],
    )
    logger.info("Stored generation id=%s for idea='%s'", point_id, idea[:60])
    return point_id


def search_similar(idea: str, top_k: int = 3) -> list[dict]:
    """Return up to `top_k` similar past generations ranked by cosine similarity."""
    client = _get_client()
    vector = _embed(idea)
    result = client.query_points(
        collection_name=_COLLECTION,
        query=vector,
        limit=top_k,
        with_payload=True,
        score_threshold=0.5,  # skip very dissimilar results
    )
    return [
        {
            "score": round(hit.score, 3),
            "idea": hit.payload.get("idea", ""),
            "code_snippet": hit.payload.get("code", "")[:500],
            **{
                k: v
                for k, v in hit.payload.items()
                if k not in ("idea", "code")
            },
        }
        for hit in result.points
    ]


def delete_generation(id: str) -> bool:
    """Delete a stored generation by its UUID. Returns True on success."""
    client = _get_client()
    client.delete(
        collection_name=_COLLECTION,
        points_selector=PointIdsList(points=[id]),
    )
    logger.info("Deleted generation id=%s", id)
    return True
