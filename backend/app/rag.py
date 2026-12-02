import csv
import hashlib
import math
import os
import re
from datetime import date
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from openai import AsyncOpenAI
from qdrant_client import AsyncQdrantClient, models

MODE = os.getenv("AI_MODE", "mock")
EMBED = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
MODEL = os.getenv("OPENAI_TEXT_MODEL", "gpt-4.1-mini")
KB = Path(__file__).resolve().parents[2] / "knowledge-base"
VECTOR_SIZE = 1536 if MODE == "openai" else 512
COLLECTION = "madster_policy_2026_06_v1_" + hashlib.sha256(
    (EMBED if MODE == "openai" else "local-hash-v1").encode()).hexdigest()[:10]
STOP = set("a an the and or to for of is in on with can how what my i me are do about this that".split())


def words(text):
    return set(re.findall(r"[a-z0-9_]+", text.lower())) - STOP


def local_vector(text):
    values = [0.] * VECTOR_SIZE
    for word in words(text):
        index = int(hashlib.sha256(word.encode()).hexdigest()[:8], 16) % VECTOR_SIZE
        values[index] += 1
    norm = math.sqrt(sum(x*x for x in values)) or 1
    return [x/norm for x in values]


def client():
    return AsyncOpenAI(timeout=10, max_retries=0)


async def embed(texts):
    if MODE == "mock":
        return [local_vector(t) for t in texts]
    async with client() as api:
        result = await api.embeddings.create(model=EMBED, input=texts, dimensions=VECTOR_SIZE)
    return [x.embedding for x in result.data]


def documents():
    with (KB / "policies.psv").open(encoding="utf-8") as f:
        return [{**row, "version": "1.0", "effective": "2026-06-01", "section": "Support policy"}
                for row in csv.DictReader(f, delimiter="|")]


class Knowledge:
    def __init__(self):
        url = os.getenv("QDRANT_URL")
        self.store = AsyncQdrantClient(url=url, api_key=os.getenv("QDRANT_API_KEY") or None, timeout=5) if url else AsyncQdrantClient(":memory:")

    async def index(self, force=False):
        exists = await self.store.collection_exists(COLLECTION)
        if exists and not force and (await self.store.count(COLLECTION, exact=True)).count == len(documents()):
            return
        rows = documents()
        vectors = await embed([f'{r["title"]} {r["keywords"]} {r["clause"]}' for r in rows])
        if exists and force:
            await self.store.delete_collection(COLLECTION)
            exists = False
        if not exists:
            await self.store.create_collection(COLLECTION, vectors_config=models.VectorParams(
                size=VECTOR_SIZE, distance=models.Distance.COSINE))
        await self.store.upsert(COLLECTION, wait=True, points=[
            models.PointStruct(id=str(uuid5(NAMESPACE_URL, r["id"])), vector=v, payload=r)
            for r, v in zip(rows, vectors)
        ])

    async def search(self, query, tier=None, policy_ids=None):
        vector, = await embed([query])
        filters = [
            models.FieldCondition(key="tier", match=models.MatchAny(any=["all", tier] if tier else ["all"])),
            models.FieldCondition(key="version", match=models.MatchValue(value="1.0")),
        ]
        if policy_ids:
            filters.append(models.FieldCondition(key="id", match=models.MatchAny(any=sorted(policy_ids))))
        response = await self.store.query_points(COLLECTION, query=vector, limit=6,
            query_filter=models.Filter(must=filters))
        result = []
        for point in response.points:
            row = point.payload
            overlap = sorted(words(query) & words(row["keywords"] + " " + row["title"]))
            if row["effective"] <= date.today().isoformat():
                result.append({**row, "score": round(point.score, 4), "overlap": overlap})
        return result


def verify(rows, threshold=None):
    threshold = threshold if threshold is not None else float(os.getenv(
        "RAG_THRESHOLD", ".25" if MODE == "openai" else ".15"))
    return [r for r in rows if r["score"] >= threshold and len(r["overlap"]) >= 1][:3]


if __name__ == "__main__":
    import asyncio
    asyncio.run(Knowledge().index(force=True))
