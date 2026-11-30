"""校验批次 SQL 落地结果：列存在 / 类型一致 / 索引存在 / 回填零残差 / 唯一索引无重复。

用法：python3 verify_sql.py <spec.json>
默认校验批次 A/B 的 batch_ab_spec.json。
"""
import json
import subprocess
import sys
from pathlib import Path

ENV = {"PGPASSWORD": "ServBay.dev", "PATH": "/Applications/ServBay/bin:/usr/bin:/bin"}
DB = ["psql", "-h", "127.0.0.1", "-p", "5432", "-U", "cooper", "-d", "cooper", "-At", "-F", "\t", "-c"]
HERE = Path(__file__).resolve().parent
DEFAULT = str(HERE / "batch_c_spec.json")


def q(sql):
    r = subprocess.run(DB + [sql], capture_output=True, text=True, env=ENV)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() + "\nSQL: " + sql)
    return [l.split("\t") for l in r.stdout.splitlines() if l]


spec_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
spec = json.load(open(spec_path))
actual = {}
for t, c, typ in q("select table_name, column_name, data_type from information_schema.columns "
                   "where table_schema='public'"):
    actual.setdefault(t, {})[c] = typ

TYPE_MAP = {"TEXT": "text", "INTEGER": "integer", "BIGINT": "bigint", "BOOLEAN": "boolean",
            "TIMESTAMPTZ": "timestamp with time zone", "DOUBLE PRECISION": "double precision"}

missing_cols, bad_types, gaps = [], [], []
for t, cols in spec["tables"].items():
    exprs = []
    for c in cols:
        col, key, typ = c["column"], c["doc_key"], c["type"]
        if col not in actual.get(t, {}):
            missing_cols.append(f"{t}.{col}")
            continue
        if actual[t][col] != TYPE_MAP[typ]:
            bad_types.append(f"{t}.{col}: want {TYPE_MAP[typ]}, got {actual[t][col]}")
        exprs.append((col, key))
    if exprs:
        sel = ", ".join(
            "count(*) filter (where \"%s\" is not null), "
            "count(*) filter (where doc->>'%s' is not null), "
            "count(*) filter (where \"%s\" is null and doc->>'%s' is not null)"
            % (c, k, c, k) for c, k in exprs)
        vals = q('select %s from public."%s"' % (sel, t))[0]
        for i, (c, k) in enumerate(exprs):
            filled, doc_nonnull, residual = (int(vals[i * 3]), int(vals[i * 3 + 1]),
                                             int(vals[i * 3 + 2]))
            if residual:
                gaps.append(f"{t}.{c} <- doc.{k}: 回填后仍空 {residual}/{doc_nonnull}")
            elif filled != doc_nonnull:
                gaps.append(f"{t}.{c}: 列非空 {filled} != doc 非空 {doc_nonnull}")

idx = {r[0] for r in q("select indexname from pg_indexes where schemaname='public'")}
missing_idx = [i["name"] for i in spec["indexes"] if i["name"] not in idx]

# 唯一索引落在（可能被并发写入的）doc 镜像列上，重复值会让写入 500，必须复核。
dup_uniq = []
for i in spec["indexes"]:
    if not i["unique"] or i["name"] not in idx:
        continue
    col, t = i["columns"][0], i["table"]
    rows = q('select count(*), count(distinct "%s") from public."%s" where "%s" is not null'
             % (col, t, col))[0]
    total, distinct = int(rows[0]), int(rows[1])
    if total != distinct:
        dup_uniq.append(f"{t}.{col}: {total} 行 / {distinct} 个不同值")

print("spec:", spec_path.split("r3-flatten/")[-1])
print("列缺失:", missing_cols or "无")
print("类型不符:", bad_types or "无")
print("索引缺失:", missing_idx or "无")
print("唯一索引重复:", dup_uniq or "无")
print("回填残差:", len(gaps))
for g in gaps:
    print("   ", g)
print("列总数:", sum(len(v) for v in spec["tables"].values()),
      "表数:", len(spec["tables"]), "索引数:", len(spec["indexes"]))
