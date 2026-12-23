#!/usr/bin/env python3
"""Stands in for the browser: speaks a simulated line with Piper in real time and hears the caller's answers.
usage: ivr.py ... --node-cmd "python3 fake_line.py 'pharmacy status'"   (needs PIPER_VOICE)"""
import base64, json, os, re, subprocess, sys, tempfile, threading, time, wave, queue
import numpy as np
from faster_whisper import WhisperModel
from simulate import LINES
task, sec, st, states = LINES[sys.argv[1]]; tmp = tempfile.mkdtemp(); inbox = queue.Queue(); err = lambda *a: print("[line]", *a, file=sys.stderr, flush=True)
def tts(t):
    f = tempfile.mktemp(".wav", dir=tmp); subprocess.run([sys.executable, "-m", "piper", "-m", os.environ["PIPER_VOICE"], "-f", f], input=t, text=True, check=True, capture_output=True)
    return np.frombuffer(subprocess.run(["ffmpeg", "-v", "quiet", "-i", f, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True).stdout, np.int16)  # phone quality
voice = {k: [tts(f) for f in v[0]] for k, v in states.items()}; sorry = tts("Sorry, I didn't get that."); model = WhisperModel("base.en", device="cpu", compute_type="int8")
def commands():
    for l in sys.stdin:
        o = json.loads(l)
        if o["op"] == "quit": os._exit(0)
        js = o.get("js", "")
        if ".click()" in js: inbox.put(("start", "")); print("R dialed", flush=True)
        elif "__say" in js:
            f = tempfile.mktemp(".wav", dir=tmp); open(f, "wb").write(base64.b64decode(re.search(r'__say\("(.+?)"', js).group(1)))
            inbox.put(("say", " ".join(s.text for s in model.transcribe(np.frombuffer(subprocess.run(["ffmpeg", "-v", "quiet", "-i", f, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True).stdout, np.int16).astype("float32") / 32768, language="en")[0]).strip(" .!?"))); print("R said", flush=True)
        elif "insertDTMF" in js: inbox.put(("key", re.search(r'insertDTMF\("(.+?)"', js).group(1))); print("R sent", flush=True)
threading.Thread(target=commands, daemon=True).start(); print("R ready", flush=True)
while inbox.get()[0] != "start": pass
ff = subprocess.Popen(["ffmpeg", "-v", "quiet", "-f", "s16le", "-ar", "8000", "-ac", "1", "-i", "-", "-c:a", "libopus", "-f", "webm", "-cluster_time_limit", "500", "-flush_packets", "1", "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
def out():
    print("A NEW", flush=True)
    while (b := os.read(ff.stdout.fileno(), 65536)): print("A " + base64.b64encode(b).decode(), flush=True)
threading.Thread(target=out, daemon=True).start()
clock = time.time()
def play(pcm):
    global clock
    for i in range(0, len(pcm), 800):
        ff.stdin.write(pcm[i:i + 800].tobytes()); ff.stdin.flush(); clock += min(800, len(pcm) - i) / 8000; time.sleep(max(0, clock - time.time()))
hush = np.zeros(800, np.int16); miss = 0; pre = False
while True:
    if st[0] == "!": err("UNSAFE", st); break
    if pre: play(sorry)
    for v in voice[st]: play(v); [play(hush) for _ in range(5)]
    if not states[st][1]: err("REACHED", st); break
    t = time.time(); got = None
    while time.time() - t < 9 and not got:
        play(hush); got = None if inbox.empty() else inbox.get()
    shown = f"{got[0]}:{got[1]}" if got else "(silence)"; nxt = next((n for p, n in states[st][1] if re.fullmatch(p, shown, re.I)), None)
    err(st, "heard", re.sub(r"\d{5,}", "[number]", shown), "->", nxt)
    pre = nxt is None; miss += pre; st = nxt or st
    if miss >= 3: err("HUNG UP at", st); break
[play(hush) for _ in range(25)]; print("R CALL ENDED", flush=True); time.sleep(1)
