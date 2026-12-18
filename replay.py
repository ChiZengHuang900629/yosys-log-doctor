"""Run only the built-in, synthetic designs. No user data or commands are accepted."""
from pathlib import Path
import hashlib
import json
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
LOCAL = ROOT / ".local"
RELEASES = {
    "0.40": ("0.40.0.0.post707", "b65a895d909c742a898f4a0a935b2daf197b79eeb2a46d42ea0bc4f8dededfbe"),
    "0.53": ("0.53.0.0.post912", "681017e3d2fe8db2b5d5845233866ce19eca93d35dbcd5d3a0d0a8c23fcd9413"),
}
READ = "read_verilog design.v"
HIER = READ + "; hierarchy -check -top top"
CHECK = HIER + "; proc; check -assert"
OK = "module top(input a, output y); assign y = a; endmodule"
FLAG = "-force-detailed-loop-check"
# name -> broken design, script, control design, control script
FIXTURES = {
    "top": (OK, READ+"; hierarchy -top chip", OK, HIER),
    "port": ("module leaf(input a); endmodule module top(input a); leaf u(.b(a)); endmodule",
             HIER, "module leaf(input a); endmodule module top(input a); leaf u(.a(a)); endmodule", HIER),
    "implicit": ("module top(input a); assign typo = a; endmodule", "read_verilog -noautowire design.v", OK, "read_verilog -noautowire design.v"),
    "file": (OK, "read_verilog absent.v", OK, READ),
    "missing": ("module top(input a); child u(.a(a)); endmodule", HIER,
                "module child(input a); endmodule module top(input a); child u(.a(a)); endmodule", HIER),
    "undriven": ("module top(input a,output y); wire lost; assign y=lost & a; endmodule", CHECK,
                 "module top(input a,output y); wire lost = a; assign y=lost & a; endmodule", CHECK),
    "drivers": ("module top(input a,b,output y); assign y=a&b; assign y=a|b; endmodule", CHECK,
                "module top(input a,b,output y); assign y=a&b; endmodule", CHECK),
    "loop": ("module top(input a,output y); wire t; assign t=~y; assign y=a&t; endmodule", CHECK,
             "module top(input a,output y); wire t; assign t=~a; assign y=a&t; endmodule", CHECK),
    "syntax": ("module top(input a,output y); assign y = ; endmodule", READ, OK, READ),
    "duplicate": (OK + "\n" + OK, READ, OK, READ),
    "latch": ("module top(input a,en, output logic y); always_comb if (en) y=a; endmodule",
              "read_verilog -sv design.v; proc",
              "module top(input a,en, output logic y); always_comb begin y=0; if (en) y=a; end endmodule",
              "read_verilog -sv design.v; proc"),
    "param": ("module leaf #(parameter W=1) (); endmodule module top; leaf #(.K(2)) u(); endmodule",
              HIER, "module leaf #(parameter W=1) (); endmodule module top; leaf #(.W(2)) u(); endmodule", HIER),
    "select": (OK, READ+"; select -assert-count 2 m:top", OK, READ+"; select -assert-count 2 top"),
    "option": (OK, HIER+"; check "+FLAG, OK, HIER+"; check"),
}
HELP = ["check", "hierarchy", "read_verilog", "proc_dlatch", "select", "proc", "scc", "synth"]


def execute(ver, jobs):
    tag, expected = RELEASES[ver]
    wheel = LOCAL / f"yowasp_yosys-{tag}-py3-none-any.whl"
    if hashlib.sha256(wheel.read_bytes()).hexdigest() != expected:
        raise ValueError("YoWASP checksum mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        here = Path(tmp)
        with zipfile.ZipFile(wheel) as z:
            (here / "yosys.wasm").write_bytes(z.read("yowasp_yosys/yosys.wasm"))
        (here / "jobs.json").write_text(json.dumps(jobs), encoding="utf8")
        subprocess.run(["node", "--no-warnings", str(ROOT/"wasi.mjs"), "yosys.wasm"],
                       cwd=tmp, check=True, timeout=90)
        return json.loads((here/"results.json").read_text(encoding="utf8"))


def replay():
    logs, help_text = {}, {}
    jobs = [dict(rtl=pair[i], script=pair[i+1]) for pair in FIXTURES.values() for i in (0, 2)]
    jobs += [dict(rtl="", script="")] + [dict(rtl="", script="help "+cmd) for cmd in HELP]
    for ver in RELEASES:
        batch = execute(ver, jobs)
        version = batch[-len(HELP)-1]["output"].strip()
        assert version.startswith("Yosys "+ver), version
        for i, name in enumerate(FIXTURES):
            run, control = batch[2*i:2*i+2]
            lines = run["output"].splitlines()
            start = next((j for j, line in enumerate(lines) if line.strip().startswith("Yosys "+ver)), None)
            if start is None:
                lines.insert(0, version)  # Unflushed header on early exit, use yosys -V
                start = 0
            log = "\n".join(s.rstrip() for s in lines[start:] if not
                            s.startswith(("End of script.", "Time spent:", "Warnings:"))).strip()
            logs[ver+"/"+name] = dict(log=log, exit=run["code"], control_exit=control["code"])
            print(ver, name, run["code"], control["code"],
                  " | ".join(s for s in lines if "ERROR:" in s or "Warning:" in s)[:240])
            if control["code"]:
                print(control["output"][-480:])
        for cmd, result in zip(HELP, batch[-len(HELP):]):
            s = result["output"].split(" --\n", 1)[-1].split("End of script.")[0].strip()
            if result["code"] or "No such command" in s:
                raise RuntimeError(cmd)
            help_text[ver+"/"+cmd] = s
    return logs, help_text


if __name__ == "__main__":
    logs, docs = replay()
    for name, data in [("logs", logs), ("help", docs)]:
        (LOCAL/(name+".json")).write_text(json.dumps(data, indent=2), encoding="utf8")
