#!/usr/bin/env python3
"""The desktop programs from their ZIPs on a real desktop: extracted, set up and started by their own launcher,
used, closed and started again. Written for .github/workflows/macos-check.yml; it runs on Windows too.

    python native_programs.py programs  <folder with the ZIPs> <new folder> [mc rb st]
    python native_programs.py no-python <folder with the ZIPs> <new folder> [mc rb st]
    python native_programs.py tests     <folder of an earlier run>
    python native_programs.py downloaded <folder with the ZIPs> <new folder> [mc rb st]     (on GitHub's Mac only)

no-python is for a Mac on which no Python 3.11 to 3.14 is left: the launcher has to say so, stop when the person
cancels, and install one with Homebrew when that is chosen. tests runs each program's own tests in the environment
that its launcher made. downloaded lets Safari fetch the ZIPs, from a web server on the same Mac, and opens the launchers:
macOS has to stop them, and its message is kept. Nothing is allowed there and no mark is taken off.

The windows are real, but nobody looks at them: native_drive/ works inside the program, presses its buttons and
answers its file dialogs. This says nothing about what a person can see and reach, and it does not go on after
Gatekeeper has stopped a program: "Open Anyway" needs a person's password. No price or rate source is asked: the
programs cannot reach anything outside this computer. Setup asks the Python package index, and Homebrew where it is
chosen.

Standard library only. The launcher finds Python by itself; the one that runs this file is not handed to it.
"""
from __future__ import annotations

import functools
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MAC, WINDOWS = sys.platform == "darwin", os.name == "nt"
PROGRAMS = {
    "mc": ("monte-carlo-retirement-simulator.zip", "monte-carlo-retirement-simulator", "Setup_and_Run-monte-carlo-retirement-simulator"),
    "rb": ("portfolio-rebalancer.zip", "portfolio-rebalancer-tool", "Setup_and_Run-portfolio-rebalancer"),
    "st": ("stock-data-dashboard-tool.zip", "Stock-Data-Dashboard-Tool", "Setup_and_Run-stock-data-dashboard-tool"),
}
PYTEST = "pytest==9.1.1"
failed: list[str] = []
table: list[tuple[str, str, str]] = []


def check(name: str, ok: object, detail: object = "") -> None:
    text = str(detail)
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f" | {text[:600]}" if text else ""), flush=True)
    table.append(("pass" if ok else "**FAIL**", name, text[:160].replace("|", "/").replace("\n", " ")))
    if not ok:
        failed.append(name)


def published() -> dict[str, tuple[int, str]]:
    """The files that md-instructions/Release-Candidate.md names: size and SHA-256."""
    text = (ROOT / "md-instructions" / "Release-Candidate.md").read_text(encoding="utf-8")
    text = text[:text.index("\n## 2. ")]
    return {name: (int(size.replace(",", "")), digest) for name, size, digest in re.findall(r"\| `([a-z-]+\.zip)` \| ([\d,]+) \| `([0-9a-f]{64})`", text)}


def as_after_login() -> dict[str, str]:
    """The surroundings a double-click gives, without what this job has added to them."""
    if WINDOWS:
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "PIP_", "AI_BOOTSTRAP"))}
    else:
        env = {k: os.environ[k] for k in ("HOME", "USER", "LOGNAME", "TMPDIR") if k in os.environ}
        env.update(PATH="/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin", SHELL="/bin/zsh", TERM="xterm-256color", LANG="en_US.UTF-8")
    return env


class Program:
    def __init__(self, key: str, zips: Path, work: Path) -> None:
        self.key, self.archive, self.folder = key, zips / PROGRAMS[key][0], work / "My Programs" / PROGRAMS[key][1]
        self.launcher = self.folder / (PROGRAMS[key][2] + (".bat" if WINDOWS else ".command"))
        self.evidence, self.starts = work / "evidence", 0
        self.evidence.mkdir(parents=True, exist_ok=True)

    def extract(self) -> None:
        data = self.archive.read_bytes()
        got = (len(data), hashlib.sha256(data).hexdigest())
        named = published().get(self.archive.name) == got
        check(f"{self.key}: the ZIP is the one of Release-Candidate.md", named, f"{got[0]:,} bytes, {got[1]}")
        if not named:
            raise SystemExit("Stopped: nothing is unpacked or started from another file than the named one.")
        parent = self.folder.parent
        parent.mkdir(parents=True, exist_ok=True)
        if MAC:  # keeps what the ZIP says about each file, as Finder does; unlike zipfile
            subprocess.run(["/usr/bin/ditto", "-x", "-k", str(self.archive), str(parent)], check=True)
        else:
            with zipfile.ZipFile(self.archive) as archive:
                archive.extractall(parent)
        with zipfile.ZipFile(self.archive) as archive:
            same = all((parent / i.filename).read_bytes() == archive.read(i) for i in archive.infolist() if not i.is_dir())
        check(f"{self.key}: extracted whole, and the launcher may be run", same and (WINDOWS or os.access(self.launcher, os.X_OK)), oct(self.launcher.stat().st_mode & 0o777))

    def job(self, scenario: str, close: str, limit: int, **more) -> tuple[dict, dict]:
        self.starts += 1
        name = self.evidence / f"{self.key}-{self.starts}"
        job = {"scenario": scenario, "close": close, "limit": limit, "began": time.time(), "result": str(name.with_suffix(".json")), "again": False,
               "save as": [str(name) + "-saved.xlsx", str(name) + "-saved.csv"], "whole screen": "GITHUB_ACTIONS" in os.environ, **more}
        return job, {"NATIVE_DRIVE": json.dumps(job), "PYTHONPATH": str(HERE / "native_drive"), "MD_GATEWAY_URL": ""}

    def start(self, scenario: str, close: str = "window", limit: int = 120, answer: str = "", **more) -> dict:
        """One start with the launcher, as a double-click makes it. Returns what was seen, printed and returned."""
        job, extra = self.job(scenario, close, limit, **more)
        command = f'cmd.exe /d /s /c ""{self.launcher}""' if WINDOWS else [str(self.launcher)]
        log = Path(job["result"]).with_suffix(".log")
        with open(log, "wb") as out:
            process = subprocess.run(command, cwd=Path.home(), env={**as_after_login(), **extra}, input=answer.encode(), stdout=out, stderr=subprocess.STDOUT, timeout=900)
        printed = log.read_text(encoding="utf-8", errors="replace")
        seen = json.loads(Path(job["result"]).read_text(encoding="utf-8")) if Path(job["result"]).is_file() else {"error": "the window did not open"}
        if seen.get("error"):
            print(printed[-3000:], seen["error"], sep="\n")
        return {**seen, "printed": printed, "exit": process.returncode, "job": job, "seconds": round(time.time() - job["began"], 1)}

    def left_running(self) -> str:
        if WINDOWS:
            return ""
        time.sleep(0.5)
        return subprocess.run(["/usr/bin/pgrep", "-fl", "scripts/main.py"], capture_output=True, text=True).stdout.strip()


# ------------------------------------------------------------------ what each program has to show
def right_monte_carlo(r: dict) -> dict[str, bool]:
    book = r["workbook"]
    median = next((v for k, v in book.items() if k.startswith("Median final portfolio value") and "today" not in k), 0)
    return {
        "volatility -5 is refused with the reason": "olatility" in r["wrong input"],
        "94.9%, 51 of 1,000 failed, $1,801,430 at retirement": "94.9% (51 of 1,000 failed)" in r["window"] and "$1,801,430" in r["window"],
        "the workbook has the final median 5,000,296": round(median) == 5000296,
        "the CSV file has the seed and the failures": any("2026" in line for line in r["csv"]) and any("51" in line for line in r["csv"]),
    }


def right_rebalancer(r: dict) -> dict[str, bool]:
    plan = {row[1]: row for row in r["plan"]}
    amounts = [abs(v) for v in r["workbook"] if isinstance(v, (int, float))]
    return {
        "Yahoo Finance moves down one place": r["sources at the start"][0] == "Yahoo Finance" and r["sources after it"][1] == "Yahoo Finance",
        "buys 10 VEQT.TO and sells 3.3333 XIU.TO, C$1,000 each": plan["VEQT.TO"][0] == "BUY" and plan["VEQT.TO"][2:4] == ["10", "C$1,000.00"] and plan["XIU.TO"][0] == "SELL" and plan["XIU.TO"][2:4] == ["3.3333", "C$1,000.00"],
        "the workbook has both trades": {"VEQT.TO", "XIU.TO"} <= {v for v in r["workbook"] if isinstance(v, str)} and any(abs(v - 1000) < 1e-6 for v in amounts),
        "the CSV file has both trades": all(any(t in line for line in r["csv"]) for t in ("VEQT.TO", "XIU.TO")),
    }


def right_stock(r: dict) -> dict[str, bool]:
    return {
        "total return 0.010000, 0.040000 and 0.008333": r["total return"] == {"AAPL": "0.010000", "MSFT": "0.040000", "XIU.TO": "0.008333"},
        "all eight charts are shown": len(r["charts"]) == 8 and all(isinstance(size, list) and min(size) > 600 for size in r["charts"].values()),
        "the workbook has its sheets and eight pictures": {"Dashboard Metrics", "Prices", "Returns", "Settings", "Charts"} <= set(r["sheets"]) and r["pictures in the workbook"] == 8,
        "eight JPG files of the charts' size, seven CSV files": sorted(r["jpg files"].values()) == sorted(r["charts"].values()) and not r["other files"] and r["csv files"] == 7,
    }


RIGHT = {"mc": right_monte_carlo, "rb": right_rebalancer, "st": right_stock}


def use(program: Program, first: dict) -> None:
    """The first start, judged; then the second, a failing one, and one after that."""
    key = program.key
    ok = not first["error"] and first["exit"] == 0 and "Environment proven" in first["printed"]
    check(f"{key}: first start sets the program up and opens its window", ok, {k: first.get(k) for k in ("window after", "title", "size", "screen", "python", "python from", "machine", "tk", "window system", "exit", "error")})
    if not ok:
        return
    for name, right in RIGHT[key](first).items():
        check(f"{key}: {name}", right, "" if right else {k: v for k, v in first.items() if k not in ("printed", "job")})
    check(f"{key}: closing it ends everything", not program.left_running() and "Program closed." in first["printed"], program.left_running())
    print(f"     {key}: connections refused in the program: {sorted(set(first['refused connections'])) or 'none'}")
    print(f"     {key}: window {first['size']} on a screen of {first['screen']}, all of it needs {first['all of it needs']}; buttons outside the window: {first['buttons outside'] or 'none'}")
    second = program.start("rb" if key == "rb" else "open", close="quit", again=True)
    healthy = not second["error"] and second["exit"] == 0 and "Installing" not in second["printed"] and "Reconciling" not in second["printed"]
    check(f"{key}: second start installs nothing; ended with Quit instead of the window's button", healthy and not program.left_running(), {k: second.get(k) for k in ("window after", "exit", "error")})
    if key == "rb" and healthy:
        check("rb: the order of the sources was kept", second["sources at the start"][1] == "Yahoo Finance" and second["sources after it"][0] == "Yahoo Finance", second["sources at the start"])
    broken = program.start("open", close="error")
    check(f"{key}: a program that ends with an error: the launcher says so and passes the code on", broken["exit"] == 5 and "exit code 5" in broken["printed"], broken["printed"].strip().splitlines()[-1])
    after = program.start("open")
    check(f"{key}: and the next start works", after["exit"] == 0 and not after["error"], after.get("window after"))


def alone(program: Program) -> None:
    """The launcher copied out of its folder."""
    folder = program.folder.parent / f"{program.key} alone"
    folder.mkdir()
    shutil.copy2(program.launcher, folder)
    command = f'cmd.exe /d /s /c ""{folder / program.launcher.name}""' if WINDOWS else [str(folder / program.launcher.name)]
    r = subprocess.run(command, cwd=Path.home(), env=as_after_login(), stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=60)
    check(f"{program.key}: the launcher alone says what is missing and what to do", r.returncode == 1 and "bootstrap.py" in r.stdout and "Extract the whole ZIP" in r.stdout and len(list(folder.iterdir())) == 1,
          next((line for line in r.stdout.splitlines() if "bootstrap.py" in line), r.stdout[-300:]))


def opened_as_finder_does(program: Program) -> None:
    """`open` hands the file to Terminal, as a double-click in Finder does. A file without the mark of a download gets no warning."""
    job, extra = program.job("open", "window", 90)
    for name, value in extra.items():
        subprocess.run(["/bin/launchctl", "setenv", name, value], check=True)
    try:
        subprocess.run(["/usr/bin/open", str(program.launcher)], check=True)
        end = time.time() + 100
        while time.time() < end and not Path(job["result"]).is_file():
            time.sleep(0.5)
        seen = json.loads(Path(job["result"]).read_text(encoding="utf-8")) if Path(job["result"]).is_file() else {"error": "no window within 100 seconds"}
        time.sleep(3)
        terminal = subprocess.run(["/usr/bin/pgrep", "-lx", "Terminal"], capture_output=True, text=True).stdout.strip()
        check(f"{program.key}: opened with `open`, Terminal runs the launcher and the window comes up", not seen["error"] and terminal and not program.left_running(), {"window after": seen.get("window after"), "Terminal": terminal, "error": seen["error"]})
    finally:
        for name in extra:
            subprocess.run(["/bin/launchctl", "unsetenv", name], check=False)


# ------------------------------------------------------------------ a copy that a browser has fetched (Mac)
WINDOWS_JS = """ObjC.import("CoreGraphics");
const all = ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo($.kCGWindowListOptionOnScreenOnly | $.kCGWindowListExcludeDesktopElements, 0)));
JSON.stringify(all.map(w => [w.kCGWindowOwnerName, w.kCGWindowOwnerPID, w.kCGWindowBounds.X, w.kCGWindowBounds.Y, w.kCGWindowBounds.Width, w.kCGWindowBounds.Height]))"""
CLICK_JS = """function run(at) { ObjC.import("CoreGraphics"); const p = $.CGPointMake(Number(at[0]), Number(at[1]));
for (const kind of [$.kCGEventMouseMoved, $.kCGEventLeftMouseDown, $.kCGEventLeftMouseUp]) { $.CGEventPost($.kCGHIDEventTap, $.CGEventCreateMouseEvent($(), kind, p, $.kCGMouseButtonLeft)); delay(0.2); } }"""
PARTS = """on run argv
	set said to ""
	set wanted to (item 1 of argv) as integer
	set pressed to ""
	if (count of argv) > 1 then set pressed to item 2 of argv
	tell application "System Events"
		repeat with p in (every process whose unix id is wanted)
			repeat with w in windows of p
				repeat with e in (entire contents of w)
					try
						set kind to role of e
						if kind is "AXStaticText" then set said to said & "text: " & (value of e as text) & linefeed
						if kind is "AXButton" then
							set title_ to name of e
							if title_ is missing value then set title_ to description of e
							set said to said & "button: " & title_ & linefeed
							if pressed is not "" and title_ is pressed then
								click e
								return said & "pressed"
							end if
						end if
					end try
				end repeat
			end repeat
		end repeat
	end tell
	return said
end run"""


def script(text: str, *arguments: object, language: str = "AppleScript") -> str:
    """What the script says; nothing when it cannot, with the reason printed. An error is never an answer."""
    try:
        r = subprocess.run(["/usr/bin/osascript", "-l", language, "-", *map(str, arguments)], input=text, capture_output=True, text=True, timeout=45)
    except subprocess.TimeoutExpired:
        print("     (a script gave no answer within 45 seconds)")
        return ""
    if r.returncode:
        print(f"     (a script failed: {r.stderr.strip()[-200:]})")
    return "" if r.returncode else r.stdout.strip()


def windows_there() -> list[list]:
    """Owner, process, and place of every window on the screen."""
    return json.loads(script(WINDOWS_JS, language="JavaScript") or "[]")


def message_of(before: list[list], seconds: int) -> list | None:
    """A new window of a system process, of a message's size."""
    end = time.time() + seconds
    while time.time() < end:
        time.sleep(1.5)
        for w in windows_there():
            if w not in before and w[0] not in ("Finder", "Safari", "Terminal", "Dock", "Archive Utility", "Window Server", "Control Center", "Notification Center") and 200 <= w[4] <= 700 and w[5] >= 120:
                return w
    return None


def shot(path: Path) -> None:
    subprocess.run(["/usr/sbin/screencapture", "-x", str(path)], check=False, timeout=20)


def mark_of(path: Path) -> str:
    return subprocess.run(["/usr/bin/xattr", "-p", "com.apple.quarantine", str(path)], capture_output=True, text=True).stdout.strip()


def fetched(archive: Path, folder: str, address: str, evidence: Path, safari: bool) -> tuple[Path, str]:
    """Safari downloads the ZIP and unpacks it by itself. If it does not get there, a copy with the mark that Safari writes, unpacked by Finder's own program."""
    downloads = Path.home() / "Downloads"
    here = lambda: sorted(p.name for p in downloads.iterdir() if p.name in (folder, archive.name))  # noqa: E731
    if safari:
        subprocess.run(["/usr/bin/open", "-a", "Safari", address + archive.name], check=True, timeout=30)
        end, said = time.time() + 40, ""
        while time.time() < end and not here():
            time.sleep(2)
            for owner, pid in {(w[0], w[1]) for w in windows_there() if w[0] == "Safari"}:
                said = script(PARTS, pid, "Allow") or said
        time.sleep(4)
        shot(evidence / f"{archive.stem}-safari.png")
        print(f"     Safari: in Downloads {here() or 'nothing'}; its windows say {[x for x in said.splitlines() if re.search('allow|download|pressed', x, re.I)] or 'nothing about it'}")
    if (downloads / folder).is_dir():
        return downloads / folder, "Safari fetched and unpacked it"
    way = "Safari fetched it, Archive Utility unpacked it"
    copy = downloads / archive.name
    if not copy.is_file():
        way = "marked by hand as Safari does it, Archive Utility unpacked it"
        shutil.copy(archive, copy)
        subprocess.run(["/usr/bin/xattr", "-w", "com.apple.quarantine", f"0083;{int(time.time()):x};Safari;{str(uuid.uuid4()).upper()}", str(copy)], check=True)
    subprocess.run(["/usr/bin/open", "-a", "Archive Utility", str(copy)], check=False, timeout=30)
    end = time.time() + 40
    while time.time() < end and not (downloads / folder).is_dir():
        time.sleep(1)
    time.sleep(3)
    return downloads / folder, way


def downloaded(zips: Path, work: Path, keys: list[str]) -> None:
    if not MAC or "GITHUB_ACTIONS" not in os.environ:
        raise SystemExit("Only for GitHub's Mac: this uses Safari, the Downloads folder and the screen.")
    evidence = work / "evidence"
    evidence.mkdir(parents=True)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(zips)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    safari = True
    for key in keys:
        archive, folder, name = zips / PROGRAMS[key][0], PROGRAMS[key][1], PROGRAMS[key][2] + ".command"
        place, way = fetched(archive, folder, f"http://127.0.0.1:{server.server_port}/", evidence, safari)
        safari = way.startswith("Safari")  # what it could not do once it is not asked again
        launcher = place / name
        with zipfile.ZipFile(archive) as z:
            files = [i for i in z.infolist() if not i.is_dir()]
            same = all((place.parent / i.filename).is_file() and (place.parent / i.filename).read_bytes() == z.read(i) for i in files)
        check(f"{key}: a downloaded copy has the candidate's files", same and published().get(archive.name, (0, ""))[1] == hashlib.sha256(archive.read_bytes()).hexdigest(), f"{way}; {len(files)} files")
        if not same:
            continue
        marked = [i.filename for i in files if mark_of(place.parent / i.filename)]
        check(f"{key}: it is marked as downloaded, and the launcher may be run", launcher.as_posix().endswith(tuple(marked)) and os.access(launcher, os.X_OK), f"{len(marked)} of {len(files)} files marked: {mark_of(launcher)}")
        before = windows_there()
        opening = subprocess.Popen(["/usr/bin/open", str(launcher)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)  # comes back only when the message is answered
        message = message_of(before, 40)
        shot(evidence / f"{key}-what-macos-says.png")
        said = script(PARTS, message[1]) if message else ""
        # "Done", never "Move to Trash". If its button cannot be found by name, by its place: the left one at the bottom.
        if message and "pressed" not in script(PARTS, message[1], "Done"):
            script(CLICK_JS, message[2] + 0.27 * message[4], message[3] + message[5] - 31, language="JavaScript")
        time.sleep(2)
        gone = bool(message) and not any(w[1:] == message[1:] for w in windows_there())
        try:
            answer = opening.communicate(timeout=10)[0].strip()
        except subprocess.TimeoutExpired:
            opening.kill()
            answer = "still waiting"
        running = subprocess.run(["/usr/bin/pgrep", "-fl", "Setup_and_Run|bootstrap.py|scripts/main.py"], capture_output=True, text=True).stdout.strip()
        check(f"{key}: macOS stops it with a message, and nothing has started", message and gone and not running and launcher.is_file() and not (place / ".venv").exists(),
              {"message of": message and message[0], "says": said.splitlines() or "see the picture", "closed": gone, "open": answer[-120:], "running": running})
    # Where a person allows it. Only looked at.
    subprocess.run(["/usr/bin/open", "x-apple.systempreferences:com.apple.settings.PrivacySecurity.extension?Security"], check=False, timeout=30)
    time.sleep(10)
    shot(evidence / "privacy-and-security.png")
    said = [line for w in windows_there() if w[0] == "System Settings" for line in script(PARTS, w[1]).splitlines() if re.search(r"block|anyway|malware", line, re.I)]
    print("     Privacy & Security says:", said or "nothing that this script can read; see the picture")


# ------------------------------------------------------------------ commands
def programs(zips: Path, work: Path, keys: list[str]) -> None:
    for key in keys:
        program = Program(key, zips, work)
        program.extract()
        use(program, program.start(key, limit=600))
        alone(program)
        if MAC and key == keys[0]:
            opened_as_finder_does(program)


def no_python(zips: Path, work: Path, keys: list[str]) -> None:
    for number, key in enumerate(keys):
        program = Program(key, zips, work)
        program.extract()
        if number == 0:
            stopped = program.start("open", answer="3\n")
            text = stopped["printed"]
            check("no Python that fits: the launcher offers Homebrew and python.org, and Cancel stops it with what to do",
                  stopped["exit"] == 1 and "A compatible Python (3.11 - 3.14) was not found." in text and "Install Python 3.13 from https://www.python.org/downloads/macos/" in text and not (program.folder / ".venv").exists(),
                  [line for line in text.splitlines() if line.startswith("ERROR")])
            first = program.start(key, limit=600, answer="1\n")
            check("choosing Homebrew installs Python and goes on", "Using Python 3.13" in first["printed"] and "/opt/homebrew/" in str(first.get("python from")), first.get("python from"))
        else:
            first = program.start(key, limit=600)
        use(program, first)


def own_tests(work: Path) -> None:
    for key, (_, folder, _) in PROGRAMS.items():
        root = work / "My Programs" / folder
        if not root.is_dir():
            continue
        python = root / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")
        shutil.copytree(ROOT / "projects" / folder / "files" / "tests", root / "files" / "tests", dirs_exist_ok=True)
        (root / "files" / "run-temp").mkdir(exist_ok=True)
        subprocess.run([str(python), "-m", "pip", "install", "-q", "--disable-pip-version-check", PYTEST], check=True)
        r = subprocess.run([str(python), "-m", "pytest", "-q", "-rfs", "-p", "no:cacheprovider", "files/tests"], cwd=root, capture_output=True, text=True, errors="replace")
        (work / "evidence" / f"{key}-own-tests.log").write_text(r.stdout + r.stderr, encoding="utf-8")
        last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-300:]
        if r.returncode:
            print(r.stdout[-6000:])
        check(f"{key}: the program's own tests, in the environment that its launcher made", r.returncode == 0, last)


def main() -> int:
    command, rest = sys.argv[1], sys.argv[2:]
    if command == "tests":
        own_tests(Path(rest[0]).resolve())
    else:
        zips, work, keys = Path(rest[0]).resolve(), Path(rest[1]).resolve(), rest[2:] or list(PROGRAMS)
        if work.exists():
            raise SystemExit(f"{work} exists")
        {"programs": programs, "no-python": no_python, "downloaded": downloaded}[command](zips, work, keys)
    print(f"\n{len(table) - len(failed)} of {len(table)} checks passed" + ("; failed: " + "; ".join(failed) if failed else ""))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
            out.write(f"### {command}\n\n| | Check | |\n|---|---|---|\n" + "".join(f"| {a} | {b} | {c} |\n" for a, b, c in table) + "\n")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
