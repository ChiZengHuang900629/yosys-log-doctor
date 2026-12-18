"""Windows x64 / CPython 3.13 launcher. Only setup and prepare access the internet."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.request import urlopen
import zipfile

from models import EMB, GEN, HASH, LOCAL, check
from replay import RELEASES

ROOT = Path(__file__).resolve().parent
PY = LOCAL/"venv"/"Scripts"/"python.exe"
BUILD = "llama-b13368-bin-win-cpu-x64.zip"
ZIP_SHA = "6ddc1b22f4d41c191097cb1474e6ccc64d76f006c2b178cb04c61e64cddc103f"
SERVER_SHA = "489ac235aecb3e3778bc2d42dec27d9eb06079cffbd9471a3d20dc97dd68fae2"
ARTIFACTS = {
    GEN: ("https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/"+GEN,HASH[GEN]),
    EMB: ("https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF/resolve/main/"+EMB,HASH[EMB]),
    BUILD: ("https://github.com/ggml-org/llama.cpp/releases/download/b13368/"+BUILD,ZIP_SHA),
}


def download(name, url, digest):
    dest = LOCAL/name
    if not dest.exists():
        print("Downloading", name,flush=True)
        temp = dest.with_suffix(dest.suffix+".part")
        with urlopen(url,timeout=120) as remote, temp.open("wb") as out:
            shutil.copyfileobj(remote,out)
        check(temp,digest)
        temp.replace(dest)
    check(dest,digest)
    return dest


def install_models():
    for name, (url,digest) in ARTIFACTS.items():
        download(name,url,digest)
    out = LOCAL/"llama"
    out.mkdir(exist_ok=True)
    with zipfile.ZipFile(LOCAL/BUILD) as z:
        for item in z.infolist():
            filename = Path(item.filename).name
            if filename.lower().endswith(".dll") or filename=="llama-server.exe":
                with z.open(item) as src, (out/filename).open("wb") as dst:
                    shutil.copyfileobj(src,dst)
    check(out/"llama-server.exe",SERVER_SHA)


def install_replay():
    for tag,digest in RELEASES.values():
        name = f"yowasp_yosys-{tag}-py3-none-any.whl"
        if (LOCAL/name).exists():
            check(LOCAL/name,digest)
            continue
        with urlopen(f"https://pypi.org/pypi/yowasp-yosys/{tag}/json",timeout=30) as r:
            row = next(x for x in json.load(r)["urls"] if x["filename"]==name)
        if not row["url"].startswith("https://files.pythonhosted.org/") or row["digests"]["sha256"]!=digest:
            raise ValueError("Unexpected PyPI release metadata")
        download(name,row["url"],digest)


def launch(*args):
    if not PY.is_file():
        raise SystemExit("Run py -3.13 run.py setup first.")
    subprocess.run([str(PY),"-B","-X","utf8",*args],cwd=ROOT,check=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("task",choices=["setup","prepare","serve","ai","evaluate","replay","test"])
    cli.add_argument("--resume",action="store_true",help="Resume an interrupted evaluation")
    args = cli.parse_args()
    LOCAL.mkdir(exist_ok=True)
    if args.task=="setup":
        if os.name!="nt" or sys.version_info[:2]!=(3,13) or sys.maxsize<2**32 or getattr(sys,"_is_gil_enabled",lambda:True)() is False:
            raise SystemExit("Use standard Windows x64 CPython 3.13 (py -3.13).")
        if not PY.exists():
            subprocess.run([sys.executable,"-m","venv",str(LOCAL/"venv")],check=True)
        launch("-m","pip","install","--disable-pip-version-check","--require-hashes","--only-binary=:all:","-r","requirements.txt")
    elif args.task=="prepare":
        install_models()
        install_replay()
        print("Verified both GGUFs, CPU server and two YoWASP archives.")
    elif args.task in ("ai","evaluate"):
        check(LOCAL/"llama"/"llama-server.exe",SERVER_SHA)
        if args.task=="ai":
            launch("api.py","--ai")
        else:
            launch("evaluate.py",*(["--resume"] if args.resume else []))
    elif args.task=="serve":
        launch("api.py")
    elif args.task=="test":
        launch("-m","unittest","-v","test_doctor")
    else:
        launch("replay.py")
        launch("dataset.py")


if __name__=="__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
