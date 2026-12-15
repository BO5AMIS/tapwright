"""`tapwright service install|uninstall|status` (1.10.0, plug and forget): Tapwright always on.

iOS asks for the passcode ("Enter iPhone Passcode for XCTest") only when a new test runner starts, and only once its last
consent is about 8 hours old; a runner kept running is never asked (serve.log 11-13 to 11-19). Every start of the daemon
starts a runner. So the daemon should start once, when the person logs on, and keep running: on Windows a Task Scheduler
task with a logon trigger runs `tapwright serve --keep-alive` with the serve flags given here, without a console window
(pythonw), at normal priority and with no time limit. Other systems get the launchd agent or systemd user unit to add.

The task is the person's own (interactive, least privilege), like a schedule's task (schedules.py). `--accounts` is
written into the task as an absolute path: the vault's passcode is read from that file by the daemon, never put into the
task. The flags are also saved in ~/.tapwright/service.json (SERVICE_FILE): a daemon that an agent's call starts later
(after `serve --stop`, or before the logon task ran) is started with them too (client.start_daemon), and `service status`
says when the running daemon was started without them (review R191 M4).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from xml.sax.saxutils import escape

from . import store
from .schedules import TASK_FOLDER, Runner, default_command, system_runner

TASK_NAME = f"{TASK_FOLDER}\\serve"
LABEL = "com.tapwright.serve"  # the launchd agent's label, and the systemd unit's name
START_WAIT = 30.0  # seconds `install` waits for the task's daemon to answer (a first start took about 13 s on the PC)
START_POLL = 0.5

# serve's flags a service may carry: (flag, takes a value, a file or folder whose path is made absolute)
SERVE_FLAGS = (("--apps", True, False), ("--dedicated", False, False), ("--phone", False, False),
               ("--accounts", True, True), ("--maps", True, True), ("--policy", True, True), ("--port", True, False),
               ("--address", True, False), ("--no-log", False, False), ("--brief", False, False),
               ("--no-hints", False, False), ("--no-dialog", False, False), ("--video", False, False),
               ("--settle-on-video", False, False), ("--restart-gate", True, False),
               ("--system-touches", True, False), ("--privacy", True, False))  # (the last two: 2.2.0)
FLAG_NAMES = frozenset(flag[2:].replace("-", "_") for flag, _, _ in SERVE_FLAGS)  # the dest names a saved service may hold
GATE_VALUES = ("on", "off")  # --restart-gate
CHOICES = {"system_touches": ("ask", "free"), "privacy": ("on", "off")}  # (2.2.0) serve's values for these
# (2.2.0) said by `service status` and `doctor` when the daemon runs (or the service will start it) with --privacy off
PRIVACY_OFF_LINE = ("Privacy: off (set by the phone's owner): notifications, Notification and Control Center, the lock "
                    "screen and system pills reach agents and their transcripts as they are.")


class ServiceError(ValueError):
    """Flags `serve` would refuse at every logon (silently, under pythonw): refused at install instead."""


def service_file() -> Path:
    return store.HOME / "service.json"


def serve_args(values: dict[str, object]) -> list[str]:
    """`serve --keep-alive` and the flags given (by their dest name: apps, accounts, no_log...), in a fixed order. A path
    is made absolute: the task starts in another folder. Raises ServiceError for what serve would refuse: --apps,
    --dedicated and --phone together, --settle-on-video without --video, a vault or policy file that isn't there, and a
    `%` in a value (Task Scheduler expands %NAME% in a task's arguments)."""
    chosen = [f for f in ("apps", "dedicated", "phone") if values.get(f)]
    if len(chosen) > 1:
        raise ServiceError(f"--{chosen[0]} and --{chosen[1]} can't be used together (serve takes one of --apps, "
                           "--dedicated, --phone)")
    if values.get("settle_on_video") and not values.get("video"):
        raise ServiceError("--settle-on-video needs --video")
    if values.get("restart_gate") is not None and values.get("restart_gate") not in GATE_VALUES:
        raise ServiceError(f"--restart-gate takes on or off, not {values.get('restart_gate')!r}")
    for name, allowed in CHOICES.items():
        if values.get(name) is not None and values.get(name) not in allowed:
            raise ServiceError(f"--{name.replace('_', '-')} takes {' or '.join(allowed)}, not {values.get(name)!r}")
    args = ["serve", "--keep-alive"]
    for flag, takes, path in SERVE_FLAGS:
        value = values.get(flag[2:].replace("-", "_"))
        if value is None or value is False:
            continue
        if not takes:
            args.append(flag)
            continue
        text = str(value)
        if path:
            resolved = Path(text).expanduser().resolve()
            if flag in ("--accounts", "--policy") and not resolved.is_file():
                raise ServiceError(f"{flag} {text}: no such file")
            text = str(resolved)
        if "%" in text:
            raise ServiceError(f"{flag} {text}: a value with % can't go into a logon task (Task Scheduler would read "
                               "%NAME% as a variable)")
        args += [flag, text]
    return args


def flags_from(values: dict[str, object]) -> dict[str, object]:
    """The serve flags among `values` (argparse's dest names), as `service install` saves them: only names serve takes
    (FLAG_NAMES), only the ones given, paths made absolute."""
    flags: dict[str, object] = {}
    for flag, takes, path in SERVE_FLAGS:
        name = flag[2:].replace("-", "_")
        value = values.get(name)
        if value is None or value is False:
            continue
        flags[name] = str(Path(str(value)).expanduser().resolve()) if path else (value if takes else True)
    return flags


def _legacy_flags(args: list[str]) -> dict[str, object]:
    """A service.json written before the flags were saved (`{"args": [...]}`, 1.10.0's first builds), read back into
    flags by SERVE_FLAGS: never run as it is (review R192 M2). Anything serve doesn't take is a ServiceError."""
    if args[:2] != ["serve", "--keep-alive"]:
        raise ServiceError("the saved command doesn't start with serve --keep-alive")
    table = {flag: takes for flag, takes, _ in SERVE_FLAGS}
    flags: dict[str, object] = {}
    rest = list(args[2:])
    while rest:
        flag = rest.pop(0)
        if flag not in table:
            raise ServiceError(f"{flag} is not a flag a service carries")
        if table[flag]:
            if not rest:
                raise ServiceError(f"{flag} has no value")
            flags[flag[2:].replace("-", "_")] = rest.pop(0)
        else:
            flags[flag[2:].replace("-", "_")] = True
    return flags


def saved_args() -> list[str] | None:
    """The serve command `service install` saved, rebuilt from its flags with serve_args (so every flag is one serve takes,
    and the vault and policy files are checked again): ["serve", "--keep-alive", ...]. None: no service file. Raises
    ServiceError when the file can't be used (unreadable, a flag serve doesn't take, a file that is gone): the caller
    says so in one line and starts a plain `serve` (review R192 M2)."""
    path = service_file()
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as e:
        raise ServiceError(f"{path} can't be read ({e.strerror or e})") from None
    try:
        data = json.loads(text)
    except ValueError:
        raise ServiceError(f"{path} isn't JSON") from None
    if not isinstance(data, dict):
        raise ServiceError(f"{path} isn't a service file")
    if isinstance(data.get("flags"), dict):
        flags = data["flags"]
    elif isinstance(data.get("args"), list) and all(isinstance(a, str) for a in data["args"]):
        flags = _legacy_flags(data["args"])
    else:
        raise ServiceError(f"{path} holds no flags")
    for name, value in flags.items():
        if name not in FLAG_NAMES:
            raise ServiceError(f"{name} is not a flag a service carries")
        if not isinstance(value, (str, bool, int)) or (isinstance(value, bool) and value is not True):
            raise ServiceError(f"{name}: {value!r} is not a flag's value")
    return serve_args(flags)


def _save(flags: dict[str, object]) -> None:
    path = service_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps({"flags": flags}), encoding="utf-8")
    os.replace(tmp, path)


def note(text: str) -> None:
    """One line in serve.log from outside the daemon (an automatic start that couldn't use the service's flags): the
    log the agent is pointed to. Best effort."""
    import datetime
    try:
        store.HOME.mkdir(parents=True, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]
        with open(store.HOME / "serve.log", "a", encoding="utf-8") as f:
            f.write(f"{stamp} WARNING tapwright: {text}\n")
    except OSError:
        pass


def _forget() -> None:
    try:
        service_file().unlink()
    except OSError:
        pass


def privacy_off(info: dict | None, saved: list[str] | None) -> bool:
    """(2.2.0) Does the running daemon say privacy off, or (none running) will the service's saved flags start it so?"""
    if info is not None:
        return info.get("privacy") == "off"
    if saved is not None and "--privacy" in saved[:-1]:
        return saved[saved.index("--privacy") + 1] == "off"
    return False


def flags_of(args: list[str]) -> dict:
    """What `status` compares between the service and the running daemon: --keep-alive, the vault file and (2.2.0
    round 3, review 220b L3) the owner's switches --privacy and --system-touches (serve's defaults when not given)."""
    def value(flag: str, default: str) -> str:
        return args[args.index(flag) + 1] if flag in args[:-1] else default
    accounts = args[args.index("--accounts") + 1] if "--accounts" in args[:-1] else None
    return {"keep_alive": "--keep-alive" in args, "accounts": accounts, "privacy": value("--privacy", "on"),
            "system_touches": value("--system-touches", "ask")}


def running_flags(info: dict) -> dict:
    """The running daemon's side of flags_of, from its serve info (an older daemon's info names no switch: the
    defaults)."""
    return {"keep_alive": info.get("keep_alive"), "accounts": info.get("accounts"),
            "privacy": info.get("privacy") or "on", "system_touches": info.get("system_touches") or "ask"}


class Service:
    """The always-on daemon's start at logon. `runner` runs `schtasks` (tests inject one); `platform`: sys.platform's.
    `running()` gives the running daemon's serve info (store.read_serve_info) when it answers, else None."""

    def __init__(self, runner: Runner | None = None, platform: str | None = None, command: list[str] | None = None,
                 running: Callable[[], dict | None] | None = None,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic) -> None:
        self.runner = runner or system_runner
        self.platform = platform or sys.platform
        self.command = command or default_command()
        self.running = running or _running_daemon
        self.sleep, self.clock = sleep, clock

    @property
    def windows(self) -> bool:
        return self.platform == "win32"

    def xml(self, args: list[str]) -> str:
        """The Task Scheduler definition: at this person's logon, hidden, normal priority (5; 7 would be below normal,
        and the daemon's tunnel is a TCP stack on its own event loop: review R191 M5), no time limit (the default 72 h
        would stop the daemon), restarted a few times if it fails, never a second copy (serve itself allows one)."""
        exe, *lead = self.command
        user = os.environ.get("USERDOMAIN", "") + ("\\" if os.environ.get("USERDOMAIN") else "") + \
            os.environ.get("USERNAME", "")
        who = f"<UserId>{escape(user)}</UserId>" if user.strip("\\") else ""
        return (
            '<?xml version="1.0" encoding="UTF-16"?>\n'
            '<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">'
            "<RegistrationInfo><Description>Tapwright: the daemon that owns the iPhone, started at logon and kept "
            "running, so its test runner (and iOS's consent to UI automation) is kept</Description></RegistrationInfo>"
            f"<Triggers><LogonTrigger><Enabled>true</Enabled>{who}</LogonTrigger></Triggers>"
            '<Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel>'
            "</Principal></Principals>"
            "<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>"
            "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>"
            "<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><AllowHardTerminate>true</AllowHardTerminate>"
            "<StartWhenAvailable>true</StartWhenAvailable><RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>"
            "<IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>"
            "<AllowStartOnDemand>true</AllowStartOnDemand><Enabled>true</Enabled><Hidden>true</Hidden>"
            "<RunOnlyIfIdle>false</RunOnlyIfIdle><WakeToRun>false</WakeToRun>"
            "<ExecutionTimeLimit>PT0S</ExecutionTimeLimit><Priority>5</Priority>"
            "<RestartOnFailure><Interval>PT1M</Interval><Count>3</Count></RestartOnFailure></Settings>"
            f'<Actions Context="Author"><Exec><Command>{escape(exe)}</Command>'
            f"<Arguments>{escape(subprocess.list2cmdline([*lead, *args]))}</Arguments></Exec></Actions></Task>")

    def install(self, args: list[str], flags: dict[str, object] | None = None) -> tuple[str, int]:
        """Create the logon task for `args` (serve_args of `flags`) and save `flags` for automatic starts. Elsewhere only
        the launchd or systemd text is printed and nothing is saved: no service is installed (review R192 L5)."""
        if not self.windows:
            return self.instructions(args), 0
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "serve.xml"
            path.write_text(self.xml(args), encoding="utf-16")
            code, out = self.runner(["schtasks", "/Create", "/TN", TASK_NAME, "/XML", str(path), "/F"])
        if code != 0:
            return f"Error: Task Scheduler refused the task ({out or f'schtasks exit {code}'})", 1
        _save(flags if flags is not None else _legacy_flags(args))
        said = [f'Task Scheduler task "{TASK_NAME}" created: `tapwright {subprocess.list2cmdline(args)}` starts at each '
                "logon, without a window, and keeps running. A daemon an agent starts uses the same flags."]
        if self.running() is not None:
            said.append("A daemon is running now; it keeps its flags until it stops (`tapwright serve --stop`; the next "
                        "start, by the task or by an agent, uses the service's).")
        else:
            code, out = self.runner(["schtasks", "/Run", "/TN", TASK_NAME])
            if code != 0:
                said.append(f"It starts at the next logon (starting it now didn't work: {out or f'schtasks exit {code}'}).")
            elif self._came_up():
                said.append("Started it now: the daemon answers.")
            else:
                # (the lead's phone check: a first start took about 13 s and came up) not a failure: it may still come
                said.append(f"Started the task; the daemon is still starting (no answer within {START_WAIT:.0f} s). "
                            "`tapwright service status` says when it runs; ~/.tapwright/serve.log has its log.")
        said.append("After the phone restarts, unlock it once and enter the passcode once more when it asks to allow UI "
                    "automation. A daemon restart (serve --stop, an upgrade) more than about 8 hours after the last "
                    "passcode entry asks once too, and a phone that locks needs the vault (--accounts) to be unlocked.")
        return "\n".join(said), 0

    def _came_up(self) -> bool:
        deadline = self.clock() + START_WAIT
        while True:
            if self.running() is not None:
                return True
            if self.clock() >= deadline:
                return False
            self.sleep(START_POLL)

    def uninstall(self) -> tuple[str, int]:
        if not self.windows:
            _forget()  # (a file an earlier build saved here)
            return self.removal(), 0
        code, out = self.runner(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"])
        if code == 0:
            _forget()
            self._drop_empty_folder()
            return (f'Removed the Task Scheduler task "{TASK_NAME}". A daemon that is running keeps running until '
                    "`tapwright serve --stop`."), 0
        if self.exists() is False:
            _forget()
            return "There was no Tapwright service task.", 0
        return f"Error: Task Scheduler couldn't remove \"{TASK_NAME}\" ({out or f'schtasks exit {code}'})", 1

    def _drop_empty_folder(self) -> None:
        """schtasks /Delete leaves the \\Tapwright folder; remove it when no task (a schedule's) is left in it (review
        R191 L7). Best effort: a folder left behind is harmless."""
        script = ("$s = New-Object -ComObject Schedule.Service; $s.Connect(); $root = $s.GetFolder('\\'); "
                  f"$f = $root.GetFolder('\\{TASK_FOLDER}'); "
                  f"if ($f.GetTasks(1).Count -eq 0 -and $f.GetFolders(0).Count -eq 0) {{ $root.DeleteFolder('{TASK_FOLDER}', 0) }}")
        try:
            self.runner(["powershell", "-NoProfile", "-NonInteractive", "-Command", script])
        except Exception:
            pass

    def exists(self) -> bool | None:
        if not self.windows:
            return None
        code, _ = self.runner(["schtasks", "/Query", "/TN", TASK_NAME])
        return code == 0

    def status(self) -> tuple[str, int]:
        task = self.exists()
        info = self.running()
        unusable = None
        try:
            saved = saved_args()
        except ServiceError as e:
            saved, unusable = None, str(e)
        if task is None:
            where = ("this system has no Task Scheduler: the launchd or systemd entry `tapwright service install` prints "
                     "starts it")
        else:
            where = f'the logon task "{TASK_NAME}" is {"installed" if task else "not installed"}'
        lines = [f"Service: {where}; the daemon is {'running' if info is not None else 'not running'}."]
        if privacy_off(info, saved):
            lines.append(PRIVACY_OFF_LINE)
        if unusable is not None:
            lines.append(f"The service's saved flags can't be used ({unusable}): automatic starts run a plain serve. Run "
                         "`tapwright service install` again with flags that work.")
        if info is not None and saved is not None:
            want, have = flags_of(saved), running_flags(info)
            if want != have:
                lines.append("The running daemon wasn't started with the service's flags (" + _differs(want, have) +
                             "): stop it with `tapwright serve --stop`; the next start (the task, or an agent's call) "
                             "uses them.")
        return "\n".join(lines), 0

    # -- other systems: what to add
    def instructions(self, args: list[str]) -> str:
        command = [*self.command, *args]  # this interpreter, not whatever `tapwright` comes first on PATH (R191 L6)
        if self.platform == "darwin":
            words = "".join(f"<string>{escape(a)}</string>" for a in command)
            # KeepAlive only on a failure: serve exits 0 when a daemon is already running, and a plain KeepAlive would
            # start it again every 10 s forever (R191 L6)
            return (f"Save this as ~/Library/LaunchAgents/{LABEL}.plist, then run: launchctl load "
                    f"~/Library/LaunchAgents/{LABEL}.plist\n"
                    '<?xml version="1.0" encoding="UTF-8"?>\n<plist version="1.0"><dict>'
                    f"<key>Label</key><string>{LABEL}</string><key>ProgramArguments</key><array>{words}</array>"
                    "<key>RunAtLoad</key><true/><key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>"
                    "</dict></plist>")
        line = " ".join(_quote(a) for a in command)
        return (f"Save this as ~/.config/systemd/user/{LABEL}.service, then run: systemctl --user enable --now "
                f"{LABEL}.service\n[Unit]\nDescription=Tapwright daemon\n\n[Service]\nExecStart={line}\nRestart=on-failure\n\n"
                "[Install]\nWantedBy=default.target")

    def removal(self) -> str:
        if self.platform == "darwin":
            return f"Run: launchctl unload ~/Library/LaunchAgents/{LABEL}.plist, then delete that file."
        return f"Run: systemctl --user disable --now {LABEL}.service, then delete ~/.config/systemd/user/{LABEL}.service."


def _differs(want: dict, have: dict) -> str:
    said = []
    if want["keep_alive"] != have["keep_alive"]:
        said.append("--keep-alive " + ("missing" if want["keep_alive"] else "extra"))
    if want["accounts"] != have["accounts"]:
        said.append("--accounts " + ("missing" if have["accounts"] is None else "another file"))
    for key in ("privacy", "system_touches"):  # (2.2.0 round 3, review 220b L3: the owner's switches)
        if want.get(key) != have.get(key):
            flag = "--" + key.replace("_", "-")
            said.append(f"{flag} {want.get(key)} saved, {have.get(key)} running")
    return ", ".join(said) or "different flags"


def _quote(word: str) -> str:
    """A word of a systemd ExecStart line: quoted with double quotes when it holds anything but plain characters, with
    systemd's own escapes for a literal `$` (`$$`: systemd expands ${NAME} inside quotes too; CodeRabbit, PR #23 cycle 1)
    and `%` (`%%`, a specifier)."""
    if word and all(c.isalnum() or c in "-_./:=,@" for c in word):
        return word
    word = word.replace("\\", "\\\\").replace('"', '\\"').replace("$", "$$").replace("%", "%%")
    return '"' + word + '"'


def _running_daemon() -> dict | None:
    from .client import healthy
    info = store.read_serve_info()
    return info if healthy(info) is not None else None
