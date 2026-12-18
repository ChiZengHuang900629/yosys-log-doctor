"""Run the four fixed arms on Windows CPU. Checkpoint each case outside Git."""
from collections import Counter
import argparse
import ctypes as C
import hashlib
import json
import math
import os
import statistics
import threading
import time

from engine import Index, MODES, ROOT
from models import LOCAL, Models, THREADS

FILES = ["cases.json","catalog.js","engine.py","models.py","evaluate.py"]


def fingerprint():
    return hashlib.sha256(b"\n".join((ROOT/f).read_bytes().replace(b"\r\n", b"\n") for f in FILES)).hexdigest()


def rss(pids):
    # PROCESS_MEMORY_COUNTERS begins with two DWORDs and eight SIZE_Ts.
    k = C.windll.kernel32
    k.OpenProcess.restype = C.c_void_p
    total = 0
    for pid in pids:
        handle = C.c_void_p(k.OpenProcess(0x410, False, pid))
        if not handle.value:
            raise OSError("OpenProcess failed")
        try:
            counters = (C.c_size_t * 9)()
            if not C.windll.psapi.GetProcessMemoryInfo(handle, C.byref(counters), C.sizeof(counters)):
                raise OSError("GetProcessMemoryInfo failed")
            total += counters[2]
        finally:
            k.CloseHandle(handle)
    return round(total/2**20,1)


def summarize(rows):
    vals = {}
    for mode in MODES:
        part = [r for r in rows if r["mode"]==mode]
        yes = [r for r in part if r["expected"]]
        no = [r for r in part if not r["expected"]]
        t = sorted(r["ms"] for r in part)
        vals[mode] = dict(n=len(part), positive=len(yes), negative=len(no),
            hit3=sum(r["expected"] in r["top3"] for r in yes),
            correct=sum(r["answer"]==r["expected"] for r in yes),
            wrong_version=sum(bool(r["answer"]) and r["answer"].split("/")[0]!=r["expected"].split("/")[0] for r in yes),
            covered=sum(bool(r["answer"]) for r in yes),
            abstained=sum(not r["answer"] for r in no),
            p50_ms=round(statistics.median(t),1), p95_ms=t[math.ceil(len(t)*.95)-1],
            positive_p50_ms=round(statistics.median(r["ms"] for r in yes),1))
    return vals


def run(split="test", resume=False):
    cases = [c for c in json.loads((ROOT/"cases.json").read_text(encoding="utf8")) if c["split"]==split]
    signature = fingerprint()
    checkpoint = LOCAL/(split+"-"+signature+".jsonl")
    rows = []
    if resume and checkpoint.exists():
        rows = [json.loads(line) for line in checkpoint.read_text().splitlines() if line]
    seen = {(r["id"],r["mode"]) for r in rows}
    t0 = time.perf_counter()
    with Models() as models:
        pids = [os.getpid(), *models.pids]
        samples = [rss(pids)]
        done = threading.Event()
        def monitor():
            while not done.wait(.1):
                samples.append(rss(pids))
        watcher = threading.Thread(target=monitor, daemon=True)
        watcher.start()
        try:
            idx = Index(models)
            idx.diagnose("Yosys 0.40\nERROR: Module chip not found!")
            warm = round(time.perf_counter()-t0,2)
            print("Ready",warm, "seconds", samples[-1], "MiB",flush=True)
            with checkpoint.open("a" if resume else "w",encoding="utf8") as out:
                for i,c in enumerate(cases):
                    for mode in MODES[i%4:]+MODES[:i%4]:
                        if (c["id"],mode) in seen:
                            continue
                        start = time.perf_counter()
                        result = idx.diagnose(c["log"],mode)
                        elapsed = round(1000*(time.perf_counter()-start),2)
                        key = (result["answer"] or {}).get("key")
                        r = dict(id=c["id"],mode=mode,expected=c["expected"],answer=key,
                                 top3=result["retrieved"],ms=elapsed)
                        rows.append(r)
                        print(json.dumps(r),file=out,flush=True)
                    print(c["id"], len(rows), "of", len(cases)*4, flush=True)
        finally:
            done.set()
            watcher.join()
    assert len(rows)==len(cases)*4==len({(r["id"],r["mode"]) for r in rows})
    report = dict(split=split, fingerprint=signature, threads=THREADS, startup_s=warm,
                  peak_working_set_mib=max(samples), resumed=resume, metrics=summarize(rows), rows=rows)
    dest = ROOT/"results.json" if split=="test" else LOCAL/"dev.json"
    dest.write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    print(json.dumps(report["metrics"],indent=2))


if __name__=="__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--split",choices=["dev","test"],default="test")
    cli.add_argument("--resume",action="store_true")
    args = cli.parse_args()
    run(args.split,args.resume)
