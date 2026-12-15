from agentforge.sandbox import extract_python, run_python

CASES = (
    {
        "task": "print a greeting",
        "code": "print('Hello, World!')\n",
        "stdout": "Hello, World!\n",
    },
    {
        "task": "print the sum of one and one",
        "code": "print(1 + 1)\n",
        "stdout": "2\n",
    },
    {
        "task": "run the fenced snippet",
        "code": "notes\n```python\nprint('from-fence')\n```\n",
        "stdout": "from-fence\n",
    },
)


def main() -> int:
    failed = 0
    for case in CASES:
        stdout, stderr = run_python(extract_python(case["code"]))
        ok = stdout == case["stdout"] and stderr == ""
        print(("pass: " if ok else "fail: ") + case["task"])
        print("stdout: " + stdout)
        print("stderr: " + stderr)
        if not ok:
            failed += 1
            print("expected stdout: " + case["stdout"])
    print(f"{len(CASES) - failed}/{len(CASES)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
