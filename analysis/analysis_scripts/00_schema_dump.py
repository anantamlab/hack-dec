"""Dump schema, row counts, and column null/distinct stats for every sqlite DB. Read-only."""
import sqlite3, glob, os, sys, json
D = sys.argv[1] if len(sys.argv) > 1 else "dataset"
out = {}
for p in sorted(glob.glob(os.path.join(D, "*.sqlite"))):
    con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
    name = os.path.basename(p)
    print(f"\n=== {name} ({os.path.getsize(p)} bytes)")
    for (t, sql) in con.execute("select name, sql from sqlite_master where type in ('table','view') order by name"):
        n = con.execute(f'select count(*) from "{t}"').fetchone()[0]
        print(f"-- {t}: {n} rows\n{sql}")
        cols = [r[1] for r in con.execute(f'pragma table_info("{t}")')]
        stats = {}
        for c in cols:
            nn, nd = con.execute(f'select sum("{c}" is null), count(distinct "{c}") from "{t}"').fetchone()
            stats[c] = (nn, nd)
        print("   cols (nulls, distinct):", {c: v for c, v in stats.items()})
    for (t, sql) in con.execute("select name, sql from sqlite_master where type in ('index','trigger')"):
        print("   idx/trg:", sql)
