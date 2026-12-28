"""Frozen paired benchmark v1. Only the starter file is in the model workspace."""
import json, subprocess, tempfile, time, statistics, hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXE = ROOT / "target/release/harness.exe"
CASES = {
    "intervals": (
        "Merge unsorted closed intervals, including touching endpoints. Return sorted tuples. Do not mutate input.",
        "def merge(items):\n    return sorted(items)\n",
        "x=[(8,9),(1,4),(3,5),(5,7),(2,2)]\ny=x.copy()\nassert merge(x)==[(1,7),(8,9)] and x==y\nassert merge([])==[]\nassert merge([(0,0),(-2,0)])==[(-2,0)]",
        "def merge(items):\n    out=[]\n    for a,b in sorted(items):\n        if out and a<=out[-1][1]: out[-1]=(out[-1][0],max(out[-1][1],b))\n        else: out.append((a,b))\n    return out"),
    "csv": (
        "Parse CSV text with a name,score header. Return a dict summing integer scores by exact name. Skip blank or invalid score rows. Support quoted commas.",
        "def totals(text):\n    return {}\n",
        "assert totals('name,score\\n\"Li, S\",4\\nZ,1\\nZ,-3\\nZ,bad\\nM,\\n')=={'Li, S':4,'Z':-2}\nassert totals('name,score\\n')=={}",
        "import csv, io\ndef totals(text):\n    d={}\n    for r in csv.DictReader(io.StringIO(text)):\n        try: n=int(r['score'])\n        except (ValueError,TypeError): continue\n        d[r['name']]=d.get(r['name'],0)+n\n    return d"),
    "chunks": (
        "Yield lists of n items lazily from a one-shot iterable, keeping the final partial chunk. Reject nonpositive n with ValueError on iteration.",
        "def chunks(items,n):\n    yield list(items)\n",
        "it=iter(range(5))\ng=iter(chunks(it,2))\nassert next(g)==[0,1] and next(it)==2\nassert list(chunks(iter(range(3)),2))==[[0,1],[2]]\nassert list(chunks([],1))==[]\nfor n in (0,-1):\n    try: list(chunks([],n))\n    except ValueError: pass\n    else: raise AssertionError",
        "from itertools import islice\ndef chunks(items,n):\n    if n<=0: raise ValueError\n    it=iter(items)\n    while part:=list(islice(it,n)): yield part"),
    "versions": (
        "Stable-sort dotted numeric version strings ascending by integer components. Missing trailing components equal zero. Return original strings.",
        "def versions(values):\n    return sorted(values)\n",
        "assert versions(['2.10','2.2','2.0','2','1.09','1.9'])==['1.09','1.9','2.0','2','2.2','2.10']\nassert versions([])==[]\nassert versions(['0.0','0'])==['0.0','0']",
        "def versions(values):\n    def key(s):\n        p=list(map(int,s.split('.')))\n        while p and not p[-1]: p.pop()\n        return p\n    return sorted(values,key=key)"),
    "cache": (
        "Implement bounded LRU cache. get returns None on miss; hits and overwrites refresh recency. Capacity zero stores nothing.",
        "class Cache:\n    def __init__(self,capacity): self.d={}\n    def get(self,key): return self.d.get(key)\n    def put(self,key,value): self.d[key]=value\n",
        "c=Cache(2)\nc.put(1,0); c.put(2,5); assert c.get(1)==0\nc.put(3,6); assert c.get(2) is None\nc.put(1,7); c.put(4,8); assert c.get(3) is None and c.get(1)==7\nz=Cache(0); z.put(1,2); assert z.get(1) is None",
        "class Cache:\n    def __init__(self,capacity): self.d={}; self.cap=capacity\n    def get(self,key):\n        if key in self.d: self.d[key]=self.d.pop(key); return self.d[key]\n    def put(self,key,value):\n        self.d.pop(key,None); self.d[key]=value\n        if len(self.d)>self.cap: self.d.pop(next(iter(self.d)))"),
    "paths": (
        "Resolve a dot path through nested dictionaries and lists. List indices must be nonnegative decimal numbers. Return default on missing or invalid paths; preserve falsy values. Empty path returns the root.",
        "def lookup(root,path,default=None):\n    return root.get(path,default)\n",
        "x={'a':[{'x':False},None],'0':0}\nassert lookup(x,'a.0.x',1) is False and lookup(x,'a.1',1) is None\nassert lookup(x,'0',1)==0 and lookup(x,'') is x\nfor p in ('a.-1','a.9','a.0.y','a.1.q','a.z'): assert lookup(x,p,42)==42",
        "def lookup(root,path,default=None):\n    if not path: return root\n    for k in path.split('.'):\n        if isinstance(root,dict) and k in root: root=root[k]\n        elif isinstance(root,list) and k.isdecimal() and int(k)<len(root): root=root[int(k)]\n        else: return default\n    return root"),
}

def prompt(case):
    return ("Fix solution.py in the current directory. Preserve its public interface. " + CASES[case][0]
            + " Use only Python 3 standard library. Verify by running a small example. Leave only solution.py, then reply briefly.")

def check(folder, case, diag=None):
    import shlex
    code = "exec(compile(open('solution.py', encoding='utf8').read(),'solution.py','exec'))\n" + CASES[case][2]
    cmd = "python3 -IB -c " + shlex.quote(code)
    proc = subprocess.run([EXE,"--sandbox","readonly","--tool","exec",json.dumps({"command":cmd})],
                          cwd=folder, capture_output=True, timeout=65)
    if proc.returncode: raise RuntimeError("sandbox unavailable: " + proc.stderr.decode(errors="replace")[:160])
    status=proc.stdout.splitlines()[0]
    files=sorted(p.name for p in folder.iterdir())
    if diag is not None:
        diag.update(test_exit=int(status.split(b"=")[1]), extra_files=len(set(files)-{"solution.py"}),
                    missing="solution.py" not in files, pycache="__pycache__" in files)
    return status == b"exit=0" and files == ["solution.py"]

if __name__ == "__main__":
    timings=[]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder=Path(tmp)
        for name, (_,start,_,ref) in CASES.items():
            for source,expected in [(start,False),(ref,True)]:
                (folder/"solution.py").write_text(source,encoding="utf8")
                t=time.monotonic()
                actual=check(folder,name)
                timings.append(time.monotonic()-t)
                if actual!=expected: raise RuntimeError((name,expected,actual))
            print(name,"starter FAIL / reference PASS")
    print("fixture sha256", hashlib.sha256(json.dumps(CASES).encode()).hexdigest())
    print("median checker seconds",round(statistics.median(timings),3))
