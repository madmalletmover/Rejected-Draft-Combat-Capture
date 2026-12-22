"""Rejected Draft combat log capture. Needs the Steam launch option --remote-debugging-port=9222.
Reads the game's in-memory combat recorder; changes no game files."""
import base64, json, os, re, socket, struct, sys, time, urllib.request

PORT = int(os.environ.get("RD_PORT", "9222"))
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
EFFECTS = {"EVENT": "{source} {effect} → {target}", "ATTACK": "Attack", "COUNTER": "Counter", "ABSORB": "Absorb", "ACCURACY": "Accuracy", "ARMOR": "Armor", "ARMORPEN": "Armor Penetration", "ARMORPENETRATION": "Armor Penetration", "BALLOON": "Balloon", "BALLOONHYPNOTIZE": "Balloon Hypnotize", "BANANAPEEL": "Banana Peel", "BANANASLIP": "Banana Slip", "BERSERK": "Berserk", "BLACKFLAME": "Black Flame", "BLEED": "Bleed", "BLEED_RECOIL": "Bleed Recoil", "BLOCK": "Block", "BRITTLE": "Brittle", "BRITTLEGROWTH": "Brittle Growth", "BURN": "Burn", "CLEANSLATE": "Clean Slate", "CRITICALSTRIKE": "Critical Strike", "CURSE": "Curse", "DAMAGEVARIANCE": "Damage Variance", "DISEASESPREAD": "Disease Spread", "DODGE": "Dodge", "ELECTROCUTE": "Electrocute", "ELEMENTALMANIPULATION": "Elemental Manipulation", "ENERGYWAVE": "Energy Wave", "EXACERBATE": "Exacerbate", "EXACERBATESELECTION": "Exacerbate Selection", "EXECUTE": "Execute", "FRAILTY": "Frailty", "FREEZE": "Freeze", "FREEZE__SHATTER_": "Freeze Shatter", "GLANCINGBLOW": "Glancing Blow", "GOLDENLUCK": "Golden Luck", "GRAPPLE": "Grapple", "HASTE": "Haste", "HINDER": "Hinder", "HOTPOTATO": "Hot Potato", "HOTPOTATOPASS": "Hot Potato Pass", "HYPNOTIZE": "Hypnotize", "INSPIRATION": "Inspiration", "INTERCEPT": "Intercept", "IRRADIATE": "Irradiate", "ISOLATION": "Isolation", "LEAP": "Leap", "LIFESTEAL": "Lifesteal", "MULTISTRIKE": "Multi-strike", "OPACITY": "Opacity", "PARALYSIS": "Paralysis", "PARALYSISEXPOSED": "Paralysis Exposure", "PARALYSISGROWTH": "Paralysis Growth", "PARRY": "Parry", "PARRYDMG": "Parry Reflection", "PLAGUE": "Plague", "POISON": "Poison", "PURGE": "Purge", "PURGECURSE": "Purge Curse", "PURGEPLAGUE": "Purge Plague", "PURGESELECTION": "Purge Selection", "REGENERATION": "Regeneration", "REGENTICK": "Regeneration Tick", "REMEDY": "Remedy", "REMEDYSELECTION": "Remedy Selection", "RESONANCE": "Resonance", "RESONANCESELECTION": "Resonance Selection", "SEPPUKU": "Seppuku", "SLOW": "Slow", "STATUSGROWTH": "Status Growth", "STATUSTICK": "Status Tick", "SURREALISM": "Surrealism", "THORNS": "Thorns", "VARNISH": "Varnish", "VARNISHTRIGGERS": "Varnish Triggers", "WOUND": "Wound"}  # the game's English effect names

class WS:
    def __init__(self, url):
        host, port, path = re.match(r"ws://([^:/]+):(\d+)(/.*)", url).groups()
        self.s = socket.create_connection((host, int(port)), timeout=10)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall((f"GET {path} HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\n"
                        f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        self.f = self.s.makefile("rb")
        status = self.f.readline()
        while self.f.readline() not in (b"\r\n", b""): pass
        if b"101" not in status: raise ConnectionError(status.decode().strip())
        self.s.settimeout(60); self.id = 0; self.events = []

    def _send(self, data, op=1):
        n, mask = len(data), os.urandom(4)
        head = bytes([0x80 | op])
        if n < 126: head += bytes([0x80 | n])
        elif n < 65536: head += bytes([0xFE]) + struct.pack(">H", n)
        else: head += bytes([0xFF]) + struct.pack(">Q", n)
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _read(self, n):
        b = self.f.read(n)
        if len(b) < n: raise ConnectionError("game closed")
        return b

    def recv(self):
        out = b""
        while True:
            a, b = self._read(2)
            n = b & 127
            if n == 126: n = struct.unpack(">H", self._read(2))[0]
            elif n == 127: n = struct.unpack(">Q", self._read(8))[0]
            data = self._read(n)
            op = a & 15
            if op == 8: raise ConnectionError("game closed")
            if op == 9: self._send(data, 10); continue
            if op == 10: continue
            out += data
            if a & 0x80: return json.loads(out)

    def call(self, method, **params):
        self.id += 1
        self._send(json.dumps({"id": self.id, "method": method, "params": params}).encode())
        while True:
            m = self.recv()
            if m.get("id") == self.id:
                if "error" in m: raise RuntimeError(f"{method}: {m['error']['message']}")
                return m.get("result", {})
            self.events.append(m)

    def js(self, expr):
        r = self.call("Runtime.evaluate", expression=expr, returnByValue=True)
        if "exceptionDetails" in r: raise RuntimeError(r["exceptionDetails"].get("text", "page error"))
        return r["result"].get("value")

def find_recorder(ws):
    """One-off breakpoints that hand us the game's recorder object, then the debugger is switched off."""
    ws.events = []
    ws.call("Debugger.enable")
    target = None
    for e in list(ws.events):
        p = e.get("params", {})
        if e.get("method") != "Debugger.scriptParsed" or "data-skill-tree" not in p.get("url", ""): continue
        src = ws.call("Debugger.getScriptSource", scriptId=p["scriptId"])["scriptSource"]
        m = re.search(r"([\w$]+)=\{getCatalogSnapshot:", src)
        if m: target = (p["scriptId"], src, m.group(1)); break
    if not target: raise RuntimeError("could not find the combat recorder (game updated?)")
    sid, src, name = target
    for pat in (r"recordOutcome:[\w$]+=>\{", r"beginEncounter:\([\w$]+,[\w$]+\)=>\{", r"getCatalogSnapshot:\(\)=>"):
        m = re.search(pat, src)
        if not m: continue
        pos = m.end(); line = src.count("\n", 0, pos); col = pos - (src.rfind("\n", 0, pos) + 1)
        ws.call("Debugger.setBreakpoint", location={"scriptId": sid, "lineNumber": line, "columnNumber": col},
                condition=f"(globalThis.__rdRec={name}, false)")
    print("Connected. Start a fight to begin capturing...")
    while not ws.js("!!globalThis.__rdRec"): time.sleep(0.5)
    ws.call("Debugger.disable"); ws.events = []

HOOK = r"""(() => {
  if (globalThis.__rdCap) return true;
  const rec = globalThis.__rdRec, since = Date.now(), fights = new Map(), out = [];
  const num = v => v && typeof v === "object" ? String(v) : v;
  const plain = e => { const c = e.calculation && Object.fromEntries(Object.entries(e.calculation).map(([k,v]) => [k, num(v)]));
    return {...e, v: num(e.v), pv: num(e.pv), nv: num(e.nv), calculation: c}; };
  const take = (s, ended) => {
    if (!s) return;
    const key = s.id + ":" + s.startTime;
    let f = fights.get(key);
    if (!f) fights.set(key, f = {last: 0, done: false});
    if (f.done) return;
    const fresh = s.events.filter(e => e.sequence > f.last);
    if (fresh.length) f.last = fresh[fresh.length - 1].sequence;
    if (ended) f.done = true;
    if (!fresh.length && !ended) return;
    const t = s.totals;
    out.push({key, enemy: s.enemyName, number: s.encounterNumber, start: s.startTime, result: ended ? s.result : null,
      count: s.eventCount, events: fresh.map(plain),
      totals: {de: String(t.damage.e), dp: String(t.damage.p), hp: String(t.healing.p), he: String(t.healing.e)}});
  };
  const sweep = () => {
    for (const h of [...rec.getCatalogSnapshot().history].reverse())
      if (h.endTime >= since || fights.has(h.id + ":" + h.startTime)) take(h, true);
    take(rec.getLiveSnapshot(), false);
  };
  rec.subscribeCatalog(sweep); rec.subscribeLive(sweep);
  globalThis.__rdCap = { drain: () => { sweep(); return out.splice(0); } };
  return true;
})()"""

def amount(v):
    if v is None: return "\u2014"
    try: x = float(v)
    except ValueError: return str(v)
    if abs(x) >= 999.5: x = float(f"{x:.3g}")  # round first, so 999,600 reads 1M, not 1e+03K
    for size, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if size <= abs(x) < size * 1000 or (suf == "T" and abs(x) >= size):
            if abs(x) >= 1e15: return f"{x:.2e}"
            return f"{x / size:.3g}{suf}"
    return f"{x:.2f}".rstrip("0").rstrip(".")

def effect(sub):
    if not sub: return EFFECTS.get("ATTACK", "Attack")
    k = re.sub(r"[^a-zA-Z0-9]", "_", re.sub(r"Chance$", "", sub)).upper()
    return EFFECTS.get(k) or re.sub(r"([a-z])([A-Z])", r"\1 \2", sub)

def describe(e, enemy):
    """The game's log wording, with " | " between the parts it runs together. The simulator removes the bars on import."""
    src = {"p": "You", "e": enemy}.get(e.get("s"), "System")
    tgt = "You" if e.get("tgt") == "p" else enemy
    typ, sub, c, v = e["type"], e.get("sub"), e.get("calculation"), amount(e.get("v"))
    eff = effect(sub)
    variance = typ == "calc" and sub == "DamageVariance" and c and all(c.get(k) is not None for k in ("before", "after", "factor"))
    reduced = typ == "neg" and sub in ("Block", "Armor", "Absorb")
    if typ == "calc":
        text = (f"{amount(c['before'])} \u00d7 Min/Max Dmg Roll: {amount(float(c['factor']) * 100)}% \u2192 {amount(c['after'])}"
                if variance else f"{eff} \u2192 {tgt}")
    elif typ == "dmg": text = f"{tgt} took {v} damage from {eff}."
    elif typ == "heal": text = f"{tgt} restored {v} health with {eff}."
    elif typ == "status":
        if e.get("operation") == "initial": text = f"{tgt} started with {v} stacks of {eff}."
        elif e.get("pv") is not None and e.get("nv") is not None: text = f"{eff}: {amount(e['pv'])} \u2192 {amount(e['nv'])} on {tgt}."
        else: text = f"{eff}: {v} stacks on {tgt}."
        op = {"apply": "Applied", "remove": "Removed", "consume": "Consumed", "grow": "Grew", "convert": "Converted"}.get(e.get("operation"))
        if op: text += " | " + op
    elif typ == "neg":
        if sub in ("Paralysis", "Hinder", "BananaPeel"): text = f"{src} could not attack due to {eff}."
        elif sub == "Leap": text = f"{src} blocked {v} stacks of {effect(e.get('cause'))} with Leap."
        elif reduced: text = eff
        else: text = f"{src} used {eff} against {tgt}."
    elif sub == "EncounterStart": text = "Encounter started."
    elif sub == "EncounterEnd":
        res = str(e.get("cause"))
        text = f"Encounter ended: {'Fled' if res == 'flee' else res.capitalize()}."
    elif sub == "Varnish": text = f"{src} triggered Varnish after lethal damage."
    elif sub == "Hypnotize": text = f"{src} was hypnotized into attacking themself."
    elif sub == "HotPotatoPass": text = f"{src} passed {v} Hot Potato stacks to {tgt}."
    else: text = f"{src} {eff} \u2192 {tgt}"
    if c and not variance:
        before, after = c.get("before"), c.get("after")
        if before is not None:
            text += " | " + amount(before) + (f" \u00d7 {amount(c['factor'])}" if c.get("factor") is not None else "") + f" \u2192 {amount(after)}"
        elif after is not None: text += f" | Value: {amount(after)}"
        if c.get("chance") is not None: text += f" | Chance: {amount(c['chance'])}%"
        if c.get("roll") is not None: text += f" | Roll: {amount(c['roll'])}%"
        if c.get("factor") is not None and before is None: text += f" | \u00d7 {amount(c['factor'])}"
        if c.get("amount") is not None: text += f" | Amount: {amount(c['amount'])}"
        if c.get("outcome"): text += " | " + str(c["outcome"]).capitalize()
    if reduced: text += f" | (-{v})"
    if e.get("cause") and typ != "neg" and sub != "EncounterEnd": text += f" | via {effect(e['cause'])}"
    if e.get("crit"): text += " | Critical"
    return src, text

def write(path, fight):
    lines = [f"{fight['enemy']} #{fight['number']}", f"Events: {fight['count']}"]
    if fight["missed"]: lines.append(f"Missed events: {fight['missed']}")
    t = fight["totals"]
    lines += ["Whole-fight totals", "Damage to enemy", amount(t["de"]), "Damage to you", amount(t["dp"]),
              "Healing restored to you", amount(t["hp"]), "Healing restored to enemy", amount(t["he"])]
    for n in sorted(fight["events"], reverse=True):
        e = fight["events"][n]
        src, text = describe(e, fight["enemy"])
        lines += [str(n), f"{e.get('elapsedMs', 0) / 1000:.2f}s", src, text]
    with open(path, "w", encoding="utf-8") as fh: fh.write("\n".join(lines) + "\n")

def save(chunks, fights):
    for c in chunks:
        f = fights.setdefault(c["key"], {"events": {}, "missed": 0})
        for e in c["events"]: f["events"][e["sequence"]] = e
        f.update({k: c[k] for k in ("enemy", "number", "start", "count", "totals")})
        if not c["result"]: continue
        f["missed"] = f["count"] - len(f["events"])
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(f["start"] / 1000))
        name = re.sub(r"[^\w -]", "", f["enemy"])
        path = os.path.join(OUT, f"{stamp} {name} {c['result']}.txt")
        write(path, f)
        print(f"Saved {os.path.basename(path)}  ({len(f['events'])} of {f['count']} events)")
        del fights[c["key"]]

def session():
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json", timeout=3) as r:
        pages = json.load(r)
    page = next(p for p in pages if p.get("type") == "page" and p.get("title") == "Rejected Draft")
    ws = WS(page["webSocketDebuggerUrl"])
    if not ws.js("!!globalThis.__rdRec"): find_recorder(ws)
    ws.js(HOOK)
    print(f"Capturing. Logs are saved to {OUT}\nLeave this window open. Ctrl+C to stop.")
    fights = {}
    try:
        while True:
            save(ws.js("globalThis.__rdCap.drain()"), fights)
            time.sleep(0.5)
    finally:
        # keep what we have of a fight that was still running
        for f in fights.values():
            f["missed"] = f["count"] - len(f["events"])
            write(os.path.join(OUT, f"{time.strftime('%Y%m%d-%H%M%S')} unfinished.txt"), f)

def main():
    os.makedirs(OUT, exist_ok=True)
    waiting = False
    while True:
        try:
            session()
        except KeyboardInterrupt:
            return
        except (OSError, StopIteration):
            if not waiting: print("Waiting for the game (is the launch option set?)...")
            waiting = True; time.sleep(2); continue
        except RuntimeError as e:
            print("Problem:", e); time.sleep(5)
        waiting = False

if __name__ == "__main__":
    main()
