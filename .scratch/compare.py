import json, os, re, subprocess, sys, time, urllib.request, platform, tempfile, shutil
base, new = sys.argv[1:3]
mode = sys.argv[3] if len(sys.argv) > 3 else "env"
W = platform.system() == "Windows"
root = tempfile.mkdtemp()
def ts(s):
    import datetime
    return datetime.datetime.fromisoformat(s).replace(tzinfo=datetime.timezone.utc).timestamp()
MAIN = {"winter": "2026-01-02T03:04:05", "summer": "2026-07-02T03:04:05",
  "us_spring_before": "2026-03-08T06:59:59", "us_spring_after": "2026-03-08T07:00:00",
  "us_fall_before": "2026-11-01T05:59:59", "us_fall_after": "2026-11-01T06:00:00",
  "y2012": "2012-06-30T23:59:59", "newyear": "2025-01-01T00:00:00", "y2040": "2040-08-01T12:00:00"}
OLD = {"y1901": "1901-01-01T00:00:00", "y1945": "1945-07-01T00:00:00", "y1969frac": "1969-12-31T23:59:58.500",
  "epoch": "1970-01-01T00:00:00", "y1990": "1990-04-15T12:00:00", "y2006apr": "2006-04-02T12:00:00", "y2006mar": "2006-03-20T12:00:00"}
def mk(name, files):
    d = os.path.join(root, name); os.makedirs(d)
    for k, v in files.items():
        p = os.path.join(d, k); open(p, "w").write(k)
        t = ts(v) if isinstance(v, str) else v
        try: os.utime(p, ns=(int(t * 10**9),) * 2)
        except (OSError, OverflowError) as e: print("skip", k, e); os.remove(p)
    return d
mk("main", MAIN); mk("old", OLD)
PORT = [18100]
def serve(binary, env, paths, cwd=None):
    PORT[0] += 1; port = PORT[0]
    e = dict(os.environ); e.pop("TZ", None); e.update(env)
    p = subprocess.Popen([os.path.abspath(binary), "-a", "127.0.0.1", "-p", str(port), "-d", root, "--directory-listing", "true",
        "--directory-listing-format", "auto", "-g", "error"], env=e)
    out = {}
    try:
        for _ in range(100):
            try: urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2); break
            except Exception: time.sleep(0.1)
        for path in paths:
            for acc in ("application/json", "text/html"):
                r = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers={"Accept": acc})
                try: out[(path, acc)] = urllib.request.urlopen(r, timeout=5).read().decode()
                except Exception as x: out[(path, acc)] = f"ERR {x!r}"
    finally:
        p.kill(); p.wait()
    return out
def times(html): return dict(re.findall(r'<a href="([^"?]+)">.*?<td>([^<]*)</td>', html, re.S))
def paths(d): return [f"/{d}/", f"/{d}/?sort=0", f"/{d}/?sort=2", f"/{d}/?sort=3"]
def compare(label, env, dirs=("main", "old"), must=True):
    ok = True
    for d in dirs:
        a, b = serve(base, env, paths(d)), serve(new, env, paths(d))
        assert not any(v.startswith("ERR") for v in {**a, **b}.values()), (a, b)
        same = a == b
        h = times(b[(f"/{d}/", "text/html")])
        assert len(h) == len(os.listdir(os.path.join(root, d))), h
        print(f"{'SAME' if same else 'DIFF'}  {label:42} {d:5} {'winter='+h['winter']+' summer='+h['summer'] if d=='main' else ''}")
        if not same:
            ha = times(a[(f"/{d}/", "text/html")])
            for k in h:
                if ha[k] != h[k]: print(f"        {k}: chrono={ha[k]} jiff={h[k]}")
            if a[(f"/{d}/", "application/json")] != b[(f"/{d}/", "application/json")]: print("        JSON differs")
            ok = False
        if d == "main" and must: seen[label] = h["winter"]
    return ok or not must
seen, good = {}, True
if mode == "system":
    good &= compare(sys.argv[4], {}, ("main",) if W else ("main", "old"))
    if not W: compare("bogus TZ over localtime (info)", {"TZ": "Not/AZone"}, must=False)
    if W: compare(sys.argv[4] + " (old dates, info)", {}, ("old",), must=False)
    print(seen)
    if len(sys.argv) > 5: assert list(seen.values())[0] == sys.argv[5], "unexpected local time"
else:
    zones = ["", "UTC", "Asia/Kolkata", "America/New_York", ":America/New_York", "Europe/London", "Australia/Lord_Howe", "EST5EDT",
             "EST5EDT,M3.2.0,M11.1.0", "<+0330>-3:30", "UTC+3"]
    if not W: zones.append("/usr/share/zoneinfo/Asia/Tokyo")
    for z in zones: good &= compare(f"TZ={z!r}", {"TZ": z}, must=not W)
    if not W:
        assert seen["TZ='Asia/Kolkata'"] == "2026-01-02 08:34:05" and seen["TZ='UTC'"] == "2026-01-02 03:04:05"
    compare("TZ='Not/AZone' (info)", {"TZ": "Not/AZone"}, must=False)
    # extreme mtimes, informational
    d = mk("extreme", {"y9999": 253402300799, "y10000": 253402300800, "y0000": -62167219200 + 86400})
    for n, b in (("chrono", base), ("jiff", new)):
        o = serve(b, {"TZ": "UTC"}, ["/extreme/"])
        print("extreme", n, times(o[("/extreme/", "text/html")]), o[("/extreme/", "application/json")][:400])
shutil.rmtree(root, ignore_errors=True)
print("RESULT", "ok" if good else "MISMATCH"); sys.exit(0 if good else 1)
