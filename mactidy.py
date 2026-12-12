#!/usr/bin/env python3
"""
MacTidy: see what is eating your Mac's disk and RAM, and move big files to an
external drive safely.

Zero dependencies: needs only the Python 3 that ships with macOS (3.9+).
Run:  python3 mactidy.py            (opens your browser)
      python3 mactidy.py --no-browser --port 8765

The server listens on 127.0.0.1 only, and every API call needs a random
per-launch token, so other websites can't drive it.
"""

import argparse
import csv
import heapq
import json
import os
import re
import secrets
import shutil
import signal
import stat
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

VERSION = "0.1.0"
HOME = os.path.expanduser("~")
APP_DIR = os.path.join(HOME, ".mactidy")
HISTORY_CSV = os.path.join(APP_DIR, "moves.csv")
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
OFFLOAD_DIR_NAME = "MacTidy-Offload"

# Folders are kept in the browsable tree only if at least this big (keeps RAM low).
KEEP_DIR_MIN = 1 * 1024 * 1024
# Files at least this big are remembered for the "Big files" view.
BIG_FILE_MIN = 10 * 1024 * 1024
BIG_FILE_KEEP = 3000

SKIP_WHEN_ROOT = {"/Volumes", "/System/Volumes", "/dev", "/net", "/home", "/cores"}

CATEGORIES = {
    "Videos": "mp4 mov m4v mkv avi wmv flv webm mpg mpeg 3gp mts m2ts",
    "Photos & images": "jpg jpeg png gif heic heif tif tiff bmp raw cr2 cr3 nef arw dng psd webp svg",
    "Music & audio": "mp3 m4a aac wav flac aiff aif ogg wma alac",
    "Archives & disk images": "zip rar 7z tar gz tgz bz2 xz dmg iso img pkg sparseimage sparsebundle",
    "Documents": "pdf doc docx xls xlsx ppt pptx key pages numbers txt rtf csv md epub",
    "Developer": "jar class o a so dylib pyc whl ipa apk aab xcarchive",
}
EXT_TO_CAT = {}
for _cat, _exts in CATEGORIES.items():
    for _e in _exts.split():
        EXT_TO_CAT["." + _e] = _cat

# Well-known space hogs (relative to home). Shown as "insights" after a scan.
KNOWN_HOGS = [
    ("Library/Caches", "App caches", "Usually safe to clear; apps rebuild them."),
    (".Trash", "Trash", "Empty the Trash to actually free this space."),
    ("Downloads", "Downloads folder", "Old installers and downloads pile up here."),
    ("Library/Developer/Xcode/DerivedData", "Xcode build data", "Safe to delete; Xcode rebuilds it."),
    ("Library/Developer/CoreSimulator", "iOS Simulators", "Remove old ones with: xcrun simctl delete unavailable"),
    ("Library/Developer/Xcode/iOS DeviceSupport", "Xcode device support", "Old iOS versions can be deleted."),
    ("Library/Application Support/MobileSync/Backup", "iPhone/iPad backups", "Manage in Finder > your device > Manage Backups."),
    ("Library/Containers/com.docker.docker", "Docker disk image", "Prune with: docker system prune"),
    ("Library/Group Containers/group.com.apple.CoreSimulator", "Simulator shared data", ""),
    ("Library/Application Support/Google/Chrome", "Chrome profile", "Clear browsing data in Chrome settings."),
    ("Library/Mail", "Mail data", "Large attachments stored locally by Mail."),
    ("Movies", "Movies folder", "Videos are the easiest win to move to a drive."),
    ("Pictures", "Pictures folder", "Photos library can be moved to a drive (Photos > Settings)."),
    (".npm", "npm cache", "Safe to clear; packages download again when needed."),
    (".gradle", "Gradle cache", "Clearing removes ~/.gradle/caches; stop running builds first."),
    (".m2", "Maven repository", "Re-downloaded on demand."),
    ("anaconda3", "Anaconda", "Clean with: conda clean --all"),
    ("/opt/anaconda3", "Anaconda", "Clean with: conda clean --all"),
]

# Hogs MacTidy can clear for you: hog -> folder whose *contents* get deleted.
# Everything here is rebuilt or re-downloaded by the app that made it.
CLEANABLE = {
    "Library/Caches": "Library/Caches",
    "Library/Developer/Xcode/DerivedData": "Library/Developer/Xcode/DerivedData",
    ".npm": ".npm/_cacache",
    ".gradle": ".gradle/caches",
    ".Trash": ".Trash",
}
# Folders where you may delete single items from the Folders tab.
CACHE_ROOTS = [os.path.join(HOME, v) for k, v in CLEANABLE.items() if k != ".Trash"]
# Left alone in ~/Library/Caches: iCloud, sign-in and background-download state.
CACHE_SKIP = {"CloudKit", "com.apple.bird", "com.apple.akd", "com.apple.nsurlsessiond",
              "com.apple.containermanagerd", "com.apple.ap.adprivacyd"}


def human(n):
    n = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1000 or unit == "TB":
            return ("%.0f %s" if unit == "B" else "%.1f %s") % (n, unit)
        n /= 1000.0
    return str(n)


def disk_bytes(st):
    """Bytes actually allocated on disk (handles sparse and cloud-evicted files)."""
    blocks = getattr(st, "st_blocks", None)
    if blocks is None:
        return st.st_size
    return blocks * 512


# --------------------------------------------------------------------------
# Disk scanner
# --------------------------------------------------------------------------

class Scanner:
    def __init__(self):
        self.lock = threading.Lock()
        self.reset(None)

    def reset(self, root):
        self.root = root
        self.state = "idle"  # idle | running | done | cancelled | error
        self.error = None
        self.started = None
        self.finished = None
        self.files_seen = 0
        self.bytes_seen = 0
        self.current = ""
        self.denied = 0
        self.denied_samples = []
        self.dir_size = {}     # path -> bytes (only folders >= KEEP_DIR_MIN, plus root)
        self.dir_files = {}    # path -> number of files inside (recursive)
        self.children = {}     # path -> [child folder paths kept]
        self.small_rest = {}   # path -> bytes of child folders too small to keep
        self.big_files = []    # min-heap of (size, path, mtime, atime)
        self.categories = {}
        self.node_modules = [0, 0]  # bytes, count
        self._seen_inodes = set()
        self._cancel = False

    def start(self, root):
        with self.lock:
            if self.state == "running":
                raise RuntimeError("A scan is already running")
            self.reset(root)
            self.state = "running"
            self.started = time.time()
        t = threading.Thread(target=self._run, daemon=True)
        t.start()

    def cancel(self):
        self._cancel = True

    def _run(self):
        try:
            sys.setrecursionlimit(max(10000, sys.getrecursionlimit()))
            self._walk(self.root, 0, False)
            self.state = "cancelled" if self._cancel else "done"
        except Exception as e:  # pragma: no cover
            self.state = "error"
            self.error = str(e)
        self.finished = time.time()
        self.current = ""

    def _walk(self, path, depth, in_node_modules):
        """Return (bytes, files) for a folder; record it if it's worth browsing."""
        if self._cancel:
            return 0, 0
        total = 0
        nfiles = 0
        kept = []
        small = 0
        self.current = path
        try:
            it = os.scandir(path)
        except (PermissionError, OSError) as e:
            self.denied += 1
            if len(self.denied_samples) < 20:
                self.denied_samples.append(path)
            return 0, 0
        with it:
            for entry in it:
                if self._cancel:
                    break
                try:
                    if entry.is_symlink():
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        full = entry.path
                        if self.root == "/" and full in SKIP_WHEN_ROOT:
                            continue
                        is_nm = in_node_modules or entry.name == "node_modules"
                        size, files = self._walk(full, depth + 1, is_nm)
                        if entry.name == "node_modules" and not in_node_modules:
                            self.node_modules[0] += size
                            self.node_modules[1] += 1
                        total += size
                        nfiles += files
                        if size >= KEEP_DIR_MIN or depth == 0:
                            kept.append(full)
                        else:
                            small += size
                            self._forget(full)
                    else:
                        st = entry.stat(follow_symlinks=False)
                        if st.st_nlink > 1:
                            key = (st.st_dev, st.st_ino)
                            if key in self._seen_inodes:
                                continue
                            self._seen_inodes.add(key)
                        size = disk_bytes(st)
                        total += size
                        nfiles += 1
                        self.files_seen += 1
                        self.bytes_seen += size
                        ext = os.path.splitext(entry.name)[1].lower()
                        cat = EXT_TO_CAT.get(ext, "Other")
                        self.categories[cat] = self.categories.get(cat, 0) + size
                        if size >= BIG_FILE_MIN and not in_node_modules:
                            item = (size, entry.path, st.st_mtime, st.st_atime)
                            if len(self.big_files) < BIG_FILE_KEEP:
                                heapq.heappush(self.big_files, item)
                            elif size > self.big_files[0][0]:
                                heapq.heapreplace(self.big_files, item)
                except (PermissionError, FileNotFoundError, OSError):
                    continue
        self.dir_size[path] = total
        self.dir_files[path] = nfiles
        if kept:
            self.children[path] = kept
        if small:
            self.small_rest[path] = small
        return total, nfiles

    def _forget(self, path):
        """Drop a small folder (and anything under it) from the browsable tree."""
        stack = [path]
        while stack:
            p = stack.pop()
            self.dir_size.pop(p, None)
            self.dir_files.pop(p, None)
            self.small_rest.pop(p, None)
            stack.extend(self.children.pop(p, []))

    def shrink(self, path, freed):
        """Something under the scan was deleted: take its bytes off every parent."""
        with self.lock:
            parent = os.path.dirname(path)
            if not os.path.lexists(path):
                if path in self.children.get(parent, []):
                    self.children[parent].remove(path)
                elif parent in self.small_rest and os.path.isdir(parent):
                    self.small_rest[parent] = max(0, self.small_rest[parent] - freed)
                self._forget(path)
            a = path
            while True:
                if a in self.dir_size:
                    self.dir_size[a] = max(0, self.dir_size[a] - freed)
                if a == self.root or a == os.path.dirname(a):
                    break
                a = os.path.dirname(a)
            self.bytes_seen = max(0, self.bytes_seen - freed)

    def status(self):
        elapsed = (self.finished or time.time()) - self.started if self.started else 0
        return {
            "root": self.root,
            "state": self.state,
            "error": self.error,
            "files": self.files_seen,
            "bytes": self.bytes_seen,
            "current": self.current,
            "denied": self.denied,
            "denied_samples": self.denied_samples[:10],
            "elapsed": round(elapsed, 1),
        }

    def listing(self, path):
        """Children of a folder: sub-folders from the scan + files read fresh."""
        path = os.path.normpath(path)
        items = []
        for child in self.children.get(path, []):
            if not os.path.exists(child):
                continue  # moved/deleted since scan
            try:
                mtime = os.stat(child).st_mtime
            except OSError:
                mtime = 0
            items.append({
                "path": child, "name": os.path.basename(child), "type": "folder",
                "size": self.dir_size.get(child, 0), "files": self.dir_files.get(child, 0),
                "mtime": mtime, "has_children": child in self.children,
            })
        try:
            with os.scandir(path) as it:
                for e in it:
                    try:
                        if e.is_symlink() or e.is_dir(follow_symlinks=False):
                            continue
                        st = e.stat(follow_symlinks=False)
                        items.append({
                            "path": e.path, "name": e.name, "type": "file",
                            "size": disk_bytes(st), "mtime": st.st_mtime, "atime": st.st_atime,
                        })
                    except OSError:
                        continue
        except OSError:
            pass
        items.sort(key=lambda x: x["size"], reverse=True)
        small = self.small_rest.get(path, 0)
        return {
            "path": path,
            "size": self.dir_size.get(path, sum(i["size"] for i in items) + small),
            "small_folders_bytes": small,
            "items": items[:500],
            "truncated": max(0, len(items) - 500),
        }

    def big(self):
        out = []
        for size, path, mtime, atime in sorted(self.big_files, reverse=True):
            if not os.path.exists(path):
                continue
            ext = os.path.splitext(path)[1].lower()
            out.append({"path": path, "name": os.path.basename(path), "size": size,
                        "mtime": mtime, "atime": atime, "category": EXT_TO_CAT.get(ext, "Other")})
        return out

    def insights(self):
        found = []
        seen = set()
        for rel, label, tip in KNOWN_HOGS:
            p = rel if rel.startswith("/") else os.path.join(HOME, rel)
            if p in seen:
                continue
            size = self.dir_size.get(p)
            if size is None and self.root and p.startswith(self.root) and os.path.isdir(p):
                continue  # under the scan but too small to be kept
            if size and size >= 100 * 1024 * 1024:
                seen.add(p)
                item = {"path": p, "label": label, "tip": tip, "size": size}
                target = CLEANABLE.get(rel)
                if target and os.path.isdir(os.path.join(HOME, target)):
                    item["clean"] = rel
                    item["clean_path"] = os.path.join(HOME, target)
                    item["clean_size"] = self.dir_size.get(item["clean_path"], size)
                found.append(item)
        if self.node_modules[0] >= 100 * 1024 * 1024:
            found.append({"path": "", "label": "node_modules folders (%d)" % self.node_modules[1],
                          "tip": "Old JS projects: delete node_modules, reinstall with npm install when needed.",
                          "size": self.node_modules[0]})
        found.sort(key=lambda x: x["size"], reverse=True)
        cats = sorted(({"name": k, "size": v} for k, v in self.categories.items()),
                      key=lambda x: x["size"], reverse=True)
        return {"insights": found, "categories": cats}


SCANNER = Scanner()


# --------------------------------------------------------------------------
# Volumes and moving files to a drive
# --------------------------------------------------------------------------

def volume_note(fstype, writable):
    """Plain-language warning for drives that can't take files."""
    if fstype == "ntfs" and not writable:
        return ("NTFS drive: macOS can read it but cannot write to it. To move files here, "
                "back up its contents and reformat it as exFAT (works on Mac and Windows) "
                "in Disk Utility, or install an NTFS driver.")
    if not writable:
        return "This drive is read-only."
    if fstype in ("msdos", "fat32"):
        return "FAT32 drive: files larger than 4 GB can't be copied. exFAT has no such limit."
    return ""


def volumes():
    mounts = {}
    try:
        out = subprocess.run(["mount"], capture_output=True, text=True, timeout=5).stdout
        for line in out.splitlines():
            m = re.match(r"^(.*?) on (.*?) \((.*)\)$", line)
            if m:
                opts = [o.strip() for o in m.group(3).split(",")]
                mounts[m.group(2)] = {"device": m.group(1), "fstype": opts[0], "options": opts}
    except Exception:
        pass
    vols = []
    # Internal disk first: free space on the user data volume.
    try:
        du = shutil.disk_usage(HOME)
        vols.append({"path": "/", "name": "Macintosh HD (this Mac)", "internal": True,
                     "total": du.total, "used": du.total - du.free, "free": du.free,
                     "fstype": "apfs", "writable": True, "note": ""})
    except OSError:
        pass
    try:
        names = sorted(os.listdir("/Volumes"))
    except OSError:
        names = []
    home_dev = os.stat(HOME).st_dev
    for name in names:
        p = os.path.join("/Volumes", name)
        if not os.path.ismount(p):
            continue
        try:
            if os.stat(p).st_dev == home_dev or os.path.realpath(p) == "/":
                continue  # alias of the boot disk
            du = shutil.disk_usage(p)
        except OSError:
            continue
        info = mounts.get(p, {})
        fstype = info.get("fstype", "?")
        opts = info.get("options", [])
        writable = "read-only" not in opts and os.access(p, os.W_OK)
        note = volume_note(fstype, writable)
        vols.append({"path": p, "name": name, "internal": False, "total": du.total,
                     "used": du.total - du.free, "free": du.free, "fstype": fstype,
                     "writable": writable, "note": note})
    return vols


PROTECTED = [HOME, os.path.join(HOME, "Library")] + [
    os.path.join(HOME, d) for d in ("Desktop", "Documents", "Downloads", "Movies", "Music",
                                    "Pictures", "Public", "Applications")]


def check_movable(path):
    path = os.path.normpath(path)
    if not os.path.isabs(path) or not os.path.lexists(path):
        return "No longer exists"
    if path in PROTECTED:
        return "Move what's inside this folder, not the folder itself"
    if path.startswith(os.path.join(HOME, "Library") + os.sep):
        return "Files inside ~/Library belong to apps; moving them can break things"
    if not (path.startswith(HOME + os.sep) or path.startswith("/Users/Shared/")):
        return "Only files in your home folder can be moved"
    if path.endswith(".app") or path.endswith(".photoslibrary"):
        return "Move apps or a Photos library from their own app settings instead"
    return None


def tree_bytes(path):
    """(logical bytes, file count) for a file or folder."""
    if os.path.isfile(path) or os.path.islink(path):
        return os.lstat(path).st_size, 1
    total, count = 0, 0
    for root, dirs, files in os.walk(path):
        for f in files:
            try:
                total += os.lstat(os.path.join(root, f)).st_size
                count += 1
            except OSError:
                pass
    return total, count


def unique_path(p):
    if not os.path.lexists(p):
        return p
    base, ext = os.path.splitext(p)
    i = 1
    while os.path.lexists("%s (%d)%s" % (base, i, ext)):
        i += 1
    return "%s (%d)%s" % (base, i, ext)


class Mover:
    def __init__(self):
        self.lock = threading.Lock()
        self.job = None

    def status(self):
        return self.job or {"state": "idle"}

    def start(self, paths, dest_volume, original):
        with self.lock:
            if self.job and self.job["state"] == "running":
                raise RuntimeError("A move is already running")
            vol = next((v for v in volumes() if v["path"] == dest_volume and not v["internal"]), None)
            if not vol:
                raise ValueError("Pick an external drive")
            if not vol["writable"]:
                raise ValueError(vol["note"] or "That drive is read-only")
            if original not in ("trash", "delete", "keep"):
                raise ValueError("bad 'original' option")
            items = []
            for p in paths:
                why = check_movable(p)
                if why:
                    raise ValueError("%s: %s" % (os.path.basename(p), why))
                items.append(os.path.normpath(p))
            need = sum(tree_bytes(p)[0] for p in items)
            if need > vol["free"] - 200 * 1024 * 1024:
                raise ValueError("Not enough space on %s: need %s, free %s"
                                 % (vol["name"], human(need), human(vol["free"])))
            self.job = {"state": "running", "total_bytes": need, "done_bytes": 0, "current": "",
                        "results": [], "dest": dest_volume, "original": original, "started": time.time()}
        threading.Thread(target=self._run, args=(items, dest_volume, original), daemon=True).start()

    def _run(self, items, dest_volume, original):
        job = self.job
        offload = os.path.join(dest_volume, OFFLOAD_DIR_NAME)
        for src in items:
            job["current"] = src
            rel = os.path.relpath(src, HOME) if src.startswith(HOME + os.sep) else src.lstrip("/")
            dst = unique_path(os.path.join(offload, rel))
            res = {"src": src, "dst": dst, "ok": False, "msg": ""}
            try:
                src_bytes, src_count = tree_bytes(src)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                if os.path.isdir(src) and not os.path.islink(src):
                    shutil.copytree(src, dst, symlinks=True, copy_function=self._copy_counted)
                else:
                    self._copy_counted(src, dst)
                dst_bytes, dst_count = tree_bytes(dst)
                if (dst_bytes, dst_count) != (src_bytes, src_count):
                    raise IOError("Verification failed: copied %s in %d files, expected %s in %d files"
                                  % (human(dst_bytes), dst_count, human(src_bytes), src_count))
                if original == "trash":
                    trash = unique_path(os.path.join(HOME, ".Trash", os.path.basename(src)))
                    os.rename(src, trash)
                    res["msg"] = "Copied and verified. Original moved to Trash (empty Trash to free space)."
                elif original == "delete":
                    if os.path.isdir(src) and not os.path.islink(src):
                        shutil.rmtree(src)
                    else:
                        os.remove(src)
                    res["msg"] = "Copied, verified, original deleted."
                else:
                    res["msg"] = "Copied and verified. Original kept."
                res["ok"] = True
                res["bytes"] = src_bytes
                self._log(src, dst, src_bytes, original, offload)
            except Exception as e:
                res["msg"] = str(e)
                # leave a half-copied destination out of the way
                if os.path.lexists(dst) and not res["ok"]:
                    try:
                        if os.path.isdir(dst):
                            shutil.rmtree(dst)
                        else:
                            os.remove(dst)
                    except OSError:
                        pass
            job["results"].append(res)
        job["state"] = "done"
        job["current"] = ""

    def _copy_counted(self, src, dst, **kw):
        shutil.copy2(src, dst)
        try:
            self.job["done_bytes"] += os.lstat(src).st_size
        except OSError:
            pass
        return dst

    def _log(self, src, dst, size, original, offload):
        row = [time.strftime("%Y-%m-%d %H:%M:%S"), src, dst, size, original]
        for path in (HISTORY_CSV, os.path.join(offload, "manifest.csv")):
            try:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                new = not os.path.exists(path)
                with open(path, "a", newline="") as f:
                    w = csv.writer(f)
                    if new:
                        w.writerow(["moved_at", "original_path", "new_path", "bytes", "original"])
                    w.writerow(row)
            except OSError:
                pass


MOVER = Mover()


def cache_root_for(path):
    """The cache folder that holds this path, or None. Symlinked parents don't count."""
    path = os.path.normpath(path)
    for root in CACHE_ROOTS:
        if path.startswith(root + os.sep):
            if root == CACHE_ROOTS[0] and path[len(root) + 1:].split(os.sep)[0] in CACHE_SKIP:
                return None  # iCloud / sign-in state: left alone
            p = os.path.dirname(path)
            while p != root:
                if os.path.islink(p):
                    return None
                p = os.path.dirname(p)
            return None if os.path.islink(root) else root
    return None


def delete_tree(path):
    """Permanently delete a file or folder. Returns (bytes freed, items skipped).
    Never follows symlinks; anything locked or protected is skipped, not forced."""
    freed = skipped = 0
    try:
        st = os.lstat(path)
    except OSError:
        return 0, 0
    if not stat.S_ISDIR(st.st_mode):
        try:
            os.unlink(path)
            return disk_bytes(st), 0
        except OSError:
            return 0, 1
    for root, dirs, files in os.walk(path, topdown=False, onerror=lambda e: None):
        for name in files + dirs:
            full = os.path.join(root, name)
            try:
                st = os.lstat(full)
                if stat.S_ISDIR(st.st_mode):
                    os.rmdir(full)  # already emptied (or not: then skipped)
                else:
                    os.unlink(full)
                    freed += disk_bytes(st)
            except OSError:
                if not os.path.isdir(full):
                    skipped += 1           # a file macOS wouldn't let go of
                else:
                    try:
                        os.listdir(full)   # not empty: its contents were counted already
                    except OSError:
                        skipped += 1       # a folder we couldn't even look inside
    try:
        os.rmdir(path)
    except OSError:
        pass
    return freed, skipped


class Cleaner:
    """Clears caches (and the Trash) in the background."""

    def __init__(self):
        self.lock = threading.Lock()
        self.job = None

    def status(self):
        return self.job or {"state": "idle"}

    def start(self, key=None, paths=None):
        with self.lock:
            if self.job and self.job["state"] == "running":
                raise RuntimeError("Already clearing something")
            if SCANNER.state == "running":
                raise RuntimeError("Wait for the scan to finish first")
            trash = False
            if key:
                if key not in CLEANABLE:
                    raise ValueError("MacTidy can't clear that")
                target = os.path.join(HOME, CLEANABLE[key])
                label = next(lbl for rel, lbl, _ in KNOWN_HOGS if rel == key)
                if key == ".Trash":
                    trash, entries = True, [target]
                else:
                    if not os.path.isdir(target) or os.path.islink(target):
                        raise ValueError("Nothing to clear")
                    entries = [os.path.join(target, n) for n in os.listdir(target)
                               if not (key == "Library/Caches" and n in CACHE_SKIP)]
            else:
                entries = []
                for p in paths or []:
                    p = os.path.normpath(p)
                    if not cache_root_for(p):
                        raise ValueError("MacTidy only deletes items inside cache folders, and leaves iCloud and sign-in caches alone: %s" % os.path.basename(p))
                    entries.append(p)
                if not entries:
                    raise ValueError("Nothing selected")
                label = os.path.basename(entries[0]) if len(entries) == 1 else "%d items" % len(entries)
            self.job = {"state": "running", "label": label, "freed": 0, "skipped": 0,
                        "current": "", "message": "", "started": time.time()}
        threading.Thread(target=self._run, args=(entries, trash), daemon=True).start()

    def _run(self, entries, trash):
        job = self.job
        try:
            if trash:
                self._empty_trash(entries[0])
            else:
                for p in entries:
                    job["current"] = p
                    freed, skipped = delete_tree(p)
                    job["freed"] += freed
                    job["skipped"] += skipped
                    SCANNER.shrink(p, freed)
            job["message"] = "Freed %s." % human(job["freed"])
            if job["skipped"]:
                job["message"] += (" %d item%s skipped: in use or protected by macOS."
                                   % (job["skipped"], "" if job["skipped"] == 1 else "s"))
            job["state"] = "done"
        except Exception as e:
            job["state"] = "error"
            job["message"] = str(e)
        job["current"] = ""

    def _empty_trash(self, trash):
        job = self.job
        try:
            names = os.listdir(trash)
        except PermissionError:
            names = None  # Terminal lacks Full Disk Access: ask Finder instead
        if names is not None:
            for n in names:
                p = os.path.join(trash, n)
                job["current"] = p
                freed, skipped = delete_tree(p)
                job["freed"] += freed
                job["skipped"] += skipped
                SCANNER.shrink(p, freed)
            return
        before = SCANNER.dir_size.get(trash, 0)
        r = subprocess.run(["osascript", "-e", 'tell application "Finder" to empty trash'],
                           capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            raise RuntimeError("Finder couldn't empty the Trash: " + (r.stderr.strip() or "unknown error")
                               + " (allow MacTidy's Terminal to control Finder in System Settings"
                               " › Privacy & Security › Automation)")
        job["freed"] = before
        SCANNER.shrink(trash, before)


CLEANER = Cleaner()


def history():
    rows = []
    try:
        with open(HISTORY_CSV, newline="") as f:
            for r in csv.DictReader(f):
                r["bytes"] = int(r.get("bytes") or 0)
                r["available"] = os.path.exists(r["new_path"])
                rows.append(r)
    except OSError:
        pass
    rows.reverse()
    return rows


# --------------------------------------------------------------------------
# Memory (RAM) and apps
# --------------------------------------------------------------------------

def sh(cmd, timeout=10):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout


def memory_summary():
    total = int(sh(["sysctl", "-n", "hw.memsize"]).strip() or 0)
    vm = sh(["vm_stat"])
    m = re.search(r"page size of (\d+) bytes", vm)
    page = int(m.group(1)) if m else 4096
    pages = {}
    for line in vm.splitlines()[1:]:
        if ":" in line:
            k, v = line.rsplit(":", 1)
            try:
                pages[k.strip().strip('"')] = int(v.strip().rstrip("."))
            except ValueError:
                pass
    g = lambda k: pages.get(k, 0) * page
    wired = g("Pages wired down")
    compressed = g("Pages occupied by compressor")
    app = max(0, g("Anonymous pages") - g("Pages purgeable"))
    cached = g("File-backed pages") + g("Pages purgeable")
    used = app + wired + compressed
    swap_used = swap_total = 0
    s = sh(["sysctl", "-n", "vm.swapusage"])
    m1 = re.search(r"total = ([\d.]+)M", s)
    m2 = re.search(r"used = ([\d.]+)M", s)
    if m1 and m2:
        swap_total = int(float(m1.group(1)) * 1024 * 1024)
        swap_used = int(float(m2.group(1)) * 1024 * 1024)
    try:
        level = int(sh(["sysctl", "-n", "kern.memorystatus_vm_pressure_level"]).strip())
    except ValueError:
        level = 1
    pressure = {1: "normal", 2: "warning", 4: "critical"}.get(level, "normal")
    return {"total": total, "used": used, "app": app, "wired": wired, "compressed": compressed,
            "cached": cached, "free": max(0, total - used - cached),
            "swap_used": swap_used, "swap_total": swap_total, "pressure": pressure}


MEM_UNITS = {"B": 1, "K": 1024, "M": 1024 ** 2, "G": 1024 ** 3, "T": 1024 ** 4}


def footprints():
    """pid -> memory footprint (what Activity Monitor calls 'Memory')."""
    out = sh(["top", "-l", "1", "-o", "mem", "-n", "2000", "-stats", "pid,mem"], timeout=15)
    res = {}
    started = False
    for line in out.splitlines():
        if line.startswith("PID"):
            started = True
            continue
        if not started:
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        m = re.match(r"^([\d.]+)([BKMGT])", parts[1])
        if parts[0].isdigit() and m:
            res[int(parts[0])] = int(float(m.group(1)) * MEM_UNITS[m.group(2)])
    return res


NEVER_QUIT = {"WindowServer", "loginwindow", "kernel_task", "launchd", "Dock", "SystemUIServer",
              "ControlCenter", "Finder", "coreaudiod", "mds", "mds_stores"}


def app_name_for(path):
    """Group helpers under their app: '/A/Google Chrome.app/.../Helper.app/...' -> 'Google Chrome'."""
    i = path.find(".app/")
    if i != -1:
        bundle = path[: i + 4]
        return os.path.basename(bundle)[:-4], bundle
    return os.path.basename(path), None


class MemoryMonitor:
    def __init__(self):
        self.lock = threading.Lock()
        self.data = None
        self.history = []  # (time, used, total)
        self.last = 0
        self._fetching = False

    def get(self, force=False):
        if force or self.data is None or time.time() - self.last > 4:
            self._refresh()
        return self.data

    def _refresh(self):
        with self.lock:
            if not (self.data is None or time.time() - self.last > 4):
                return
            summary = memory_summary()
            fp = footprints()
            me = os.getuid()
            uid_by_name = {}
            ps = sh(["ps", "-axww", "-o", "pid=,uid=,pcpu=,rss=,comm="])
            groups = {}
            for line in ps.splitlines():
                parts = line.split(None, 4)
                if len(parts) < 5:
                    continue
                pid, uid, cpu, rss, path = int(parts[0]), int(parts[1]), float(parts[2]), int(parts[3]) * 1024, parts[4]
                if pid == os.getpid():
                    continue
                name, bundle = app_name_for(path)
                mem = fp.get(pid, rss)
                key = bundle or ("%s|%d" % (name, uid))
                g = groups.get(key)
                if not g:
                    g = groups[key] = {"name": name, "bundle": bundle, "mem": 0, "cpu": 0.0, "pids": [],
                                       "mine": uid == me, "system": path.startswith(("/System/", "/usr/", "/sbin/", "/Library/Apple/")) and not path.startswith("/System/Applications/")}
                g["mem"] += mem
                g["cpu"] += cpu
                g["pids"].append(pid)
                if uid != me:
                    g["mine"] = False
            apps = sorted(groups.values(), key=lambda g: g["mem"], reverse=True)
            total = summary["total"] or 1
            for g in apps:
                g["cpu"] = round(g["cpu"], 1)
                g["count"] = len(g["pids"])
                g["is_app"] = bool(g["bundle"]) and g["bundle"].startswith(("/Applications/", HOME + "/Applications/", "/System/Applications/"))
                g["can_quit"] = g["mine"] and not g["system"] and g["name"] not in NEVER_QUIT
                # A good candidate to close: a real app, big, and idle.
                g["suggest"] = g["can_quit"] and g["is_app"] and g["mem"] > 0.04 * total and g["cpu"] < 5
            self.data = {"summary": summary, "apps": apps[:80], "time": time.time()}
            self.history.append((time.time(), summary["used"], summary["total"]))
            self.history = self.history[-180:]
            self.data["history"] = [{"t": t, "used": u} for t, u, _ in self.history]
            self.last = time.time()


MEMORY = MemoryMonitor()


def quit_app(pids, bundle, name, force):
    if name in NEVER_QUIT:
        raise ValueError("%s is part of macOS and shouldn't be quit" % name)
    me = os.getuid()
    own = []
    for pid in pids:
        try:
            out = sh(["ps", "-o", "uid=", "-p", str(int(pid))]).strip()
            if out and int(out) == me and int(pid) != os.getpid():
                own.append(int(pid))
        except ValueError:
            pass
    if not own:
        raise ValueError("No processes you own to quit (they may belong to the system)")
    if bundle and not force:
        # Polite quit: the app gets a chance to ask about unsaved work.
        r = subprocess.run(["osascript", "-e", 'tell application "%s" to quit' % bundle.replace('"', '\\"')],
                           capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            raise ValueError("The app didn't quit: %s" % (r.stderr.strip() or "unknown error"))
        return "Asked %s to quit" % name
    sig = signal.SIGKILL if force else signal.SIGTERM
    for pid in own:
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            pass
    MEMORY.last = 0
    return "%s %s (%d process%s)" % ("Force quit" if force else "Stopped", name, len(own), "" if len(own) == 1 else "es")


# --------------------------------------------------------------------------
# HTTP server
# --------------------------------------------------------------------------

TOKEN = secrets.token_urlsafe(24)
DEMO = None  # set by --demo: serves sample data instead of your Mac's


class Handler(BaseHTTPRequestHandler):
    server_version = "MacTidy/" + VERSION

    def log_message(self, fmt, *args):  # quiet
        pass

    def _host_ok(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {"error": "bad host"})
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path in ("/", "/index.html"):
            with open(os.path.join(STATIC_DIR, "index.html"), "rb") as f:
                html = f.read().replace(b"__MACTIDY_TOKEN__", TOKEN.encode())
            return self._send(200, html, "text/html; charset=utf-8")
        if not u.path.startswith("/api/"):
            return self._send(404, {"error": "not found"})
        if self.headers.get("X-MacTidy-Token") != TOKEN:
            return self._send(403, {"error": "bad token"})
        if DEMO:
            res = DEMO.get(u.path, q)
            return self._send(200, res) if res is not None else self._send(404, {"error": "not found"})
        try:
            if u.path == "/api/info":
                return self._send(200, {"home": HOME, "version": VERSION, "user": os.path.basename(HOME),
                                        "cache_roots": {os.path.join(HOME, v): k for k, v in CLEANABLE.items() if k != ".Trash"},
                                        "cache_skip": sorted(os.path.join(CACHE_ROOTS[0], n) for n in CACHE_SKIP)})
            if u.path == "/api/volumes":
                return self._send(200, volumes())
            if u.path == "/api/scan/status":
                return self._send(200, SCANNER.status())
            if u.path == "/api/list":
                return self._send(200, SCANNER.listing(q.get("path") or SCANNER.root or HOME))
            if u.path == "/api/bigfiles":
                return self._send(200, SCANNER.big())
            if u.path == "/api/insights":
                return self._send(200, SCANNER.insights())
            if u.path == "/api/memory":
                return self._send(200, MEMORY.get())
            if u.path == "/api/move/status":
                return self._send(200, MOVER.status())
            if u.path == "/api/history":
                return self._send(200, history())
            if u.path == "/api/clean/status":
                return self._send(200, CLEANER.status())
        except Exception as e:
            return self._send(500, {"error": str(e)})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-MacTidy-Token") != TOKEN:
            return self._send(403, {"error": "forbidden"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return self._send(400, {"error": "bad json"})
        path = urlparse(self.path).path
        if DEMO:
            res = DEMO.post(path, body)
            return self._send(200, res) if res is not None else self._send(404, {"error": "not found"})
        try:
            if path == "/api/scan":
                root = os.path.normpath(os.path.expanduser(body.get("root") or HOME))
                if not os.path.isdir(root):
                    raise ValueError("Not a folder: %s" % root)
                SCANNER.start(root)
                return self._send(200, {"ok": True})
            if path == "/api/scan/cancel":
                SCANNER.cancel()
                return self._send(200, {"ok": True})
            if path == "/api/reveal":
                p = body.get("path", "")
                if not os.path.lexists(p):
                    raise ValueError("Not found")
                subprocess.run(["open", "-R", "--", p], timeout=10)
                return self._send(200, {"ok": True})
            if path == "/api/move":
                MOVER.start(body.get("paths") or [], body.get("dest") or "", body.get("original") or "trash")
                return self._send(200, {"ok": True})
            if path == "/api/clean":
                CLEANER.start(body.get("key"), body.get("paths"))
                return self._send(200, {"ok": True})
            if path == "/api/check":
                return self._send(200, {p: check_movable(p) for p in body.get("paths") or []})
            if path == "/api/quit":
                msg = quit_app(body.get("pids") or [], body.get("bundle"), body.get("name", ""), bool(body.get("force")))
                MEMORY.last = 0
                return self._send(200, {"ok": True, "message": msg})
        except (ValueError, RuntimeError) as e:
            return self._send(400, {"error": str(e)})
        except Exception as e:
            return self._send(500, {"error": str(e)})
        return self._send(404, {"error": "not found"})


def main():
    ap = argparse.ArgumentParser(description="MacTidy: disk and RAM helper for macOS")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--demo", action="store_true",
                    help="show made-up sample data; reads, moves and quits nothing")
    args = ap.parse_args()
    if args.demo:
        global DEMO
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import demo
        DEMO = demo.Demo(volume_note, VERSION)
        print("Demo mode: showing sample data. Nothing on this Mac is read, moved or quit.")
    if sys.platform != "darwin":
        print("Note: MacTidy is built for macOS; RAM and drive features won't work here.")
    server = None
    for port in [args.port] + list(range(args.port + 1, args.port + 20)):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if not server:
        sys.exit("Could not find a free port")
    server.daemon_threads = True
    url = "http://127.0.0.1:%d/" % server.server_address[1]
    print("MacTidy %s is running at:\n  %s\nPress Ctrl+C to stop." % (VERSION, url), flush=True)
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBye!")


if __name__ == "__main__":
    main()
