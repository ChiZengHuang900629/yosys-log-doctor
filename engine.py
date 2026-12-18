"""Versioned diagnostic cards, dense retrieval, BM25 and conservative evidence checks."""
import json
import math
from pathlib import Path
import re
from collections import Counter

ROOT = Path(__file__).resolve().parent
CARDS = json.loads((ROOT/"catalog.js").read_text(encoding="utf8").split("const CATALOG = ")[1].strip()[:-1])
VERSIONS = {"0.40":"0.40", "0.53":"v0.53"}
MODES = ("dense", "hybrid", "version", "guarded")
FLAG = "-force-detailed-loop-check"
PROBLEMS = {
    "no-version":"找不到版本。請在同一環境執行 yosys -V，把結果加到日誌開頭。",
    "conflict":"出現多個版本。請只保留一次執行的版本與日誌。",
    "outside":"這個版本尚未收錄。目前支援正式版 0.40 與 0.53。",
    "unknown":"找不到足夠的診斷線索。請補上原指令、第一個 ERROR 及前後的 Warning。",
    "multi":"有多種診斷線索。請分別貼上每一段失敗記錄。",
    "contradiction":"版本與選項訊息不一致。請核對執行檔路徑與 help check 的輸出。",
    "unverified":"前三筆來源與日誌無法互相印證。請補充原始命令或縮小日誌範圍。",
}
VERSION_RE = re.compile(r"\byosys\s+(?:version\s+)?v?(\d+\.\d+[\w.+-]*)", re.I)
ANSI = re.compile(r"\x1b\[[0-9;]*[a-zA-Z]")
SIGNS = [(c["id"],re.compile(c["match"], re.I)) for c in CARDS if c.get("match")]


def cards():
    for ver, slug in VERSIONS.items():
        for base in CARDS:
            d = dict(base, version=ver, key=ver+"/"+base["id"],
                     url=f"https://yosyshq.readthedocs.io/projects/yosys/en/{slug}/cmd/{base['cmd']}.html")
            if d["id"]=="option" and ver=="0.53":
                d.update(title="0.53 支援詳細迴路檢查", anchor=FLAG,
                         evidence="本版 check 列出 -force-detailed-loop-check，使用可用的詳細連接模型。",
                         steps=["核對執行檔與 help check。","確認選項所在的指令與順序。","在最小設計重現並核對版本。"])
            yield d


DOCS = list(cards())


def inspect(log):
    clean = ANSI.sub("",log)
    versions = sorted(set(VERSION_RE.findall(clean)))
    version = versions[0] if len(versions)==1 else None
    issue = None if version in VERSIONS else ("no-version" if not versions else "conflict" if len(versions)>1 else "outside")
    hits, signals = [], set()
    for n,row in enumerate(clean.splitlines(),1):
        line = row.strip()[:500]
        if not re.search(r"(?:^|[\s:])(?:error|warning|fatal)\s*:|^(?:錯誤|警告)[：:]",line,re.I):
            continue
        hits.append((n,line))
        for k,pat in SIGNS:
            if pat.search(line):
                if k=="option" and not re.search(r"\bcheck\s+-force-detailed-loop-check(?![\w-])",clean,re.I):
                    continue
                if k=="file" and not re.search(r"\.s?v(?:h)?\b|read_verilog",clean,re.I):
                    continue
                signals.add(k)
        if len(hits)>100:
            issue = issue or "multi"
            break
    if not signals:
        issue = issue or "unknown"
    elif len(signals)!=1:
        issue = issue or "multi"
    elif "option" in signals and version!="0.40":
        issue = issue or "contradiction"
    label = next(iter(signals)) if len(signals)==1 else None
    cmd = next((d["cmd"] for d in CARDS if d["id"]==label), None)
    focus = f"Yosys {version} {cmd or ''}\n" + "\n".join(l for _,l in hits[:6])
    if label=="option":
        focus += "\n> check "+FLAG
    return dict(version=version, issue=issue, signal=label, stage=cmd, focus=focus,
                lines=[{"n":n,"text":row} for n,row in hits[:6]])


def tokens(s):
    return re.findall(r"[a-z0-9_]+(?:-[a-z0-9_]+)*|[\u3400-\u9fff]",s.lower())


def description(d):
    return f"Yosys {d['version']} {d['cmd']} {d['title']} {d['terms']} {d['anchor']} {d['evidence']}"


def bounded(log):
    # Keep both the version header and the failure tail. Bound even multi-byte input.
    raw = log.encode("utf8")
    return log if len(raw)<=2900 else (raw[:210].decode("utf8","ignore")+"\n…\n"+raw[-2650:].decode("utf8","ignore"))


class Index:
    def __init__(self, models):
        self.models = models
        self.docs = DOCS
        self.bags = [Counter(tokens(description(d))) for d in self.docs]
        self.avg = sum(b.total() for b in self.bags)/len(self.bags)
        df = Counter(t for bag in self.bags for t in bag)
        self.idf = {t: math.log(1+(len(self.bags)-n+.5)/(n+.5)) for t,n in df.items()}
        self.vectors = [models.vector(description(d)) for d in self.docs]

    def retrieve(self, query, mode, ver):
        q = self.models.vector(query, query=True)
        keep = [i for i,d in enumerate(self.docs) if mode in MODES[:2] or d["version"]==ver]
        terms = sorted(set(tokens(query)))
        def bm(i):
            bag = self.bags[i]
            k = 1.2*(.25+.75*bag.total()/self.avg)
            return sum(self.idf[t]*bag[t]*2.2/(bag[t]+k) for t in terms if bag[t])
        dense = sorted(keep, key=lambda i: -sum(x*y for x,y in zip(q,self.vectors[i])))
        if mode=="dense":
            order = dense
        else:
            scores = Counter()
            for ranking in (dense, sorted(keep,key=bm,reverse=True)):
                for rank,i in enumerate(ranking,1):
                    scores[i] += 1/(60+rank)
            order = sorted(dense,key=lambda i:-scores[i])
        return [self.docs[i] for i in order[:3]]

    def diagnose(self, log, mode="guarded"):
        if mode not in MODES:
            raise ValueError("unknown arm")
        info = inspect(log)
        ver = info["version"]
        if mode in MODES[2:] and ver not in VERSIONS:
            return result(info,None,[])
        if mode=="guarded" and info["issue"]:
            return result(info,None,[])
        query = bounded(info["focus"] if mode=="guarded" else log)
        docs = self.retrieve(query,mode,ver)
        choice = self.models.choose(query,docs)
        chosen = docs[choice] if choice is not None else None
        if chosen and (not chosen.get("steps") or (mode=="guarded" and chosen["id"]!=info["signal"])):
            chosen = None
        return result(info, chosen, docs)


def result(info, chosen, docs):
    return {"version":info["version"],"stage":info["stage"],"lines":info["lines"],
            "reason":None if chosen else PROBLEMS[info["issue"] or "unverified"],
            "answer":chosen, "retrieved":[d["key"] for d in docs]}


def lookup(log):
    info = inspect(log)
    chosen = next((d for d in DOCS if not info["issue"] and d["version"]==info["version"]
                   and d["id"]==info["signal"]),None)
    return result(info, chosen, [chosen] if chosen else [])
