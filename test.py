import chromadb

PATH = "storage/vector_db"
client = chromadb.PersistentClient(path=PATH)

for c in client.list_collections():
    col = client.get_collection(c.name)
    print(c.name, "count =", col.count())
    for m in col.get(limit=3, include=["metadatas"])["metadatas"]:
        print({k: (v, type(v).__name__) for k, v in (m or {}).items()})