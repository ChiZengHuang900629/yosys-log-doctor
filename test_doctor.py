import http.client
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
import unittest

import engine
import evaluate

ROOT = Path(__file__).resolve().parent
CASES = json.loads((ROOT/"cases.json").read_text(encoding="utf8"))
BASE = "http://127.0.0.1:8765"


class Evidence(unittest.TestCase):
    def test_cases_and_exact_sources(self):
        self.assertEqual(len(CASES),40)
        self.assertEqual(sum(c["split"]=="test" for c in CASES),30)
        groups = [{c["group"] for c in CASES if c["split"]==s} for s in ("dev","test")]
        self.assertFalse(groups[0]&groups[1])
        for c in CASES:
            answer = engine.lookup(c["log"])["answer"] or {}
            self.assertEqual(c["expected"],answer.get("key"),c["id"])
            if answer:
                self.assertIn("/"+engine.VERSIONS[answer["version"]]+"/cmd/",answer["url"])

    def test_boundaries(self):
        for v in ["0.4","0.530","0.53+2","0.53-dev","0.40.1","0.40\nYosys 0.53"]:
            self.assertFalse(engine.lookup("Yosys "+v+"\nWarning: Wire a has no driver.")["answer"])
        mixed = "Yosys 0.40\nWarning: Wire a has no driver.\nWarning: found logic loop"
        self.assertFalse(engine.lookup(mixed)["answer"])
        self.assertFalse(engine.lookup("Yosys 0.40\nERROR: Unknown option\n> check -other")["answer"])
        self.assertFalse(engine.lookup("Yosys 0.53\nERROR: Unknown option\n> check "+engine.FLAG)["answer"])
        self.assertFalse(engine.lookup("Yosys 0.53\nFound and reported 0 problems.")["answer"])
        self.assertFalse(engine.lookup("Yosys 0.40\nERROR: Found 1 problems in 'check -assert'.")["answer"])

    def test_ansi_and_evidence(self):
        r = engine.lookup("Yosys 0.53\r\n\x1b[31mWarning: Wire a has no driver.\x1b[0m")
        self.assertEqual(r["lines"][0]["n"],2)
        self.assertEqual(r["answer"]["id"],"undriven")
        self.assertNotIn("\x1b",r["lines"][0]["text"])

    def test_ui(self):
        subprocess.run(["node","test_ui.cjs"],cwd=ROOT,check=True)

    @unittest.skipUnless((ROOT/"results.json").is_file(),"No benchmark yet")
    def test_report(self):
        report = json.loads((ROOT/"results.json").read_text())
        self.assertEqual(evaluate.fingerprint(), report["fingerprint"])
        rows = report["rows"]
        self.assertEqual(evaluate.summarize(rows),report["metrics"])
        self.assertEqual(len(rows),120)
        self.assertEqual(len({(r["mode"],r["id"]) for r in rows}),120)
        labels = {c["id"]:c["expected"] for c in CASES if c["split"]=="test"}
        for r in rows:
            self.assertEqual(r["expected"],labels[r["id"]])
            self.assertIn(r["mode"],engine.MODES)
            if r["answer"]:
                self.assertIn(r["answer"],r["top3"])
            if r["mode"] in ("guarded","version") and r["expected"]:
                self.assertTrue(all(k[:4]==r["expected"][:4] for k in r["top3"]))


class Service(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with socket.socket() as test:
            test.bind(("127.0.0.1",8765))
        cls.proc = subprocess.Popen([sys.executable,"-B","api.py"],cwd=ROOT)
        cls.addClassCleanup(cls.close_server)
        for _ in range(50):
            if cls.proc.poll() is not None:
                break
            try:
                if cls.call("GET","/health")[0]==200:
                    return
            except OSError:
                time.sleep(.2)
        raise RuntimeError("local server failed to start")

    @classmethod
    def close_server(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=10)

    @staticmethod
    def call(method,path,body=b"",**headers):
        conn=http.client.HTTPConnection("127.0.0.1",8765,timeout=2)
        try:
            conn.request(method,path,body,headers)
            response=conn.getresponse()
            return response.status,response.read(),response.headers
        finally:
            conn.close()

    def post(self,log,**headers):
        return self.call("POST","/api/diagnose",json.dumps({"log":log}),
                         **{"Content-Type":"application/json",**headers})

    def test_api(self):
        for case in CASES:
            status,data,h=self.post(case["log"],Origin=BASE)
            self.assertEqual(status,200)
            self.assertEqual((json.loads(data)["answer"] or {}).get("key"),case["expected"])
            self.assertEqual(h["Cache-Control"],"no-store")
        self.assertIn(b'connect-src \'self\'',self.call("GET","/")[1])

    def test_privacy(self):
        for path in ("/.env","/.local/logs.json","/api.py","/docs","/openapi.json"):
            self.assertEqual(self.call("GET",path)[0],404)
        self.assertEqual(self.post("x",Origin="https://example.org")[0],403)
        self.assertEqual(self.post("x",Host="example.org:8765")[0],403)
        self.assertEqual(self.post("x",**{"Sec-Fetch-Site":"cross-site"})[0],403)
        self.assertEqual(self.post("x"*20001)[0],422)
        self.assertEqual(self.post("")[0],422)
        self.assertEqual(self.post("x"*135000)[0],413)
        self.assertEqual(self.call("POST","/api/diagnose",b"{}")[0],415)
        marker="secret-fixture-do-not-echo"
        result=self.call("POST","/api/diagnose",marker,**{"Content-Type":"application/json"})
        self.assertEqual(result[0],422)
        self.assertNotIn(marker.encode(),result[1])


if __name__=="__main__":
    unittest.main()
