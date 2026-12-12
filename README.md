# 🧹 MacTidy

**See what is eating your Mac's disk and RAM, then fix it in a few clicks.**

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
- **RAM & apps.** Memory use the way Activity Monitor counts it, with helper
  processes grouped under their app. Apps that use a lot of RAM while idle are
  marked **Close?**, and you can quit them from the list.

No install, no dependencies, no accounts, nothing leaves your Mac.

## Run it

You need the Python 3 that comes with macOS. (If `python3` asks to install the
developer tools the first time, click Install.)

```bash
git clone https://github.com/<you>/mactidy.git
cd mactidy
python3 mactidy.py
```

Your browser opens at `http://127.0.0.1:8765`. Press `Ctrl+C` in the
Terminal to stop it.

Options: `--port 9000` to use another port, `--no-browser` to not open a tab.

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
- It never deletes anything without a verified copy first, unless you pick
  "Deleted right away" and confirm.
- It only quits processes that belong to you, and never quits core macOS
  processes.

## Contributing

It's a single Python file (`mactidy.py`) and a single HTML page
(`static/index.html`). Ideas that would be welcome:

- A treemap view
- Finding duplicate files
- A menu-bar app (for example with `rumps` or SwiftUI)
- Packaging as a `.app` or Homebrew formula

Open an issue or a pull request.

## License

MIT, see [LICENSE](LICENSE).
