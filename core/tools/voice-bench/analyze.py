import json, sys, collections, os
W = os.path.expanduser("~/wake-tuning")
def load(n): return json.load(open(f"{W}/res-{n}.json"))
THR = [0.5, 0.4, 0.3, 0.25, 0.2, 0.15]
for name in sys.argv[1:]:
    R = load(name); hit = [r for r in R if r["k"].startswith("hit")]; fl = [r for r in R if r["k"].startswith("false")]
    hrs = sum(r["dur"] for r in fl) / 3600
    print(f"== {name}: {len(hit)} hit trials, {len(fl)} false trials ({hrs:.1f} h audio)")
    print("thr   hit%(all) | loud normal quiet | clean white pink babble reverb | fr-voice en-voice | sus2 hit% | false triggers/h  false(sus2)/h")
    for t in THR:
        def pct(rs, key="max"): return 100 * sum(r[key] >= t for r in rs) / max(len(rs), 1)
        v = lambda f: pct([r for r in hit if f(r)])
        print(f"{t:4.2f}  {pct(hit):5.1f}     | " + " ".join(f"{v(lambda r,x=x: r['vol']==x):5.1f}" for x in ("loud", "normal", "quiet")) + "  | " +
              " ".join(f"{v(lambda r,x=x: r['noise']==x):5.1f}" for x in ("clean", "white15", "pink8", "babble10", "reverb")) + "  | " +
              f"{v(lambda r: 'siwis' in r['k']):5.1f} {v(lambda r: 'siwis' not in r['k']):5.1f} | {pct(hit,'sus2'):5.1f}   | " +
              f"{sum(r['max']>=t for r in fl)/hrs:7.1f}  {sum(r['sus2']>=t for r in fl)/hrs:7.1f}")
