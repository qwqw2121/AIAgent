from concurrent.futures import ThreadPoolExecutor

from embedding.embed_news import EMBED_MODEL, MAX_WORKERS, _embed_one
from embedding.vector_store import VectorStore
from storage.db import get_connection

assert EMBED_MODEL == "text-embedding-v4", EMBED_MODEL
store = VectorStore()  # 原来是 VectorStore(collection_name="ai_news_v4")

conn = get_connection(row_factory=True)
rows = conn.execute("""
    SELECT id, title, summary, llm_category, keywords,
           source, category, published, published_ts
    FROM news
    WHERE status IN ('analyzed', 'embedded', 'embed_failed')
      AND is_duplicate = 0
      AND published_ts IS NOT NULL
    ORDER BY id
""").fetchall()
conn.close()

todo = [r for r in rows if not store.exists(r["id"])]  # 中断后可续跑
print("符合条件", len(rows), "待处理", len(todo))

failed = []
with ThreadPoolExecutor(MAX_WORKERS) as ex:
    for i, (row, (news_id, text, emb)) in enumerate(zip(todo, ex.map(_embed_one, todo)), 1):
        if emb is None:
            failed.append(news_id)
            continue
        meta = {k: row[k] or "" for k in ("title", "source", "category", "published")}
        meta["published_at"] = meta["published"]
        meta["published_ts"] = row["published_ts"]
        store.add_news(news_id, emb, text, meta)
        if i % 100 == 0:
            print(f"{i}/{len(todo)}")

print("完成，库内", store.collection.count(), "失败", failed)