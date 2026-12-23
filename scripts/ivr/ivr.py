#!/usr/bin/env python3
"""Work through a phone menu (IVR) over Google Voice: listen with Whisper, answer by keypad or speech.

usage: ivr.py --number +18005551234 --task task.json [--secrets private.json] [--dry-run]

See brain.py for the task format. Payment authorization and anything the task does not cover is handed to you:
write key:1, say:yes or secret:NAME to ./act within a few seconds. Audio stays in a private temp directory, deleted on exit.
"""
import argparse, base64, json, os, re, shlex, shutil, signal, subprocess, sys, tempfile, threading, time

from brain import Brain, digits, llm_from_env, mask

def main():
    a = argparse.ArgumentParser(); a.add_argument("--number", required=True); a.add_argument("--task", required=True)
    a.add_argument("--secrets"); a.add_argument("--node-cmd", default="node"); a.add_argument("--piper-voice", default=os.getenv("PIPER_VOICE"))
    a.add_argument("--authuser", default="0"); a.add_argument("--dry-run", action="store_true"); a = a.parse_args()
    if not re.fullmatch(r"\+\d{8,15}", a.number): sys.exit("number must be E.164, e.g. +18005551234")
    task = json.load(open(a.task)); secrets = json.load(open(a.secrets)) if a.secrets else {}
    llm = llm_from_env(); brain = Brain(task, secrets, llm)
    if a.dry_run: print("would call", a.number, "| goal:", task["goal"], "| planner:", "on" if llm else "off, rules only"); return
    if not a.piper_voice: sys.exit("set PIPER_VOICE or --piper-voice to a Piper .onnx voice")
    from faster_whisper import WhisperModel
    import numpy as np
    tmp = tempfile.mkdtemp(prefix="gv-ivr-"); js = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cdp-call.js")).read()
    js = js.split("\n", 1)[1]  # drop the shebang for node -e
    p = subprocess.Popen(shlex.split(a.node_cmd) + ["-e", js], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1, start_new_session=True)
    st = {"n": 0, "ready": False}
    def reader():
        f = None
        for line in p.stdout:
            k, _, v = line.rstrip("\n").partition(" ")
            if k == "A" and v == "NEW": st["n"] += 1; f = open(f"{tmp}/{st['n']}.webm", "wb")
            elif k == "A" and f: f.write(base64.b64decode(v)); f.flush()
            elif k == "R":
                if v == "ready": st["ready"] = True
                if v == "CALL ENDED": st["over"] = True
                elif v.startswith(("no ", "EXC", "ERR")): print("browser:", v[:200])
        st["closed"] = True
    threading.Thread(target=reader, daemon=True).start()
    def op(**o):
        try: p.stdin.write(json.dumps(o) + "\n"); p.stdin.flush()
        except BrokenPipeError: st["closed"] = True
    def key(d): op(op="eval", js="(()=>{for(const p of window.__pcs||[]){if(p.connectionState==='closed')continue;for(const s of p.getSenders())if(s.dtmf&&s.dtmf.canInsertDTMF){s.dtmf.insertDTMF(" + json.dumps(d) + ",160,90);return 'sent'}}return 'no dtmf'})()")
    cache = {}
    def synth(t):
        if t not in cache:
            out = f"{tmp}/say{len(cache)}.wav"
            subprocess.run([sys.executable, "-m", "piper", "-m", a.piper_voice, "--length-scale", "1.5", "-f", out], input=t + ".", text=True, check=True, capture_output=True)
            cache[t] = base64.b64encode(open(out, "rb").read()).decode()
        return cache[t]
    say = lambda t: op(op="eval", js='window.__say("' + synth(t) + '")')
    for s in (signal.SIGTERM, signal.SIGHUP): signal.signal(s, lambda *_: sys.exit(1))  # so finally always runs
    try:
        for t in {"yes", "no"} | {r["say"] for r in task.get("rules", []) if "say" in r}: synth(t)  # menus wait only a few seconds
        vocab = "Automated phone menu. Press 1. ZIP code, account number, routing number, pound key, checking, representative, " + ", ".join(task.get("facts", {}))
        model = WhisperModel("base.en", device="cpu", compute_type="int8")
        while not st["ready"]: time.sleep(.2)
        op(op="nav", url=f"https://voice.google.com/u/{a.authuser}/calls?a=nc,%2B{a.number[1:]}"); time.sleep(8)
        op(op="eval", js="(()=>{const d=[...document.querySelectorAll('[role=dialog],mat-dialog-container')].find(e=>e.innerText.replace(/\\D/g,'').includes(" + json.dumps(a.number[-10:]) + "));if(!d)return 'no dialog';[...d.querySelectorAll('button')].find(b=>b.innerText.trim()==='Call').click();return 'dialed'})()")
        ctx = ""; last = time.time(); done = {}; told = None; rechecked = None; turn = 0; x = None; start = time.time()
        while not st.get("closed") and not st.get("over") and time.time() - start < 1200:
            if os.path.exists("act"):
                k, v = open("act").read().strip().split(":", 1); os.remove("act"); (key(brain.s[v]) if k == "secret" else key(v) if k == "key" else say(v)); brain.remember(ctx, "answered by the user"); ctx = ""; told = None
            n = st["n"]; new = False
            if n:
                s = done.get(n, 0)
                raw = subprocess.run(["ffmpeg", "-v", "quiet", "-i", f"{tmp}/{n}.webm", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True).stdout
                x = np.frombuffer(raw, np.int16).astype("float32") / 32768; tot = len(x) / 16000
                if tot - s > 1.2:
                    segs = list(model.transcribe(x[int(s * 16000):], language="en", beam_size=1, initial_prompt=vocab, vad_filter=True)[0])
                    out = [q for q in segs if q.end < tot - s - .7]
                    for q in out: ctx += " " + q.text.strip(); print(mask(q.text.strip()), flush=True); new = True
                    if out: done[n] = s + out[-1].end
                    elif not segs and tot - s > 6: done[n] = tot - 2
            if new: last = time.time(); told = None
            if ctx and time.time() - last > 45: print("line has been silent for 45 seconds, hanging up"); break
            act = brain.step(ctx, time.time() - last)
            if act and act[0] == "ask" and "read-back" in act[1] and rechecked != ctx:
                rechecked = ctx  # captions split long numbers, so listen to the whole clip again before giving up
                again = " ".join(q.text for q in model.transcribe(x[int(max(0, turn - 1) * 16000):], language="en", beam_size=5, initial_prompt=vocab)[0])
                act = brain.readback(again, True); act = act if act and act != "none" and act[0] == "key" else ("ask", "read-back does not match")
            if act and act[0] == "done": print("*** DONE:", act[1], flush=True); break
            if act and act[0] == "ask":
                if told != ctx: print("*** NEEDS YOU:", act[1], flush=True); told = ctx
            elif act:
                hidden = act[0] == "key" and len(act[1]) > 3
                (key if act[0] == "key" else say)(act[1]); print("->", act[0], "[number]" if hidden else act[1], flush=True)
                brain.remember(ctx, act[0] + ": " + (mask(act[1]) if hidden else act[1])); ctx = ""; turn = done.get(n, 0)
            ctx = ctx[-1200:]; time.sleep(.1)
        print("call ended" if st.get("closed") or st.get("over") else "stopped", flush=True)
    except KeyboardInterrupt: print("stopped by you", flush=True)
    finally:
        op(op="quit")
        try: p.stdin.close()  # the controller also hangs up when its input closes
        except OSError: pass
        try: p.wait(8)
        except subprocess.TimeoutExpired: p.terminate(); print("WARNING: could not confirm the hang-up, check Google Voice", flush=True)
        shutil.rmtree(tmp, ignore_errors=True)

if __name__ == "__main__": main()
