import sys

if __name__ == "__main__":
    if "--selftest" in sys.argv:
        from wspstaff.selftest import run_selftest
        i = sys.argv.index("--selftest")
        sys.exit(run_selftest(sys.argv[i + 1] if len(sys.argv) > i + 1 else None))
    from wspstaff.app import run
    sys.exit(run())
