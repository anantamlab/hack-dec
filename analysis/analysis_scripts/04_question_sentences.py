"""Sentence-level template mining of request questions. Normalizes digits/ids/dates; counts frequency."""
import sys, os, re, collections; sys.path.insert(0, os.path.dirname(__file__))
from common import *
rows = requests() + requests(True)
def norm(s):
    s = re.sub(r"(delivery|ad|scope|ab-test|arm|outcome-report|secondary-report|video-segment|ad-limit)[_-]\d+", r"<\1>", s)
    s = re.sub(r"\$\d+(\.\d+)?", "$N", s); s = re.sub(r"\d{4}-\d{2}-\d{2}", "<DATE>", s)
    s = re.sub(r"\b(January|February|March|April|May|June|July|August|September|October|November|December) \d+\b", "<MDATE>", s)
    s = re.sub(r"\d+(\.\d+)?", "N", s)
    return s
sent = collections.Counter(); first = {}
for r in rows:
    for t in re.split(r"(?<=[.?!])\s+", r['question'].strip()):
        n = norm(t); sent[n] += 1; first.setdefault(n, r['case_id'])
print("total sentences", sum(sent.values()), "distinct normalized", len(sent))
for n, c in sent.most_common(60): print(c, "|", n[:230])

# --- dump all distinct normalized sentences with counts for later grep
with open(os.path.join(os.path.dirname(__file__), "..", "raw", "question_sentences_all.txt"), "w", encoding="utf-8") as f:
    for n, c in sent.most_common(): f.write(f"{c}\t{first[n]}\t{n}\n")
