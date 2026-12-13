"""
Demo mode for MacTidy: made-up sample data, so you can try the interface (or
take screenshots) without scanning a real Mac or touching any files.

Start it with:  python3 mactidy.py --demo
Nothing is read, moved or quit in demo mode.
"""

import math
import time

GB = 1000 ** 3
MB = 1000 ** 2
DAY = 86400
NOW = time.time()
HOME = "/Users/alex"

# Folder tree: a dict is a folder, an int is a file (bytes). A ("folder", size)
# tuple is a folder whose contents aren't listed.
TREE = {
    "Library": {
        "Caches": {
            "com.spotify.client": ("folder", 6.8 * GB),
            "Google": ("folder", 4.1 * GB),
            "com.apple.Music": ("folder", 2.2 * GB),
            "JetBrains": ("folder", 2.1 * GB),
        },
        "Developer": {
            "Xcode": {
                "DerivedData": ("folder", 7.9 * GB),
                "iOS DeviceSupport": ("folder", 3.3 * GB),
            },
            "CoreSimulator": ("folder", 7.2 * GB),
        },
        "Containers": {"com.docker.docker": ("folder", 9.1 * GB), "com.apple.mail": ("folder", 0.7 * GB)},
        "Application Support": {
            "MobileSync": ("folder", 8.4 * GB),
            "Slack": ("folder", 1.9 * GB),
            "Code": ("folder", 1.8 * GB),
        },
        "Mail": ("folder", 2.5 * GB),
    },
    "Movies": {
        "Drone 2025": {
            "Iceland coast 4K.mp4": int(7.4 * GB),
            "Lofoten sunrise.mov": int(6.1 * GB),
            "Fjord flyover raw.mov": int(5.8 * GB),
            "Glacier lagoon.mp4": int(4.9 * GB),
            "Test flight 01.mp4": int(2.6 * GB),
            "Test flight 02.mp4": int(1.8 * GB),
        },
        "Family": {"Wedding full ceremony.mp4": int(5.2 * GB), "Birthday 2024.mov": int(2.9 * GB),
                   "Holiday clips.mp4": int(1.7 * GB)},
        "iMovie Library": ("folder", 2.6 * GB),
    },
    "Pictures": {"Lightroom": ("folder", 16.3 * GB), "Exports": ("folder", 5.8 * GB), "Screenshots": ("folder", 2.2 * GB)},
    "Projects": {
        "ml-experiments": {"datasets": ("folder", 7.6 * GB), "checkpoints": ("folder", 2.2 * GB)},
        "web-app": {"node_modules": ("folder", 4.1 * GB), "build": ("folder", 1.3 * GB), "src": ("folder", 0.8 * GB)},
        "old-portfolio": {"node_modules": ("folder", 2.9 * GB), "assets": ("folder", 0.7 * GB)},
    },
    "Downloads": {
        "Install macOS Sequoia.dmg": int(6.7 * GB),
        "Ubuntu-24.04-desktop-arm64.iso": int(3.1 * GB),
        "Xcode_16.xip": int(3.0 * GB),
        "Final Cut Pro trial.dmg": int(1.2 * GB),
        "Lecture recordings.zip": int(0.9 * GB),
        "Docker.dmg": int(0.6 * GB),
        "Old photos backup.zip": int(0.4 * GB),
        "invoice-2025-03.pdf": int(0.2 * MB),
    },
    "Documents": {"Archive 2019-2022": ("folder", 5.9 * GB), "Work": ("folder", 2.4 * GB), "Taxes": ("folder", 0.4 * GB),
                  "Thesis final.pdf": int(84 * MB)},
    "Music": {"Music": ("folder", 5.7 * GB), "GarageBand": ("folder", 0.4 * GB)},
    ".gradle": ("folder", 3.9 * GB),
    ".npm": ("folder", 2.7 * GB),
    "Desktop": {"Screen Recording 2025-11-02.mov": int(780 * MB), "presentation-v7.key": int(210 * MB)},
}

# Last-opened ages (days) for files, to make the "not opened in…" filter useful.
AGES = {
    "Iceland coast 4K.mp4": 410, "Lofoten sunrise.mov": 395, "Fjord flyover raw.mov": 380,
    "Glacier lagoon.mp4": 240, "Test flight 01.mp4": 520, "Test flight 02.mp4": 520,
    "Wedding full ceremony.mp4": 700, "Birthday 2024.mov": 300, "Holiday clips.mp4": 190,
    "Install macOS Sequoia.dmg": 260, "Ubuntu-24.04-desktop-arm64.iso": 200, "Xcode_16.xip": 150,
    "Final Cut Pro trial.dmg": 330, "Lecture recordings.zip": 600, "Docker.dmg": 40,
    "Old photos backup.zip": 800, "Thesis final.pdf": 900, "Screen Recording 2025-11-02.mov": 35,
    "presentation-v7.key": 3, "invoice-2025-03.pdf": 250,
}

CAT_BY_EXT = {".mp4": "Videos", ".mov": "Videos", ".dmg": "Archives & disk images", ".iso": "Archives & disk images",
              ".xip": "Archives & disk images", ".zip": "Archives & disk images", ".pdf": "Documents",
              ".key": "Documents"}


def _index():
    sizes, children, files = {}, {}, {}

    def walk(path, node):
        total, count = 0, 0
        kids = []
        for name, v in node.items():
            p = path + "/" + name
            if isinstance(v, dict):
                s, c = walk(p, v)
                kids.append(p)
            elif isinstance(v, tuple):
                s, c = int(v[1]), int(v[1] / (3 * MB)) + 1
                sizes[p] = (s, c)
                kids.append(p)
            else:
                files.setdefault(path, []).append((name, v))
                s, c = v, 1
            total += s
            count += c
        sizes[path] = (total, count)
        children[path] = kids
        return total, count

    walk(HOME, TREE)
    return sizes, children, files


SIZES, CHILDREN, FILES = _index()


def _age(name):
    return NOW - AGES.get(name, 20) * DAY


def listing(path):
    path = path.rstrip("/") or HOME
    items = []
    for p in CHILDREN.get(path, []):
        size, count = SIZES[p]
        items.append({"path": p, "name": p.rsplit("/", 1)[1], "type": "folder", "size": size, "files": count,
                      "mtime": NOW - 30 * DAY, "has_children": bool(CHILDREN.get(p))})
    for name, size in FILES.get(path, []):
        items.append({"path": path + "/" + name, "name": name, "type": "file", "size": size,
                      "mtime": _age(name), "atime": _age(name)})
    items.sort(key=lambda x: x["size"], reverse=True)
    small = int(0.3 * GB) if path == HOME else 0
    return {"path": path, "size": SIZES.get(path, (0, 0))[0] + small, "small_folders_bytes": small,
            "items": items, "truncated": 0}


def bigfiles():
    out = []
    for folder, files in FILES.items():
        for name, size in files:
            if size >= 10 * MB:
                ext = name[name.rfind("."):].lower()
                out.append({"path": folder + "/" + name, "name": name, "size": size, "mtime": _age(name),
                            "atime": _age(name), "category": CAT_BY_EXT.get(ext, "Other")})
    out.sort(key=lambda x: x["size"], reverse=True)
    return out


CACHE_DIRS = {"Library/Caches": "Library/Caches", "Library/Developer/Xcode/DerivedData": "Library/Developer/Xcode/DerivedData",
              ".gradle": ".gradle/caches", ".npm": ".npm/_cacache"}
_clean = {"state": "idle"}


def insights():
    def s(rel):
        return SIZES[HOME + "/" + rel][0]
    found = [
        {"path": HOME + "/Library/Caches", "label": "App caches", "tip": "Usually safe to clear; apps rebuild them.", "size": s("Library/Caches")},
        {"path": HOME + "/Movies", "label": "Movies folder", "tip": "Videos are the easiest win to move to a drive.", "size": s("Movies")},
        {"path": HOME + "/Library/Containers/com.docker.docker", "label": "Docker disk image", "tip": "Prune with: docker system prune", "size": s("Library/Containers/com.docker.docker")},
        {"path": HOME + "/Library/Application Support/MobileSync", "label": "iPhone/iPad backups", "tip": "Manage in Finder > your device > Manage Backups.", "size": s("Library/Application Support/MobileSync")},
        {"path": HOME + "/Library/Developer/Xcode/DerivedData", "label": "Xcode build data", "tip": "Safe to delete; Xcode rebuilds it.", "size": s("Library/Developer/Xcode/DerivedData")},
        {"path": HOME + "/Library/Developer/CoreSimulator", "label": "iOS Simulators", "tip": "Remove old ones with: xcrun simctl delete unavailable", "size": s("Library/Developer/CoreSimulator")},
        {"path": "", "label": "node_modules folders (2)", "tip": "Old JS projects: delete node_modules, reinstall with npm install when needed.", "size": s("Projects/web-app/node_modules") + s("Projects/old-portfolio/node_modules")},
        {"path": HOME + "/Downloads", "label": "Downloads folder", "tip": "Old installers and downloads pile up here.", "size": s("Downloads")},
        {"path": HOME + "/.gradle", "label": "Gradle cache", "tip": "Clearing removes ~/.gradle/caches; stop running builds first.", "size": s(".gradle")},
        {"path": HOME + "/.npm", "label": "npm cache", "tip": "Safe to clear; packages download again when needed.", "size": s(".npm")},
        {"path": HOME + "/.Trash", "label": "Trash", "tip": "Empty the Trash to actually free this space.", "size": int(4.6 * GB)},
    ]
    for x in found:  # rows MacTidy offers to clear
        key = {"/Library/Caches": "Library/Caches", "/Library/Developer/Xcode/DerivedData": "Library/Developer/Xcode/DerivedData",
               "/.gradle": ".gradle", "/.npm": ".npm", "/.Trash": ".Trash"}.get(x["path"][len(HOME):])
        if key:
            x.update(clean=key, clean_path=HOME + "/" + CACHE_DIRS.get(key, key), clean_size=x["size"])
    found.sort(key=lambda x: x["size"], reverse=True)
    cats = [("Videos", 58.4), ("Photos & images", 26.1), ("Archives & disk images", 21.7), ("Developer", 17.9),
            ("Other", 44.6), ("Documents", 9.3), ("Music & audio", 6.0)]
    return {"insights": found, "categories": [{"name": n, "size": int(g * GB)} for n, g in cats]}


def scan_status():
    total, count = SIZES[HOME]
    return {"root": HOME, "state": "done", "error": None, "files": 1284310, "bytes": total + int(0.3 * GB), "current": "",
            "denied": 0, "denied_samples": [], "elapsed": 48.2}


def volumes(note_for):
    return [
        {"path": "/", "name": "Macintosh HD (this Mac)", "internal": True, "total": 494 * GB, "used": 472 * GB,
         "free": 22 * GB, "fstype": "apfs", "writable": True, "note": ""},
        {"path": "/Volumes/Backup Drive", "name": "Backup Drive", "internal": False, "total": 2000 * GB,
         "used": 812 * GB, "free": 1188 * GB, "fstype": "exfat", "writable": True, "note": note_for("exfat", True)},
        {"path": "/Volumes/Old Windows Disk", "name": "Old Windows Disk", "internal": False, "total": 500 * GB,
         "used": 210 * GB, "free": 290 * GB, "fstype": "ntfs", "writable": False, "note": note_for("ntfs", False)},
    ]


APPS = [
    # name, GB, cpu%, processes, idle-candidate, mine, bundle
    ("Google Chrome", 4.62, 8.4, 62, False, True, "/Applications/Google Chrome.app"),
    ("Xcode", 2.91, 0.3, 4, True, True, "/Applications/Xcode.app"),
    ("Docker", 1.87, 0.6, 9, True, True, "/Applications/Docker.app"),
    ("Visual Studio Code", 1.41, 11.2, 18, False, True, "/Applications/Visual Studio Code.app"),
    ("Slack", 1.18, 0.4, 7, True, True, "/Applications/Slack.app"),
    ("Photos", 0.84, 0.1, 3, True, True, "/System/Applications/Photos.app"),
    ("Spotify", 0.62, 1.8, 6, False, True, "/Applications/Spotify.app"),
    ("WindowServer", 0.58, 6.1, 1, False, False, None),
    ("zoom.us", 0.54, 0.2, 4, False, True, "/Applications/zoom.us.app"),
    ("Mail", 0.31, 0.1, 2, False, True, "/System/Applications/Mail.app"),
    ("Finder", 0.21, 0.2, 1, False, True, None),
    ("Notes", 0.17, 0.0, 2, False, True, "/System/Applications/Notes.app"),
    ("Terminal", 0.12, 0.4, 1, False, True, "/System/Applications/Utilities/Terminal.app"),
    ("Preview", 0.09, 0.0, 1, False, True, "/System/Applications/Preview.app"),
]


def memory():
    total = 16 * 1024 ** 3
    apps = []
    for i, (name, gb, cpu, count, idle, mine, bundle) in enumerate(APPS):
        system = name in ("WindowServer", "Finder")
        apps.append({"name": name, "bundle": bundle, "mem": int(gb * 1024 ** 3), "cpu": cpu,
                     "pids": list(range(1000 + i * 100, 1000 + i * 100 + count)), "mine": mine, "system": system,
                     "count": count, "is_app": bool(bundle), "can_quit": mine and not system, "suggest": idle})
    history = []
    for k in range(90):
        used = 11.2 + 0.9 * math.sin(k / 9.0) + 0.35 * math.sin(k / 2.3) + k * 0.006
        history.append({"t": NOW - (90 - k) * 5, "used": int(used * 1024 ** 3)})
    shift = int(12.1 * 1024 ** 3) - history[-1]["used"]  # end the chart at the current value
    for point in history:
        point["used"] += shift
    summary = {"total": total, "used": int(12.1 * 1024 ** 3), "app": int(7.4 * 1024 ** 3),
               "wired": int(2.6 * 1024 ** 3), "compressed": int(2.1 * 1024 ** 3), "cached": int(2.9 * 1024 ** 3),
               "free": int(1.0 * 1024 ** 3), "swap_used": int(3.4 * 1024 ** 3), "swap_total": 5 * 1024 ** 3,
               "pressure": "warning"}
    return {"summary": summary, "apps": apps, "time": NOW, "history": history}


def history():
    rows = [
        ("2025-12-10 18:42:07", "Movies/Drone 2024", 31.8 * GB),
        ("2025-12-10 18:40:15", "Downloads/Windows11_ARM.iso", 5.4 * GB),
        ("2025-12-02 09:13:51", "Pictures/Exports/Wedding RAW", 12.6 * GB),
        ("2025-11-21 20:05:33", "Documents/Archive 2016-2018", 4.1 * GB),
        ("2025-11-21 20:03:02", "Movies/Family/Graduation 2023.mp4", 3.7 * GB),
    ]
    out = []
    for when, rel, size in rows:
        out.append({"moved_at": when, "original_path": HOME + "/" + rel,
                    "new_path": "/Volumes/Backup Drive/MacTidy-Offload/" + rel, "bytes": int(size),
                    "original": "trash", "available": True})
    return out


_move = {"state": "idle"}


class Demo:
    def __init__(self, note_for, version):
        self.note_for = note_for
        self.version = version

    def get(self, path, q):
        if path == "/api/info":
            return {"home": HOME, "version": self.version, "user": "alex", "demo": True,
                    "cache_roots": {HOME + "/" + v: k for k, v in CACHE_DIRS.items()}}
        if path == "/api/volumes":
            return volumes(self.note_for)
        if path == "/api/scan/status":
            return scan_status()
        if path == "/api/list":
            return listing(q.get("path") or HOME)
        if path == "/api/bigfiles":
            return bigfiles()
        if path == "/api/insights":
            return insights()
        if path == "/api/memory":
            return memory()
        if path == "/api/move/status":
            return _move
        if path == "/api/history":
            return history()
        if path == "/api/clean/status":
            return _clean
        return None

    def post(self, path, body):
        global _move, _clean
        if path == "/api/clean":
            _clean = {"state": "done", "freed": 0, "skipped": 0, "current": "",
                      "message": "Demo mode: nothing was actually deleted."}
            return {"ok": True}
        if path in ("/api/scan", "/api/scan/cancel", "/api/reveal"):
            return {"ok": True}
        if path == "/api/check":
            return {p: None for p in body.get("paths") or []}
        if path == "/api/move":
            results = [{"src": p, "dst": "/Volumes/Backup Drive/MacTidy-Offload/" + p[len(HOME) + 1:], "ok": True,
                        "msg": "Demo mode: nothing was actually moved."} for p in body.get("paths") or []]
            _move = {"state": "done", "total_bytes": 1, "done_bytes": 1, "current": "", "results": results}
            return {"ok": True}
        if path == "/api/quit":
            return {"ok": True, "message": "Demo mode: %s was not really quit" % body.get("name", "the app")}
        return None
