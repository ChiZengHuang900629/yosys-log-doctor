"""Freeze groups before evaluation. No user logs, downloads or inference here."""
from pathlib import Path
import json
import re
from replay import RELEASES, FLAG, FIXTURES, LOCAL

ROOT = Path(__file__).resolve().parent


def build():
    logs = json.loads((LOCAL/"logs.json").read_text(encoding="utf8"))
    docs = json.loads((LOCAL/"help.json").read_text(encoding="utf8"))
    items = json.loads((ROOT/"catalog.js").read_text(encoding="utf8").split("const CATALOG = ")[1].strip()[:-1])
    for ver in RELEASES:
        for card in items:
            assert card["anchor"] in " ".join(docs[ver+"/"+card["cmd"]].split())
        assert (FLAG in docs[ver+"/check"]) == (ver=="0.53")
        for name in FIXTURES:
            log = logs[ver+"/"+name]
            assert log["control_exit"] == 0
            assert log["exit"] == (0 if (ver,name)==("0.53","option") else 1)

    cases = []
    def add(group, log, label=None, ver=None, source="constructed"):
        split = "dev" if group in ("top","port","implicit","file","empty") else "test"
        cases.append(dict(id=f"{split}-{1+sum(x['split']==split for x in cases):02}",
                          split=split, group=group, source=source, log=log,
                          expected=ver+"/"+label if label else None))

    for name in FIXTURES:
        for ver in RELEASES:
            ref = ver+"/"+name
            record = logs[ref]
            add(name, record["log"], name if record["exit"] else None, ver, ref)
    add("empty", "Yosys 0.40\nERROR: synthesis failed")
    add("empty", "Yosys 0.53\n綜合失敗了，該怎麼辦？")
    add("missing","Yosys 0.53\nERROR: 找不到子模組 mac，父層為 alu。","missing","0.53")
    add("undriven","Yosys 0.40\nWarning: 訊號 valid 沒有驅動。\nERROR: Found 1 problems in 'check -assert'.","undriven","0.40")
    add("loop","Yosys 0.53\nWarning: 在 fifo 發現組合邏輯迴路。","loop","0.53")
    add("option","Yosys 0.40\nERROR: Command syntax error: Unknown option or option in arguments.\n> check "+FLAG+"\n>       ^","option","0.40")
    add("no-version","ERROR: Module child referenced in module top is not part of the design.")
    add("no-version","Warning: Wire core.valid is used but has no driver.")
    add("conflict","Yosys 0.40\nYosys 0.53\nWarning: multiple conflicting drivers for bus[0]")
    add("conflict","Yosys 0.53\nERROR: Module cpu not found!\nYosys 0.40")
    add("outside","Yosys 0.49\nWarning: found logic loop in module cache:")
    add("outside","Yosys 0.53\nERROR: ABC failed to open technology library")
    # No parallel translations leak from test to development.
    assert len(cases)==40 and sum(x["split"]=="test" for x in cases)==30
    assert len(set(x["log"] for x in cases))==len(cases)
    return cases


if __name__ == "__main__":
    target = ROOT/"cases.json"
    text = json.dumps(build(), ensure_ascii=False, indent=2)+"\n"
    if target.exists() and target.read_text(encoding="utf8") != text:
        raise SystemExit("Fixture drift. Inspect .local/logs.json before replacing cases.json.")
    target.write_text(text, encoding="utf8")
    print("Verified 40 cases, 28 reruns + 28 controls and document anchors.")
