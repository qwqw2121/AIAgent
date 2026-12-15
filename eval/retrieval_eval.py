"""
检索评测（项目根目录运行，直接调检索函数，不经过 Agent）
  python eval/retrieval_eval.py pool   # 生成待标注文件 eval/pool_时间戳.md
  python eval/retrieval_eval.py run    # 按 relevant_ids 计算指标
  RERANK_ENABLED=1 python eval/retrieval_eval.py run   # 对比重排
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from retrieval.hybrid_search import hybrid_search  # noqa: E402
from retrieval.keyword_search import keyword_search  # noqa: E402
from retrieval.query_parser import parse_query  # noqa: E402
from retrieval.vector_search import vector_search  # noqa: E402

CASES = os.path.join(ROOT, "eval", "datasets", "rag_cases.jsonl")
POOL = os.path.join(ROOT, "eval", f"pool_{time.strftime('%Y%m%d_%H%M%S')}.md")
K = 5


def load():
    with open(CASES, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def pool():
    lines = []
    for c in load():
        p = parse_query(c["query"])
        kw = keyword_search(query=p["query"], category=None, limit=10, min_importance=None,
                            start_ts=p["start_ts"], end_ts=p["end_ts"])
        vec = vector_search(query=p["query"], top_k=10,
                            start_ts=p["start_ts"], end_ts=p["end_ts"])
        merged = {}
        for item in kw + vec:
            merged.setdefault(item.get("news_id"), item.get("title"))
        lines.append(f"\n## {c['id']} {c['query']}\n")
        # 按 ID 排序，避免标注时受系统排名影响
        lines += [f"- {nid} | {title}" for nid, title in sorted(merged.items(), key=lambda x: str(x[0]))]
    with open(POOL, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"已生成 {POOL}")


def run():
    rows, details = [], []
    for c in load():
        rel = {str(i) for i in c["relevant_ids"]}
        if not rel:
            continue
        t0 = time.perf_counter()
        results = hybrid_search(c["query"], limit=K)
        cost = time.perf_counter() - t0
        top = [str(r["news_id"]) for r in results]
        hits = len(rel & set(top))
        rr = next((1 / i for i, d in enumerate(top, 1) if d in rel), 0.0)
        rows.append((hits > 0, rr, hits / len(rel), hits / min(len(rel), K), hits / K, cost))
        details.append({
            "id": c["id"], "query": c["query"], "type": c.get("type"),
            "hits": hits, "relevant_total": len(rel), "rr": round(rr, 3),
            "latency": round(cost, 2),
            "top": [{"news_id": r["news_id"], "title": r.get("title"),
                     "time_scope": r.get("time_scope"),
                     "rerank_score": r.get("rerank_score"),
                     "relevant": str(r["news_id"]) in rel} for r in results],
        })
        print(f"{c['id']} hit={hits}/{len(rel)} rr={rr:.2f}  {c['query']}")
    if not rows:
        print("还没有标注 relevant_ids")
        return

    names = ["Hit@5", "MRR@5", "Recall@5", "归一化Recall@5", "Precision@5", "平均耗时(s)"]
    summary = {n: round(sum(col) / len(col), 4) for n, col in zip(names, zip(*rows))}
    rerank = os.getenv("RERANK_ENABLED", "0")
    print(f"\nn={len(rows)}  RERANK_ENABLED={rerank}")
    for n, v in summary.items():
        print(f"{n}: {v:.3f}")

    # 重排是否真的生效：结果里带 rerank_score 才算
    reranked = sum(1 for d in details if any(t["rerank_score"] is not None for t in d["top"]))
    print(f"重排生效: {reranked}/{len(details)}")

    # 按问题类型汇总
    by_type = {}
    for d, row in zip(details, rows):
        by_type.setdefault(d["type"], []).append(row)
    type_summary = {
        t: {"n": len(v),
            "MRR@5": round(sum(x[1] for x in v) / len(v), 3),
            "归一化Recall@5": round(sum(x[3] for x in v) / len(v), 3),
            "Precision@5": round(sum(x[4] for x in v) / len(v), 3)}
        for t, v in by_type.items()}
    print("\n按类型:")
    for t, s in type_summary.items():
        print(f"  {t}: {s}")

    out_dir = os.path.join(ROOT, "eval", "results", "retrieval")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"results_retrieval_{time.strftime('%Y%m%d_%H%M%S')}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "rerank_enabled": rerank,
                   "reranked": reranked, "k": K, "n": len(rows),
                   "summary": summary, "by_type": type_summary, "cases": details},
                  f, ensure_ascii=False, indent=2)
    print(f"结果保存到: {path}")


if __name__ == "__main__":
    {"pool": pool, "run": run}[sys.argv[1] if len(sys.argv) > 1 else "run"]()