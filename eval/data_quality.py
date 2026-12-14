"""
数据质量检查（只读）: python eval/data_quality.py [storage/news.db]
"""
import sqlite3
import sys
import time

DB = sys.argv[1] if len(sys.argv) > 1 else "storage/news.db"
conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)


def q(sql, *args):
    return conn.execute(sql, args).fetchall()


def columns(table):
    return {r[1] for r in q(f'PRAGMA table_info("{table}")')}


tables = [r[0] for r in q("SELECT name FROM sqlite_master WHERE type='table'")]
table = next((t for t in tables if {"published_ts", "llm_category"} <= columns(t)), None)
if not table:
    sys.exit(f"没找到资讯主表，现有表: {tables}")

cols, now = columns(table), int(time.time())
total = q(f'SELECT COUNT(*) FROM "{table}"')[0][0]
print(f"主表 {table}: {total} 条")

latest = q(f'SELECT MAX(published_ts) FROM "{table}" WHERE published_ts <= ?', now)[0][0]
if latest:
    print(f"新鲜度: 最新一条发布于 {(now - latest) / 3600:.1f} 小时前")
future = q(f'SELECT COUNT(*) FROM "{table}" WHERE published_ts > ?', now + 3600)[0][0]
print(f"发布时间在未来: {future} 条")

print("\n最近 7 天每日条数（北京时间）:")
for day, n in q(f'''SELECT date(published_ts + 28800, 'unixepoch') d, COUNT(*) FROM "{table}"
                    WHERE published_ts BETWEEN ? AND ? GROUP BY d ORDER BY d''', now - 7 * 86400, now):
    print(f"  {day}: {n}")

if "status" in cols:
    print("\n状态分布（全量）:")
    for status, n in q(f'SELECT status, COUNT(*) FROM "{table}" GROUP BY status ORDER BY 2 DESC'):
        print(f"  {status}: {n} ({n / total:.1%})")

print("\n字段缺失率（全量，含尚未分析和重复的记录）:")
for col in ["title", "url", "published_ts", "summary", "llm_category", "importance"]:
    if col in cols:
        n = q(f'SELECT COUNT(*) FROM "{table}" WHERE "{col}" IS NULL OR "{col}" = \'\'')[0][0]
        print(f"  {col}: {n / max(total, 1):.1%}")

dup = q(f'''SELECT COALESCE(SUM(c - 1), 0) FROM
            (SELECT COUNT(*) c FROM "{table}" GROUP BY lower(trim(title)) HAVING c > 1)''')[0][0]
print(f"\n标题完全相同的多余记录: {dup}")