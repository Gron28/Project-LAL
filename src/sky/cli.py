"""lal2 sky and lal2 ask."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import queue
import re
import shutil
import signal
import sys
import threading

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sky.session import STATE, WORKSPACE, Session


def show(event):
    kind = event["type"]
    if kind == "ready":
        where = "private desktop" if event["private"] else "your desktop"
        print(f"Sky ready · {event['model']['model']} · {where} · {'online' if event['online'] else 'offline'}")
    elif kind == "plan":
        print("Plan:\n" + "\n".join(f"  {i}. {step}" for i, step in enumerate(event["steps"], 1)))
    elif kind == "action":
        detail = {k: v for k, v in event.items() if k not in ("type", "time", "step", "thought", "action", "answer")}
        print(f"[{event['step']}] {event['action']} {json.dumps(detail, ensure_ascii=False) if detail else ''}\n    {event['thought'][:200]}")
    elif kind in ("result", "status", "denied"):
        print("    " + ("Not allowed: " if kind == "denied" else "") + event["text"][:400].replace("\n", "\n    "))
    elif kind == "script":
        print("    " + event["code"].strip()[:1200].replace("\n", "\n    "))
    elif kind == "look":
        print(f"    A fresh look at the picture: {event['looks_like']} Matches the request: {event['matches']}.")
    elif kind == "review":
        print("    Check: not complete yet. " + event["text"])
    elif kind == "finished":
        print(f"\n{event['outcome'].upper()} in {event['seconds']} s, {event['steps']} steps\n{event['answer']}")
        for path in event["files"]:
            print(f"  {Path(event['workspace']) / path}")
        print(f"  Record: {event['run']}")


def sky(args):
    workspace = Path(args.workspace).expanduser()
    workspace.mkdir(parents=True, exist_ok=True)
    for name in args.file:
        source = Path(name).expanduser()
        target = workspace / source.name
        if target.exists() and source.resolve() != target.resolve():
            raise SystemExit(f"{target} already exists; it was not overwritten")
        if source.resolve() != target.resolve():
            shutil.copy2(source, target)
    events = queue.Queue()
    interactive = sys.stdin.isatty() and not args.json
    session, presses = None, []

    def interrupt(number, _frame):
        presses.append(number)
        if session is None:
            return  # Still starting; checked below.
        session.send("stop")
        # The first Ctrl+C lets Sky report what it did. A closed terminal or a second Ctrl+C ends everything.
        if number != signal.SIGINT or len(presses) > 1:
            for each in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
                signal.signal(each, signal.SIG_IGN)
            raise KeyboardInterrupt

    for each in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(each, interrupt)
    code, given = 1, False
    session = Session(events.put, workspace=workspace, private=not args.here, online=args.online, watch=args.watch,
                      auto_deny=not interactive, steps=args.steps, minutes=args.minutes)
    try:
        while True:
            if presses and not given:
                print("Stopped before starting.")
                code = 130
                break
            event = events.get()
            print(json.dumps(event, ensure_ascii=False), flush=True) if args.json else show(event)
            if event["type"] == "ready":
                if not presses:
                    session.send("task", text=" ".join(args.task))
                    given = True
            elif event["type"] in ("approval", "question"):
                if event["type"] == "approval":
                    value = input(f"    Allow? {event['text']} [y/N] ").strip().lower() in ("y", "yes", "s", "si", "sí")
                else:
                    value = input(f"    {event['text']}\n    > ")
                session.send("reply", value=value)
            elif event["type"] == "finished":
                code = 0 if event["outcome"] == "completed" else 3
                break
            elif event["type"] in ("fatal", "closed"):
                print(event["text"], file=sys.stderr)
                break
    except (KeyboardInterrupt, EOFError):
        code = 130
    finally:
        session.close()
    return code


def laptop(args):
    """The agent itself talks over this connection; closing the connection ends it."""
    name = re.sub(r"[^\w-]", "-", args.laptop)[:40] or "laptop"
    folders = {"workspace": STATE / "laptops" / name, "home": STATE / "home", "runs": STATE / "runs"}
    for folder in folders.values():
        folder.mkdir(parents=True, exist_ok=True)
    STATE.chmod(0o700)
    command = [sys.executable, str(Path(__file__).with_name("agent.py")), "--laptop", name, "--steps", str(args.steps),
               "--minutes", str(args.minutes), *(["--online"] if args.online else [])]
    for key, folder in folders.items():
        command += ["--" + key, str(folder)]
    sys.stdout.flush()
    os.execv(sys.executable, command)


def ask(args):
    from sky.model import Model, ModelError, Stopped
    from sky.research import Research, markdown
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    emit = lambda kind, **data: print(data.get("text", ""), file=sys.stderr)
    try:
        STATE.mkdir(parents=True, exist_ok=True)
        # The same lock as Sky tasks: two model users at once would slow each other down severely.
        with open(STATE / "busy", "w") as turn:
            told = False
            while True:
                try:
                    fcntl.flock(turn, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if not told:
                        print("Waiting for another Sky task to finish.", file=sys.stderr)
                        told = True
                    if stop.wait(0.2):
                        raise Stopped()
            result = Research(Model(stop), stop, emit, args.online).answer(" ".join(args.question))
    except Stopped:
        return 130
    except ModelError as error:
        print(f"{error}\nSearch still works without a model: ./lal2 research --sources QUERY", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else markdown(result))
    return 0 if result["claims"] else 3


def main():
    parser = argparse.ArgumentParser(prog="lal2")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("sky", help="give Sky a task; without a task, open its window")
    one.add_argument("task", nargs="*")
    one.add_argument("--file", action="append", default=[], help="copy this file into the workspace first")
    one.add_argument("--workspace", default=str(WORKSPACE))
    one.add_argument("--here", action="store_true", help="work on your real desktop; asks before sensitive actions")
    one.add_argument("--watch", action="store_true", help="show the private desktop in a window")
    one.add_argument("--online", action="store_true", help="allow internet access for this session")
    one.add_argument("--laptop", metavar="NAME", help="used by the Windows client: work on the computer at the other end")
    one.add_argument("--steps", type=int, default=30)
    one.add_argument("--minutes", type=float, default=20)
    one.add_argument("--json", action="store_true")
    two = commands.add_parser("ask", help="answer a question with checked quotations")
    two.add_argument("question", nargs="+")
    two.add_argument("--online", action="store_true", help="also search the public web")
    two.add_argument("--json", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(line_buffering=True)
    try:
        if args.command == "ask":
            return ask(args)
        if args.laptop:
            return laptop(args)
        if not args.task:
            from sky.panel import main as panel
            return panel(args)
        return sky(args)
    except RuntimeError as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
