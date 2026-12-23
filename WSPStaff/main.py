import sys

if __name__ == "__main__":
    if "--selftest" in sys.argv:
        from wspstaff.selftest import run_selftest
        i = sys.argv.index("--selftest")
        sys.exit(run_selftest(sys.argv[i + 1] if len(sys.argv) > i + 1 else None))
    if "--selftest-pdf" in sys.argv:             # a part of the self-test, started by it
        from wspstaff.selftest import run_pdf_part
        sys.exit(run_pdf_part(sys.argv[sys.argv.index("--selftest-pdf") + 1]))
    from wspstaff.app import run
    sys.exit(run())
