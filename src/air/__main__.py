"""python -m air"""
import signal
import sys


def main():
    if sys.version_info < (3, 11):
        print("LAL Air needs Python 3.11 or newer; this is " + sys.version.split()[0], file=sys.stderr)
        return 3
    if sys.argv[1:2] == ["install"] and all(word.startswith("--") for word in sys.argv[2:3]):       # “air install Blender” is a wish
        from air.install import main
        return main(sys.argv[2:])
    signal.signal(signal.SIGINT, signal.SIG_DFL)            # Ctrl+C while it loads ends it, without a page about the inside of Python
    from air.cli import main
    signal.signal(signal.SIGINT, signal.default_int_handler)
    return main()


if __name__ == "__main__":
    sys.exit(main())
