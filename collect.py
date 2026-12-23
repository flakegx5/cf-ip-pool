#!/usr/bin/env python3
"""cf-ip-pool 收集器:每小时把各家公开的 Cloudflare 优选 IP 列表汇总成 pool.json,每个 IP 注明出处。

只用 Python 标准库。GitHub Actions 每小时跑一次(.github/workflows/collect.yml),本地也能直接跑:
    python3 collect.py

pool.json 结构(每个 IP 一行,方便看 git diff):
    updated   本次收集时间(UTC)
    window_h  IP 从所有来源消失后,再保留多少小时
    sources   本次每个来源的拉取情况(条数、来源自身的更新时间、是否成功)
    ips       {ip: {"src": [出处...], "first": 首次出现(UTC), "gone": 从所有来源消失的时间,仍在则为 null}}
只收 443 端口的公网 IPv4。
"""
import datetime
import ipaddress
import json
import os
import re
import sys
import time
import urllib.parse as up
import urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "pool.json")
WINDOW_H = 24
TOKEN = os.environ.get("GITHUB_TOKEN")

# ---- 来源 ----
# 汇总库 free-nodes/bestcf(即 bestcf.pages.dev 背后的仓库):原始出处多是各家网页,由它统一抓取;
# 实时站按原作者频率更新,GitHub 仓库是每天一次的快照,两边都拉取并集
AGG_REPO = ("free-nodes", "bestcf", "main")
AGG_SKIP = ("domain/", "WARP/", "CIDR/")
AGG_LIVE = "https://bestcf.tools12345.com"
# 作者自己的 GitHub 仓库原始文件
UPSTREAM_RAW = [
    ("JieChaoCC", "cf-ip-auto", "main", "data/ipapi.txt"),
    ("LancelotRar", "best-cf-ips", "main", "best-cf-ip-scanned-top400.txt"),
    ("ahang39", "router", "main", "all.txt"),
    ("cmliu", "WorkerVless2sub", "main", "addressesapi.txt"),
    ("einsitang", "my-fast-cf-ip", "master", "fastips.txt"),
    ("gshtwy", "CF-DNS-Clone", "main", "wetest-cloudflare-v4.txt"),
    ("meishero", "cf-bestip", "main", "best_ip_dianxin.txt"),
    ("meishero", "cf-bestip", "main", "best_ip_yidong.txt"),
    ("fnxa0524", "best-cf", "main", "best-cf-ipv4.txt"),
    ("cdngogo", "CFIP", "main", "best_ips.txt"),
    ("bigshark1024", "cfip", "main", "best_ips.txt"),
    ("Romaluo", "cf-ip", "main", "IP.txt"),
    ("xianyuyimu", "cfip", "main", "results/ip.txt"),
    ("200111226011qw-debug", "cf-ip-screener", "main", "result/clean-ips.txt"),
    ("burylove-baby", "cf-ips", "main", "asia.txt"),
    ("joname1", "BestCFip", "main", "ipv4.txt"),
    ("hubbylei", "bestcf", "main", "bestcf.txt"),
    ("yuanxiawan", "cfipv4db", "main", "cfip.txt"),
    ("yuanxiawan", "ipscan-pages", "main", "output/ips.txt"),
    ("ymyuuu", "IPDB", "main", "BestCF/bestcfv4.txt"),
    ("love-ztm", "cfip", "main", "ubest_ips.txt"),
    ("svip-s", "cloudflare_ip", "main", "best_ips.txt"),
]
# 作者自己的站点(不在 GitHub 上,或 GitHub 已停更);regions = 只要这些地区(行尾 #地区码)
EXTRA_URLS = [
    {"name": "MJZ 联通", "url": "https://cf.junzhen.qzz.io/best_ips.txt"},
    {"name": "MJZ 电信", "url": "https://cf.junzhen.qzz.io/best_ips_bj.txt"},
    {"name": "CM IP库(港新日韩台澳)", "url": "https://zip.cm.edu.kg/all.txt", "regions": ["HK", "SG", "JP", "KR", "TW", "MO"]},
]

IP_RE = re.compile(r"^\s*(\d{1,3}(?:\.\d{1,3}){3})(?::(\d+))?")


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def http_get(url, timeout=25, gh=False):
    h = {"User-Agent": "cf-ip-pool-collector"}
    if gh and TOKEN:
        h["Authorization"] = "Bearer " + TOKEN
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return r.read()


def gh_api(path):
    return json.loads(http_get("https://api.github.com" + path, 20, gh=True))


def fetch_raw(owner, repo, branch, path):
    for url in (f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}",
                f"https://cdn.jsdelivr.net/gh/{owner}/{repo}@{branch}/{path}"):
        try:
            return http_get(url).decode(errors="ignore")
        except Exception:
            continue
    return None


def ips_443(text):
    for line in (text or "").splitlines():
        m = IP_RE.match(line)
        if not m or (m.group(2) or "443") != "443":
            continue
        try:
            a = ipaddress.IPv4Address(m.group(1))
        except ValueError:
            continue
        if a.is_global:
            yield str(a)


def collect():
    pool, fresh = {}, []   # ip -> set(出处);来源情况
    # 汇总库
    files, err, tries = [], None, 0
    for wait in (0, 2, 5, 15):
        time.sleep(wait); tries += 1
        try:
            c = gh_api(f"/repos/{AGG_REPO[0]}/{AGG_REPO[1]}/commits?per_page=1")[0]
            tree = gh_api(f"/repos/{AGG_REPO[0]}/{AGG_REPO[1]}/git/trees/{AGG_REPO[2]}?recursive=1")["tree"]
            files = [t["path"] for t in tree if t["type"] == "blob" and t["path"].endswith(".txt") and not t["path"].startswith(AGG_SKIP)]
            fresh.append({"source": "free-nodes/bestcf(汇总)", "updated": c["commit"]["committer"]["date"], "files": len(files), "tries": tries})
            err = None
            break
        except Exception as e:
            err = str(e)[:80]
    if err:
        fresh.append({"source": "free-nodes/bestcf(汇总)", "updated": None, "error": err, "files": 0, "tries": tries})
    log(f"汇总库 {len(files)} 个列表")

    def get_one(p):
        texts, live = [], False
        try:
            texts.append(http_get(f"{AGG_LIVE}/{p}", 15).decode(errors="ignore")); live = True
        except Exception:
            pass
        gh = fetch_raw(*AGG_REPO, p)
        if gh:
            texts.append(gh)
        return p, texts, live

    got, todo = {}, list(files)
    for wait in (0, 5, 20):
        if not todo:
            break
        time.sleep(wait)
        with ThreadPoolExecutor(16) as ex:
            for p, texts, live in ex.map(get_one, todo):
                pt, pl = got.get(p, ([], False))
                got[p] = (pt + texts, pl or live)
        todo = [p for p in files if not got.get(p, ([], False))[0] or not got[p][1]]
    live_ok = 0
    for p, (texts, live) in got.items():
        live_ok += live
        for t in texts:
            for ip in ips_443(t):
                pool.setdefault(ip, set()).add("bestcf/" + p.rsplit(".", 1)[0])
    missing = [p for p in files if not got.get(p, ([], False))[0]]
    fresh.append({"source": f"bestcf 实时站 {AGG_LIVE}", "updated": now_iso(), "count": live_ok, "ok": live_ok > 0,
                  "note": f"{live_ok}/{len(files)} 个列表实时拉取成功" + (f";{len(missing)} 个两边都没拉到:" + "、".join(missing) if missing else ""),
                  "missing": missing})

    # 作者 GitHub 原始文件
    def get_up(item):
        owner, repo, branch, path = item
        try:
            c = gh_api(f"/repos/{owner}/{repo}/commits?per_page=1&path={up.quote(path)}")
            upd = c[0]["commit"]["committer"]["date"] if c else None
        except Exception:
            upd = None
        text = fetch_raw(owner, repo, branch, path)
        if text is None:
            time.sleep(5); text = fetch_raw(owner, repo, branch, path)
        return item, upd, text
    with ThreadPoolExecutor(8) as ex:
        for (owner, repo, branch, path), upd, text in ex.map(get_up, UPSTREAM_RAW):
            n = 0
            for ip in ips_443(text):
                pool.setdefault(ip, set()).add(f"{owner}/{repo}"); n += 1
            fresh.append({"source": f"{owner}/{repo}/{path}", "updated": upd, "count": n, "ok": text is not None})

    # 作者站点
    def get_extra(e):
        for wait in (0, 5):
            time.sleep(wait)
            try:
                return e, http_get(e["url"], 30).decode(errors="ignore")
            except Exception:
                pass
        return e, None
    with ThreadPoolExecutor(4) as ex:
        for e, text in ex.map(get_extra, EXTRA_URLS):
            regs, n = set(e.get("regions") or []), 0
            for line in (text or "").splitlines():
                if regs and line.rsplit("#", 1)[-1].strip().upper()[:2] not in regs:
                    continue
                for ip in ips_443(line):
                    pool.setdefault(ip, set()).add(e["name"]); n += 1
            fresh.append({"source": e["name"] + " " + e["url"], "updated": None, "count": n, "ok": text is not None})
    return pool, fresh


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main():
    old = {}
    try:
        with open(OUT) as f:
            old = json.load(f).get("ips", {})
    except Exception:
        pass
    pool, fresh = collect()
    now = now_iso()
    cutoff = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=WINDOW_H)).strftime("%Y-%m-%dT%H:%M:%SZ")
    ips = {}
    for ip, rec in old.items():   # 不在本次来源里的:记下消失时间,超过窗口的删除
        if ip in pool:
            continue
        gone = rec.get("gone") or now
        if gone >= cutoff:
            ips[ip] = {"src": rec.get("src", []), "first": rec.get("first", now), "gone": gone}
    for ip, srcs in pool.items():  # 本次在的:出处取并集
        rec = old.get(ip, {})
        ips[ip] = {"src": sorted(set(rec.get("src", [])) | srcs), "first": rec.get("first", now), "gone": None}
    if not pool:
        log("本次一个 IP 都没拉到,不写文件"); sys.exit(1)
    key = lambda ip: tuple(int(x) for x in ip.split("."))
    lines = [f"  {json.dumps(ip)}: {json.dumps(ips[ip], ensure_ascii=False)}" for ip in sorted(ips, key=key)]
    head = {"updated": now, "window_h": WINDOW_H, "count_now": len(pool), "count_window": len(ips), "sources": fresh}
    with open(OUT + ".tmp", "w") as f:
        f.write(json.dumps(head, ensure_ascii=False, indent=1)[:-2] + ',\n "ips": {\n' + ",\n".join(lines) + "\n }\n}\n")
    json.load(open(OUT + ".tmp"))   # 写出的必须是合法 JSON
    os.replace(OUT + ".tmp", OUT)
    log(f"本次 {len(pool)} 个,含 {WINDOW_H} 小时内消失的共 {len(ips)} 个")


if __name__ == "__main__":
    main()
