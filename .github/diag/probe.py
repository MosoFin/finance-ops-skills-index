"""Read-only: which repositories refuse the Actions token, and what GitHub says when they do."""
import json, os, pathlib, re, subprocess, sys, tempfile, urllib.error, urllib.request
import yaml

TOK = os.environ["GITHUB_TOKEN"]

def get(url, auth):
    r = urllib.request.Request(url, headers={"User-Agent": "finance-ops-skills-index",
                                             "Accept": "application/vnd.github+json"})
    if auth:
        r.add_header("Authorization", f"Bearer {TOK}")
    try:
        with urllib.request.urlopen(r, timeout=30) as h:
            return h.status, h.headers, h.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()

def show(label, url, auth):
    code, h, body = get(url, auth)
    text = body.decode("utf-8", "replace")
    try:
        text = json.loads(text)["message"]
    except Exception:
        text = "(content)" if code == 200 else text[:200]
    text = re.sub(r"\d+\.\d+\.\d+\.\d+", "<runner ip>", " ".join(text.split()))[:330]
    print(f"    {label:<22} HTTP {code} | remaining={h.get('x-ratelimit-remaining')} "
          f"retry-after={h.get('retry-after')} | {text}")
    return code

entries = [yaml.safe_load(f.read_text()) for f in sorted(pathlib.Path("data/sources").glob("*/*.yml"))]
first = {}
for s in entries:
    up = s.get("upstream") or {}
    if "repo" in up:
        first.setdefault(up["repo"], up)

refused = []
for repo, up in first.items():
    ref, path = up.get("ref", "main"), up["path"]
    f = up.get("file", "SKILL.md")
    api = f"https://api.github.com/repos/{repo}/commits?path={path}&sha={ref}&per_page=1"
    raw = f"https://raw.githubusercontent.com/{repo}/{ref}/{path + '/' if path else ''}{f}"
    a, r = get(api, True)[0], get(raw, True)[0]
    print(f"{repo:<48} api {a}  raw {r}  (signed in)")
    if a != 200 or r != 200:
        refused.append((repo, ref, path, api, raw))

print(f"\n{len(first)} repositories, {len(refused)} refused\n")
for repo, ref, path, api, raw in refused:
    print(repo)
    show("api  signed in", api, True)
    show("api  anonymous", api, False)
    show("raw  signed in", raw, True)
    show("raw  anonymous", raw, False)
    show("feed anonymous", f"https://github.com/{repo}/commits/{ref}/{path}.atom", False)
    with tempfile.TemporaryDirectory() as d:
        c = subprocess.run(["git", "clone", "-q", "--bare", "--filter=blob:none", "--single-branch", "--branch", ref,
                            f"https://github.com/{repo}", d + "/r.git"], capture_output=True, text=True)
        out = subprocess.run(["git", "-C", d + "/r.git", "log", "-1", "--format=%H", ref, "--", path or "."],
                             capture_output=True, text=True).stdout.strip() if c.returncode == 0 else c.stderr[-200:]
        print(f"    {'git  anonymous':<22} exit {c.returncode} | {out}")
