"""Run one paired task at a time; append evidence even when a service fails."""
from cases import CASES, EXE, ROOT, prompt, check
import hashlib, json, re, subprocess, sys, tempfile, time, uuid
from pathlib import Path

MODEL="deepseek-v4.1-flash"
BENCH=ROOT/"bench"
FIXTURE=hashlib.sha256(json.dumps(CASES).encode()).hexdigest()
assert FIXTURE=="7fa49a65a060bf7c121a79e4bdbe47b26b83651b38317760fc1515499a7b4aae"

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def run(agent, case, folder):
    question=prompt(case)
    (folder/"solution.py").write_text(CASES[case][1],encoding="utf8",newline="\n")
    args=[EXE,question] if agent=="h" else ["node",BENCH/"pi.mjs",question]
    t=time.perf_counter()
    try:
        p=subprocess.run(args,cwd=folder,capture_output=True,timeout=180)
    except subprocess.TimeoutExpired:
        return dict(agent=agent,status="timeout",seconds=180)
    seconds=round(time.perf_counter()-t,3)
    info=dict(agent=agent,seconds=seconds,status="invalid",code=p.returncode)
    if agent=="h":
        err=p.stderr.decode("utf8",errors="replace")
        turns=[int(x) for x in re.findall(r"deepseek-v4\.1-flash \| (\d+) tokens",err)]
        trace=re.findall(r"→ (read|edit|exec)",err)
        if p.returncode and "16 model rounds" not in err:
            info["reason"]="provider" if "OpenCode Go" in err else "runtime"
            return info
    else:
        if p.returncode: return info
        data=json.loads(p.stdout.decode().strip().splitlines()[-1])
        assert data["version"]=="1.12.0"
        if data.get("budgets")!=[4096]*len(data["turns"]): return info
        trace=data["trace"]
        if any(m["model"]!=MODEL or m["stop"] not in ("toolUse","stop","length") for m in data["turns"]):
            info["reason"]="provider";return info
        turns=[m["tokens"] for m in data["turns"]]
    if not 1<=len(turns)<=16 or not all(turns): return info
    passed=check(folder,case,info)
    info["budget"]=4096
    return dict(info,status="pass" if passed else "fail",turns=turns,tokens=sum(turns),trace=trace)

def pair(case, repeat, phase):
    order=("pi","h") if (list(CASES).index(case)+repeat)%2 else ("h","pi")
    record=dict(id=uuid.uuid4().hex,started=int(time.time()),phase=phase,case=case,repeat=repeat,
                model=MODEL,casefile=sha(BENCH/"cases.py"),fixture=FIXTURE,exe=sha(EXE),pi=sha(BENCH/"pi.mjs"),runner=sha(Path(__file__)),runs=[])
    for agent in order:
        with tempfile.TemporaryDirectory(prefix="bench-",ignore_cleanup_errors=True) as tmp:
            item=run(agent,case,Path(tmp))
        record["runs"].append(item)
        print(case,repeat,item,flush=True)
        if item["status"]=="invalid": break
    with (BENCH/"evidence.jsonl").open("a",encoding="utf8") as f:
        print(json.dumps(record,separators=(",",":")),file=f)

if __name__=="__main__":
    pair(sys.argv[1],int(sys.argv[2]),sys.argv[3])
