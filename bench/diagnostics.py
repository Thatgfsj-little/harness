from cases import CASES, check, EXE
from pathlib import Path
import json, subprocess, tempfile

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    root=Path(tmp)
    file=root/"solution.py"
    file.write_text(CASES["paths"][3],encoding="utf8")
    command=json.dumps({"command":"python3 -c 'import solution'"})
    subprocess.run([EXE,"--tool","exec",command],cwd=root,check=True)
    print("after import",[p.name for p in root.iterdir()])
    assert check(root,"paths")
    for source,extra,expected in [(1,False,False),(3,True,False),(3,False,True)]:
        file.write_text(CASES["paths"][source],encoding="utf8")
        if extra: (root/"extra").touch()
        diag={}
        assert check(root,"paths",diag)==expected
        assert (diag["test_exit"]==0)==(source==3)
        assert diag["extra_files"]==int(extra)
        print(diag)
        (root/"extra").unlink(missing_ok=True)
