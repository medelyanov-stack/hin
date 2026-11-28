"""Проверки сервера: python tests/run.py. Код возврата 1, если хоть одна не прошла."""
import subprocess, sys, os
here = os.path.dirname(os.path.abspath(__file__))
rs = [subprocess.run([sys.executable, os.path.join(here, f)], capture_output=True, text=True) for f in ("test_server.py", "test_subs.py", "test_pets.py")]
out = "\n".join(x.stdout + x.stderr for x in rs)
class r: returncode = max(x.returncode for x in rs)
bad = [l for l in out.splitlines() if l.startswith("FAIL")]
print("\n".join(bad) if bad or r.returncode else "")
if r.returncode: print(out[-2500:])
print("пройдено:", sum(l.startswith("PASS") for l in out.splitlines()), "ошибок:", len(bad))
sys.exit(1 if bad or r.returncode else 0)
