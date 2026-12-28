"""Verify the fixed formal2 sample against the actual executable and runner."""
from run import sha, EXE, BENCH, MODEL, FIXTURE, CASES
from statistics import median
import json

rows = [json.loads(line) for line in (BENCH/"evidence.jsonl").read_text().splitlines()]
rows = [r for r in rows if r["phase"] == "formal2"]
assert len(rows)==18 and len({r["id"] for r in rows})==18
assert {(r["case"],r["repeat"]) for r in rows} == {(k,i) for k in CASES for i in (1,2,3)}
for key,path in [("exe",EXE),("runner",BENCH/"run.py"),("pi",BENCH/"pi.mjs"),("casefile",BENCH/"cases.py")]:
    assert {r[key] for r in rows} == {sha(path)}, key
    print(key,sha(path))
paired=[]
for r in rows:
    assert r["model"]==MODEL and r["fixture"]==FIXTURE
    assert [t["agent"] for t in r["runs"]]==(["pi","h"] if (list(CASES).index(r["case"])+r["repeat"])%2 else ["h","pi"])
    for t in r["runs"]:
        assert t["code"]==0 and t["budget"]==4096 and t["seconds"]<=180
        assert 1<=len(t["turns"])<=16 and sum(t["turns"])==t["tokens"] and min(t["turns"])>0
        ok=t["test_exit"]==0 and not t["missing"] and t["extra_files"]==0
        assert t["status"]==("pass" if ok else "fail")
    if all(t["status"]=="pass" for t in r["runs"]): paired.append({t["agent"]:t for t in r["runs"]})
counts=[sum(t["status"]=="pass" for r in rows for t in r["runs"] if t["agent"]==k) for k in ("h","pi")]
print("passes (h, pi)", counts,"paired",len(paired))
assert counts[0]>=max(counts[1],.8*len(rows))
for key in ("seconds","tokens"):
    h,p=[median(row[k][key] for row in paired) for k in ("h","pi")]
    print(key,h,p,"reduction %.2f%%"%(100*(1-h/p)),"wins",sum(row["h"][key]<row["pi"][key] for row in paired))
    assert h<=p
print("PASS")
