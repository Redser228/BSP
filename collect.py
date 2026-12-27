import json, os, time, hashlib, urllib.request, urllib.error
from itertools import combinations

API = "https://bsproxy.royaleapi.dev/v1"
KEY = os.environ["BS_API_KEY"].strip()
LIMIT = 900          # игроков за один запуск
MAX_AGE = 30 * 86400 # раз в 30 дней статистика начинается заново

def get(path):
    req = urllib.request.Request(API + path, headers={
        "Authorization": "Bearer " + KEY, "User-Agent": "draft-bot"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)

def load(name, default):
    try:
        with open(name, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default

def add(table, key, win, w):
    row = table.setdefault(key, [0, 0])  # [игры, победы]
    row[0] += w
    row[1] += w * int(win)

data = load("data.json", {})
seen = load("seen.json", [])
if time.time() - data.get("since", 0) > MAX_AGE:
    data, seen = {"since": int(time.time()), "maps": {}, "syn": {}, "ctr": {}}, []
known = set(seen)

# старые бои постепенно теряют вес, чтобы мета оставалась свежей
tables = [data["syn"], data["ctr"]] + [m["b"] for m in data["maps"].values()]
for table in tables:
    for row in table.values():
        row[0], row[1] = round(row[0] * 0.99, 2), round(row[1] * 0.99, 2)
for m in data["maps"].values():
    m["games"] = round(m["games"] * 0.99, 2)

# pros.txt: теги киберспортсменов, по одному на строку (необязательно)
pros = []
if os.path.exists("pros.txt"):
    with open("pros.txt", encoding="utf-8") as f:
        pros = ["#" + x.split()[0].lstrip("#").upper() for x in f if x.strip()]
queue = list(dict.fromkeys(pros + [p["tag"] for p in get("/rankings/global/players?limit=200")["items"]]))
queued, done, new = set(queue), 0, 0

while queue and done < LIMIT:
    tag = queue.pop(0)
    done += 1
    try:
        log = get("/players/%23" + tag[1:] + "/battlelog")["items"]
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise SystemExit("Ключ не принят: проверьте ключ и IP")
        continue
    except Exception:
        continue
    for item in log:
        b, m = item.get("battle", {}), item.get("event", {}).get("map")
        teams = b.get("teams")
        if b.get("type") not in ("soloRanked", "teamRanked") or not m or not teams or len(teams) != 2:
            continue
        tags = sorted(p["tag"] for t in teams for p in t)
        for t in tags:  # новые игроки из ranked-боёв
            if t not in queued:
                queued.add(t)
                queue.insert(0, t)
        uid = hashlib.md5((item["battleTime"] + "".join(tags)).encode()).hexdigest()[:12]
        mine = next((i for i, t in enumerate(teams) if any(p["tag"] == tag for p in t)), None)
        if uid in known or mine is None or b.get("result") not in ("victory", "defeat"):
            continue
        known.add(uid)
        seen.append(uid)
        new += 1
        w = 3 if set(tags) & set(pros) else 1  # бои киберспортсменов весят больше
        winner = mine if b["result"] == "victory" else 1 - mine
        names = [[p["brawler"]["name"] for p in t] for t in teams]
        mp = data["maps"].setdefault(m, {"games": 0, "b": {}})
        mp["games"] += 1
        for i in (0, 1):
            won = i == winner
            for n in names[i]:
                add(mp["b"], n, won, w)
                for enemy in names[1 - i]:
                    add(data["ctr"], n + ">" + enemy, won, w)
            for x, y in combinations(sorted(names[i]), 2):
                add(data["syn"], x + "|" + y, won, w)
    time.sleep(0.05)

for name, obj in (("data.json", data), ("seen.json", seen[-150000:])):
    with open(name, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
print("игроков:", done, "новых боёв:", new)
