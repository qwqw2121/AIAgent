import os, re, sqlite3, time
import pandas as pd

conn = sqlite3.connect("file:storage/news.db?mode=ro", uri=True)
df = pd.read_sql_query("SELECT * FROM news", conn)
conn.close()

os.makedirs("eval/exports", exist_ok=True)
stamp = time.strftime("%Y%m%d_%H%M%S")

# 1. CSV：内容完整，Excel 双击不乱码
df.to_csv(f"eval/exports/news_{stamp}.csv", index=False, encoding="utf-8-sig")

# 2. Excel：去掉非法控制字符，单元格上限 32767 字符，超长文本截断
bad = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
xdf = df.copy()
for col in xdf.select_dtypes("object"):
    xdf[col] = xdf[col].str.replace(bad, "", regex=True).str.slice(0, 32000)
xdf.to_excel(f"eval/exports/news_{stamp}.xlsx", index=False)  # 需要 pip install openpyxl

print(len(df), "行", len(df.columns), "列:", list(df.columns))