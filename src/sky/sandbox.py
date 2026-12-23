"""Process isolation shared by scripts and by the agent's own desktop.

A sandboxed process sees the system read-only, a private home, and one writable
workspace. It has no network unless the caller explicitly allows it.
"""
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import stat
import subprocess
import threading
import time

OUTPUT_LIMIT = 200_000


# With internet access a program shares this computer's network, where other local services and the owner's screen can
# also be reached. The kernel's Landlock rules leave only ordinary web ports and no abstract sockets from outside.
GUARD = r"""
import ctypes, os, struct, sys
libc = ctypes.CDLL(None, use_errno=True)
def call(number, *args):
    result = libc.syscall(ctypes.c_long(number), *args)
    if result < 0:
        sys.exit("Internet access was refused because it could not be limited: " + os.strerror(ctypes.get_errno()))
    return result
rules = ctypes.create_string_buffer(struct.pack("QQQ", 0, 2, 1), 24)
handle = call(444, rules, ctypes.c_size_t(24), ctypes.c_uint(0))
for port in (80, 443):
    rule = ctypes.create_string_buffer(struct.pack("QQ", 2, port), 16)
    call(445, ctypes.c_int(handle), ctypes.c_int(2), rule, ctypes.c_uint(0))
call(446, ctypes.c_int(handle), ctypes.c_uint(0))
os.close(handle)
os.execvp(sys.argv[1], sys.argv[1:])
"""


def guarded(command, network):
    return ["/usr/bin/python3", "-I", "-c", GUARD, *command] if network else list(command)


# The workspace and the private home belong to programs that are not trusted. A link they leave there could point at one
# of the owner's files, so the host itself opens nothing in them without these three functions.

def _parent(base, name):
    parts = Path(name).parts
    if not parts or Path(name).is_absolute() or ".." in parts:
        raise OSError(f"{name} is not a path inside the folder")
    handle = os.open(base, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts[:-1]:
            try:
                if part.startswith(".") and stat.S_ISLNK(os.lstat(part, dir_fd=handle).st_mode):
                    os.unlink(part, dir_fd=handle)
                os.mkdir(part, dir_fd=handle)
            except FileNotFoundError:
                try:
                    os.mkdir(part, dir_fd=handle)
                except FileExistsError:
                    pass  # Another session made it at the same moment.
            except FileExistsError:
                pass
            deeper = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=handle)
            os.close(handle)
            handle = deeper
    except BaseException:
        os.close(handle)
        raise
    return handle, parts[-1]


def put(base, name, data):
    """Write a file inside base. A link with that name is replaced, never followed."""
    handle, last = _parent(base, name)
    temporary = f".sky-{secrets.token_hex(6)}"
    try:
        target = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=handle)
        with open(target, "wb") as output:
            output.write(data.encode() if isinstance(data, str) else data)
        try:
            os.replace(temporary, last, src_dir_fd=handle, dst_dir_fd=handle)
        except OSError:
            os.unlink(temporary, dir_fd=handle)
            raise
    finally:
        os.close(handle)


def take(base, name, limit=-1):
    """Read an ordinary file inside base, never through a link."""
    handle, last = _parent(base, name)
    try:
        source = os.open(last, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=handle)
        with open(source, "rb") as data:
            if not stat.S_ISREG(os.fstat(source).st_mode):
                raise OSError(f"{name} is not an ordinary file")
            return data.read(limit)
    finally:
        os.close(handle)


def drop(base, name):
    """Delete a file, link or folder inside base; nothing happens when it does not exist."""
    handle, last = _parent(base, name)
    try:
        if stat.S_ISDIR(os.lstat(last, dir_fd=handle).st_mode):
            shutil.rmtree(last, dir_fd=handle)
        else:
            os.unlink(last, dir_fd=handle)
    except FileNotFoundError:
        pass
    finally:
        os.close(handle)


def bwrap(workspace, home, *, network=False, binds=(), readonly=(), env=None):
    args = ["bwrap", "--die-with-parent", "--new-session", "--unshare-user", "--unshare-pid",
            "--unshare-ipc", "--unshare-uts", "--ro-bind", "/", "/", "--dev", "/dev",
            "--dev-bind-try", "/dev/dri", "/dev/dri", "--proc", "/proc"]
    if not network:
        args.append("--unshare-net")
    # Hide personal files, other volumes, logs, and every socket of the system and of the owner's session.
    for hidden in ("/tmp", "/var/tmp", "/home", "/root", "/mnt", "/media", "/run", "/var/log", "/var/mail", "/var/crash",
                   "/var/spool"):
        if os.path.isdir(hidden) and not os.path.islink(hidden):
            args += ["--tmpfs", hidden]
    if network:
        args += ["--ro-bind-try", "/run/systemd/resolve/stub-resolv.conf", "/run/systemd/resolve/stub-resolv.conf"]
    args += ["--bind", str(home), "/home/sky", "--bind", str(workspace), "/home/sky/work"]
    for source, target in binds:
        args += ["--bind", str(source), str(target)]
    for source, target in readonly:
        args += ["--ro-bind", str(source), str(target)]
    args += ["--chdir", "/home/sky/work", "--clearenv"]
    base = {"HOME": "/home/sky", "PATH": "/usr/local/bin:/usr/bin:/bin:/usr/games",
            "LANG": os.environ.get("LANG", "C.UTF-8"), "USER": "sky", "WORK": "/home/sky/work",
            "XDG_CONFIG_HOME": "/home/sky/.config", "XDG_CACHE_HOME": "/home/sky/.cache",
            "XDG_DATA_HOME": "/home/sky/.local/share", **(env or {})}
    for key, value in base.items():
        args += ["--setenv", key, str(value)]
    return args


def kill_group(process):
    if process.poll() is None:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def running():
    """Threads of this user. Linux counts all of them against one limit, so a fixed one fails when many programs are open."""
    total = 0
    for folder in Path("/proc").iterdir():
        try:
            if folder.name.isdigit() and folder.stat().st_uid == os.getuid():
                total += int(re.search(r"^Threads:\s*(\d+)", (folder / "status").read_text(), re.M).group(1))
        except (OSError, AttributeError):
            pass  # it ended meanwhile
    return total


def run(command, workspace, home, *, timeout=180, stop=None, network=False, env=None):
    """Run one command. Returns (exit status or None, combined output)."""
    # A limit on address space breaks GPU programs, so memory is bounded per scope if possible.
    limited = ["prlimit", f"--nproc={running() + 1024}", "--fsize=4294967296", "--core=0"]
    process = subprocess.Popen(
        limited + bwrap(workspace, home, network=network, env=env) + ["--", *guarded(command, network)],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    chunks, size = [], 0

    def read():
        nonlocal size
        for chunk in iter(lambda: process.stdout.read1(65536), b""):
            size += len(chunk)
            chunks.append(chunk)
            while size > OUTPUT_LIMIT and len(chunks) > 1:
                size -= len(chunks.pop(0))

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    deadline, note = time.monotonic() + timeout, ""
    while process.poll() is None:
        if stop is not None and stop.is_set():
            note = "\n[stopped by the user]"
        elif time.monotonic() > deadline:
            note = f"\n[stopped after {timeout} s]"
        if note:
            kill_group(process)
            process.wait()
            break
        time.sleep(0.05)
    reader.join(2)
    if not reader.is_alive():
        process.stdout.close()
    text = b"".join(chunks).decode("utf-8", "replace")
    return (None if note else process.returncode), text + note


def files(workspace, limit=100_000):
    """Relative path -> (size, mtime) for visible files."""
    found = {}
    base = Path(workspace)
    for directory, names, entries in os.walk(base):
        names[:] = sorted(name for name in names if not name.startswith("."))
        for name in sorted(entries):
            path = Path(directory) / name
            if name.startswith(".") or path.is_symlink():
                continue
            try:
                info = path.lstat()
            except OSError:
                continue
            found[str(path.relative_to(base))] = (info.st_size, info.st_mtime_ns)
            if len(found) >= limit:
                return found
    return found
