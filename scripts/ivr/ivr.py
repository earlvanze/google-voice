#!/usr/bin/env python3
"""Navigate a phone menu (IVR) over Google Voice: listen with Whisper, answer by keypad or speech.

usage: ivr.py --number +18005551234 --rules rules.json [--secrets private.json] [--node-cmd "node"] [--dry-run]

rules.json: {"stop": ["authorize"], "rules": [{"match": "regex", "yesno": true, "key": "1"},
             {"match": "...", "say": "make a payment"}, {"match": "...", "secret": "routing", "suffix": "#"}],
             "readback": ["routing"]}
Anything matching "stop" is never answered automatically: write key:1 or say:yes to ./act yourself.
Audio and transcripts live in a private temp directory and are deleted on exit.
"""
import argparse, base64, json, os, re, shlex, shutil, subprocess, sys, tempfile, threading, time

WORDS = dict(zip("zero oh one two three four five six seven eight nine".split(), "00123456789"))
def digits(s): return "".join(WORDS.get(w.lower(), w if w.isdigit() else "") for w in re.findall(r"\d|[a-zA-Z]+", s))
def mask(s):
    if "$" in s: return s
    return re.sub(r"(?i)((\d|\b(zero|oh|one|two|three|four|five|six|seven|eight|nine)\b)[ ,.-]*){4,}", "[number] ", s)

def decide(ctx, quiet, rules, secrets):
    """Return ("stop"|"key"|"say"|"mismatch", value) or None to keep listening. Pure, so it can be tested offline."""
    if quiet < .7 or not ctx.strip(): return None
    if any(re.search(p, ctx, re.I | re.S) for p in rules.get("stop", [])): return ("stop", None)
    ask = re.search(r"yes or no|press (two|2)|say no", ctx, re.I) or quiet > 3
    m = list(re.finditer(r"(?i)number was|that was", ctx))
    if m:
        if not (ask and re.search(r"correct|right", ctx, re.I)): return None
        heard = digits(re.split(r"(?i)is that", ctx[m[-1].end():])[0])
        ok = any(heard == str(secrets.get(n, "")) for n in rules.get("readback", []))
        return ("key", "1") if ok and heard else ("mismatch", len(heard))
    for r in rules["rules"]:
        if re.search(r["match"], ctx, re.I | re.S):
            if r.get("yesno") and not ask: return None
            if "say" in r: return ("say", r["say"])
            return ("key", str(secrets[r["secret"]]) + r.get("suffix", "") if "secret" in r else r["key"])
    return None

def main():
    a = argparse.ArgumentParser(); a.add_argument("--number", required=True); a.add_argument("--rules", required=True)
    a.add_argument("--secrets"); a.add_argument("--node-cmd", default="node"); a.add_argument("--piper-voice", default=os.getenv("PIPER_VOICE"))
    a.add_argument("--authuser", default="0"); a.add_argument("--dry-run", action="store_true"); a = a.parse_args()
    if not re.fullmatch(r"\+\d{8,15}", a.number): sys.exit("number must be E.164, e.g. +18005551234")
    rules = json.load(open(a.rules)); secrets = json.load(open(a.secrets)) if a.secrets else {}
    if a.dry_run: print("would call", a.number, "with", len(rules["rules"]), "rules"); return
    from faster_whisper import WhisperModel
    import numpy as np
    tmp = tempfile.mkdtemp(prefix="gv-ivr-"); js = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cdp-call.js")).read()
    js = js.split("\n", 1)[1]  # drop the shebang for node -e
    p = subprocess.Popen(shlex.split(a.node_cmd) + ["-e", js], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
    st = {"n": 0, "ready": False}
    def reader():
        f = None
        for line in p.stdout:
            k, _, v = line.rstrip("\n").partition(" ")
            if k == "A" and v == "NEW": st["n"] += 1; f = open(f"{tmp}/{st['n']}.webm", "wb")
            elif k == "A" and f: f.write(base64.b64decode(v)); f.flush()
            elif k == "R":
                if v == "ready": st["ready"] = True
                if "ended" in v or v.startswith("no "): print("browser:", v)
        st["closed"] = True
    threading.Thread(target=reader, daemon=True).start()
    def op(**o): p.stdin.write(json.dumps(o) + "\n"); p.stdin.flush()
    def key(d): op(op="eval", js="(()=>{for(const p of window.__pcs||[]){if(p.connectionState==='closed')continue;for(const s of p.getSenders())if(s.dtmf&&s.dtmf.canInsertDTMF){s.dtmf.insertDTMF(" + json.dumps(d) + ",160,90);return 'sent'}}return 'no dtmf'})()")
    cache = {}
    def synth(t):
        if t not in cache:
            out = f"{tmp}/say{len(cache)}.wav"
            subprocess.run([sys.executable, "-m", "piper", "-m", a.piper_voice, "--length-scale", "1.5", "-f", out], input=t + ".", text=True, check=True, capture_output=True)
            cache[t] = base64.b64encode(open(out, "rb").read()).decode()
        return cache[t]
    say = lambda t: op(op="eval", js='window.__say("' + synth(t) + '")')
    try:
        for r in rules["rules"]:
            if "say" in r: synth(r["say"])  # prepared up front: menus wait only a few seconds
        model = WhisperModel("base.en", device="cpu", compute_type="int8")
        while not st["ready"]: time.sleep(.2)
        op(op="nav", url=f"https://voice.google.com/u/{a.authuser}/calls?a=nc,%2B{a.number[1:]}"); time.sleep(8)
        op(op="eval", js="(()=>{const d=[...document.querySelectorAll('[role=dialog],mat-dialog-container')].find(e=>e.innerText.replace(/\\D/g,'').includes(" + json.dumps(a.number[-10:]) + "));if(!d)return 'no dialog';[...d.querySelectorAll('button')].find(b=>b.innerText.trim()==='Call').click();return 'dialed'})()")
        ctx = ""; last = time.time(); done = {}; told = None; start = time.time()
        while not st.get("closed") and time.time() - start < 1200:
            if os.path.exists("act"):
                k, v = open("act").read().strip().split(":", 1); os.remove("act"); (key if k == "key" else say)(v); ctx = ""; told = None
            n = st["n"]; new = False
            if n:
                s = done.get(n, 0)
                raw = subprocess.run(["ffmpeg", "-v", "quiet", "-i", f"{tmp}/{n}.webm", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True).stdout
                x = np.frombuffer(raw, np.int16).astype("float32") / 32768; tot = len(x) / 16000
                if tot - s > 1.2:
                    segs = list(model.transcribe(x[int(s * 16000):], language="en", beam_size=1, vad_filter=True)[0])
                    out = [q for q in segs if q.end < tot - s - .7]
                    for q in out: ctx += " " + q.text.strip(); print(mask(q.text.strip()), flush=True); new = True
                    if out: done[n] = s + out[-1].end
                    elif not segs and tot - s > 6: done[n] = tot - 2
            if new: last = time.time(); told = None
            act = decide(ctx, time.time() - last, rules, secrets)
            if act and act[0] in ("stop", "mismatch"):
                if told != act: print("*** NEEDS YOU:", act[0], flush=True); told = act
            elif act:
                (key if act[0] == "key" else say)(act[1]); print("->", "keys" if act[0] == "key" else "said " + act[1], flush=True); ctx = ""
            ctx = ctx[-900:]; time.sleep(.2)
    finally:
        try: op(op="quit"); p.wait(3)
        except Exception: p.kill()
        shutil.rmtree(tmp, ignore_errors=True)

if __name__ == "__main__": main()
