#!/usr/bin/env python3
"""Score a test CSV through the REAL app on a phone or emulator (debug build), one message at a time.

    flutter build apk --debug && adb install -r build/app/outputs/flutter-apk/app-debug.apk
    adb shell monkey -p com.hackasol.scamshield 1        # keep the app open while it runs
    python3 scripts/device_eval.py data/eval/everyday.csv --out /tmp/everyday_device.jsonl

Each row goes through DebugClassifyReceiver (src/debug) -> TextApi.classify, i.e. rules + whichever model the app has
loaded + fusion, exactly as a shared message would. Prints false alarms on SAFE rows and scams the app let through.
No external deps; needs `adb` on PATH or ANDROID_HOME set.
"""

from __future__ import annotations

import argparse
import base64
import collections
import csv
import json
import os
import shutil
import subprocess
import sys
import time

PKG = "com.hackasol.scamshield"
TAG = "ScamShield/Eval"


def adb() -> str:
    for c in (shutil.which("adb"), os.path.join(os.environ.get("ANDROID_HOME", os.path.expanduser("~/Android/Sdk")), "platform-tools", "adb")):
        if c and os.path.exists(c):
            return c
    sys.exit("adb not found")


def send(a: str, rid: str, text: str, source: str) -> None:
    b64 = base64.b64encode(text.encode("utf-8")).decode()
    subprocess.run([a, "shell", "am", "broadcast", "-n", f"{PKG}/.DebugClassifyReceiver",
                    "-a", f"{PKG}.DEBUG_CLASSIFY", "--es", "id", rid, "--es", "b64", b64, "--es", "source", source],
                   check=True, capture_output=True)


def wait_result(a: str, rid: str, timeout: float) -> dict | None:
    end = time.time() + timeout
    while time.time() < end:
        out = subprocess.run([a, "logcat", "-d", "-s", f"{TAG}:*", "-v", "raw"], capture_output=True, text=True).stdout
        for line in reversed(out.splitlines()):
            line = line.strip()
            if line.startswith("{") and f'"id":"{rid}"' in line:
                return json.loads(line)
        time.sleep(0.3)
    return None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv")
    ap.add_argument("--out")
    ap.add_argument("--source", default="PASTE")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--timeout", type=float, default=240.0, help="seconds per message (first one waits for the model load)")
    args = ap.parse_args()

    a = adb()
    rows = list(csv.DictReader(open(args.csv, encoding="utf-8")))[: args.limit]
    subprocess.run([a, "logcat", "-c"], check=False)
    run = f"r{int(time.time())}"
    results = []
    for i, r in enumerate(rows):
        rid = f"{run}_{i}"
        send(a, rid, r["text"], args.source)
        res = wait_result(a, rid, args.timeout) or {"id": rid, "error": "timeout"}
        res.update(gold=r["label"], text=r["text"], lang=r.get("lang", ""))
        results.append(res)
        print(f"[{i + 1}/{len(rows)}] {r['label']:10s} -> {res.get('label', res.get('error')):10s} "
              f"{res.get('latencyMs', '-')} ms  {r['text'][:70]}", flush=True)
        if i % 20 == 19:
            subprocess.run([a, "logcat", "-c"], check=False)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            for res in results:
                f.write(json.dumps(res, ensure_ascii=False) + "\n")

    cm = collections.Counter((x["gold"], x.get("label", "ERR")) for x in results)
    safe = [x for x in results if x["gold"] == "SAFE"]
    scam = [x for x in results if x["gold"] == "SCAM"]
    fp = [x for x in safe if x.get("label") in ("SUSPICIOUS", "SCAM")]
    missed = [x for x in scam if x.get("label") not in ("SUSPICIOUS", "SCAM")]
    lat = sorted(x["latencyMs"] for x in results if "latencyMs" in x)
    print("\nconfusion (gold -> app):", dict(cm))
    if safe:
        print(f"false alarms on genuine messages: {len(fp)}/{len(safe)} = {len(fp) / len(safe):.1%}")
    if scam:
        print(f"scams warned: {len(scam) - len(missed)}/{len(scam)} = {1 - len(missed) / len(scam):.1%}")
    if lat:
        print(f"latency ms: median {lat[len(lat) // 2]}, p90 {lat[int(len(lat) * 0.9)]}")
    models = collections.Counter(x.get("model") for x in results)
    print("model(s):", dict(models), " engines:", dict(collections.Counter(x.get("engine") for x in results)))
    for x in fp:
        print("  FALSE ALARM", x.get("label"), "|", x["text"][:100], "|", x.get("reason", ""))
    for x in missed:
        print("  MISSED     ", x.get("label"), "|", x["text"][:100])


if __name__ == "__main__":
    main()
