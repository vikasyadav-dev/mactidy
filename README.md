# 🧹 MacTidy

**See what is eating your Mac's disk and RAM, then fix it in a few clicks.**

![macOS](https://img.shields.io/badge/macOS-11%2B-black?logo=apple)
![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)
![License](https://img.shields.io/badge/license-MIT-blue)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/overview-dark.png">
  <img alt="MacTidy overview: free disk space, memory pressure, drives, and the biggest space hogs with Clear buttons" src="docs/screenshots/overview.png">
</picture>

Finder doesn't tell you which folder is taking up space, and Activity Monitor
shows a wall of processes with names like "Google Chrome Helper (Renderer)".
MacTidy shows both in one simple page:

- **Folders by size.** Scan your home folder and drill down. The biggest folders
  come first, with size bars, so you can see right away what's taking space.
- **Big files.** Every big file in one list. Filter by type (videos, disk
  images, …) and by "not opened in 6 months", so you can spot what to move off
  your Mac.
- **Move to a drive, safely.** Tick files or folders and move them to an
  external drive. MacTidy copies them, checks that the copy matches, and only
  then removes the original (moves it to the Trash by default). Every move is
  logged, so you always know where a file went.
- **Drive check.** Tells you when a drive can't take files: for example
  **NTFS drives are read-only on macOS**, and FAT32 can't hold files over 4 GB.
- **Usual suspects.** Points out caches, Xcode data, iPhone backups,
  `node_modules`, Docker images and other common space hogs.
- **Clear caches in one click.** App caches, Xcode build data, npm and Gradle
  caches get a **Clear** button, and the Trash an **Empty** button. Inside a
  cache folder, each item gets its own **Delete** button.
- **RAM & apps.** Memory use the way Activity Monitor counts it, with helper
  processes grouped under their app. Apps that use a lot of RAM while idle are
  marked **Close?**, and you can quit them from the list.

No install, no dependencies, no accounts, nothing leaves your Mac.

```bash
git clone https://github.com/vikasyadav-dev/mactidy.git && python3 mactidy/mactidy.py
```

## A quick tour

### Folders by size

Your home folder, biggest first. Click any folder to go inside it. Items with a
🔒 hold app data or are core folders, so MacTidy won't move them.

![Folders sorted by size, with size bars and a share of the total](docs/screenshots/folders.png)

### Big files you haven't opened in a while

Here filtered to files over 100 MB that haven't been opened in 6 months. Tick
the ones you want off your Mac.

![Big files filtered by "not opened in 6 months", four selected](docs/screenshots/big-files.png)

### Move them to a drive, safely

Pick a drive, and choose what happens to the originals. Drives that can't take
files, such as NTFS, are greyed out with an explanation.

![Move dialog with a writable exFAT drive selected and a read-only NTFS drive explained](docs/screenshots/move-to-drive.png)

### Clear caches in one click

App caches, Xcode build data, npm and Gradle caches get a **Clear** button on
the Overview, and the Trash an **Empty** button. Inside a cache folder you can
delete one app's cache at a time, or clear it all.

![The ~/Library/Caches folder with a "safe to delete" note, a Clear all button, and a Delete button per app](docs/screenshots/clear-caches.png)

### Find the apps eating your RAM

Helper processes are grouped under their app. Big apps that are sitting idle are
marked **Close?**.

![Apps sorted by memory, with memory pressure, a usage chart, and Quit buttons](docs/screenshots/ram.png)

### Always know where a file went

Every move is listed here, and in `MacTidy-Offload/manifest.csv` on the drive.

![History of files moved to an external drive](docs/screenshots/moved-files.png)

## Run it

### What you need

- A Mac running macOS 11 (Big Sur) or later.
- Python 3, which comes with macOS. To check, open **Terminal** (press
  `Cmd + Space`, type *Terminal*, press Return) and run `python3 --version`.
  If macOS offers to install the "command line developer tools", click
  **Install**, wait for it to finish, and run the command again.

Nothing else needs installing: no `pip install` and no Homebrew.

### 1. Get the code (one time)

**Option A: with git** (recommended, because updating later is one command):

```bash
cd ~
git clone https://github.com/vikasyadav-dev/mactidy.git
```

**Option B: without git.** On the GitHub page click **Code › Download ZIP**,
then double-click the ZIP in your Downloads folder. Move the `mactidy-main`
folder somewhere handy, such as your home folder, and rename it to `mactidy`.

### 2. Start MacTidy

```bash
cd ~/mactidy
python3 mactidy.py
```

Your browser opens MacTidy at `http://127.0.0.1:8765`. If it doesn't, copy the
address printed in Terminal into your browser. Keep the Terminal window open
while you use MacTidy.

### 3. Use it

1. On **Overview**, click **Scan my home folder**. A first scan takes about a
   minute for a well-used Mac.
2. Open **Folders** or **Big files** to see what's taking space. Click a
   folder to go into it, or **Finder** to show an item in Finder.
3. Tick what you want to move and click **Move to drive…**, then pick your
   external drive.
4. Open **RAM & apps** to see which apps use the most memory, and quit the
   ones you don't need.

### 4. Stop it

Press `Ctrl + C` in the Terminal window, or just close it.

### Start it again later

Every time you want to use MacTidy, open Terminal and run:

```bash
python3 ~/mactidy/mactidy.py
```

Tip: to start it by typing just `mactidy`, add a shortcut to your shell once:

```bash
echo 'alias mactidy="python3 ~/mactidy/mactidy.py"' >> ~/.zshrc
```

Then open a new Terminal window and type `mactidy`.

### Update to the latest version

If you used git:

```bash
cd ~/mactidy && git pull
```

If you downloaded the ZIP, download it again and replace the folder. Your move
history is kept in `~/.mactidy/`, so it isn't lost.

### Options

| Option | What it does |
| --- | --- |
| `--port 9000` | Use another port, for example if 8765 is taken |
| `--no-browser` | Don't open a browser tab automatically |
| `--demo` | Show made-up sample data, to try MacTidy without scanning your Mac. Nothing is read, moved or quit |

### If something goes wrong

- **"command not found: python3"** or a prompt to install developer tools:
  install them as described under *What you need*.
- **It opened on port 8766 (or higher) instead of 8765**: another program, or
  another copy of MacTidy, is using port 8765. MacTidy picks the next free
  port by itself. Close any extra copies you don't need.
- **The page shows "bad token" or stops responding** after you restart
  MacTidy: reload the browser tab.
- **"N folders were off-limits"**: see the next section.

### See every folder (optional)

macOS keeps some folders (Mail, Messages, Safari, …) private. To include them in
the scan, give your Terminal app **Full Disk Access** in
*System Settings › Privacy & Security › Full Disk Access*. MacTidy tells you how
many folders it couldn't read.

## How moving works

1. MacTidy checks that the drive is writable and has enough free space.
2. Each item is copied to `MacTidy-Offload/` on the drive, keeping the same
   folder layout as on your Mac (so `~/Movies/Trip/a.mov` goes to
   `/Volumes/MyDrive/MacTidy-Offload/Movies/Trip/a.mov`).
3. The copy is checked: same number of files, same total bytes.
4. Only then is the original moved to the Trash, deleted, or kept, as you
   chose.
5. The move is added to `MacTidy-Offload/manifest.csv` on the drive and to
   `~/.mactidy/moves.csv` on your Mac. You can see it under **Moved files**.

For safety, MacTidy refuses to move anything outside your home folder, anything
inside `~/Library` (apps need those files), apps, and Photos libraries.

## How clearing caches works

Caches are files apps keep to load faster. Apps rebuild them when they need
them, so clearing is safe, but the first launch afterwards may be a bit slower.

| Button | What gets deleted |
|---|---|
| App caches › **Clear** | Everything inside `~/Library/Caches`, except iCloud and sign-in caches |
| Xcode build data › **Clear** | Everything inside `~/Library/Developer/Xcode/DerivedData` |
| npm cache › **Clear** | `~/.npm/_cacache` (packages are downloaded again when needed) |
| Gradle cache › **Clear** | `~/.gradle/caches` (stop running builds first) |
| Trash › **Empty** | Everything in your Trash |

- MacTidy always shows how much will be deleted and asks first.
- Cleared files are **deleted for good**, not moved to the Trash: that is what
  frees the space.
- It only deletes inside the folders above. It never follows links out of them,
  and it skips anything macOS won't let go of, instead of forcing it.
- Quit apps (especially browsers) before clearing their caches for the best
  result.

## FAQ

**My external drive shows "Read-only".** It's probably formatted as NTFS
(Windows). macOS can read NTFS but can't write to it. Copy its contents
somewhere else, then erase it as **exFAT** in Disk Utility. exFAT works on both
Mac and Windows. You can also install a third-party NTFS driver.

**Why does "used" memory look so high?** macOS keeps spare RAM busy as a cache.
Watch the **pressure** and **swap** values instead. If pressure is *warning* or
*critical*, or swap is several GB, quitting apps will help.

**Are sizes exact?** MacTidy counts the space files actually take on disk.
APFS clones and snapshots share space, so totals can differ a little from
Finder's "Get Info".

## Is it safe?

- The server only listens on `127.0.0.1`, so other computers can't reach it.
- Every API call needs a random token created at launch, and requests with a
  foreign `Host` header are refused, so websites you visit can't control it.
- It never deletes a file it moves without a verified copy first, unless you
  pick "Deleted right away" and confirm.
- The only other things it deletes are caches and the Trash, and only after
  you confirm (see [How clearing caches works](#how-clearing-caches-works)).
- It only quits processes that belong to you, and never quits core macOS
  processes.

## Contributing

The app is one Python file (`mactidy.py`) and one HTML page
(`static/index.html`). `demo.py` holds the sample data for demo mode. Ideas
that would be welcome:

- A treemap view
- Finding duplicate files
- A menu-bar app (for example with `rumps` or SwiftUI)
- Packaging as a `.app` or Homebrew formula

Open an issue or a pull request.

The screenshots in `docs/screenshots/` are taken in demo mode
(`python3 mactidy.py --demo`), so they show sample data rather than anyone's
real files. Please keep it that way when you update them.

## License

MIT, see [LICENSE](LICENSE).
