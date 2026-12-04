# -*- coding: utf-8 -*-
"""본 분석을 차례로 돌린다(VER=A). 로그: _실행로그.txt. 하위 스크립트가 실패하면 멈추고 0이 아닌 종료 코드로 끝난다."""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
os.chdir(HERE)
JOBS = [("37_전수격자.py", {}), ("41_RQ2_리프트구간.py", {}), ("46_IT세부직무_특화.py", {}),
        ("38_MRQAP_전수.py", {"STRATUM": "전체"}), ("38_MRQAP_전수.py", {"STRATUM": "IT"}), ("38_MRQAP_전수.py", {"STRATUM": "비IT"}),
        ("42_본문표.py", {})]
only = sys.argv[1:]
log = open(os.path.join(HERE, "_실행로그.txt"), "a", encoding="utf-8")
failed = 0
for f, env in JOBS:
    if only and f not in only:
        continue
    e = dict(os.environ, VER="A", PYTHONIOENCODING="utf-8", **env)
    t0 = time.time()
    log.write(f"시작 {f} {env} {time.strftime('%m-%d %H:%M:%S')}\n"); log.flush()
    r = subprocess.run([sys.executable, "-X", "utf8", f], capture_output=True, text=True, encoding="utf-8", errors="replace", env=e)
    log.write(f"끝 {f} {env} 코드 {r.returncode} {time.time() - t0:.0f}초\n{r.stdout[-2000:]}\n{r.stderr[-3000:]}\n"); log.flush()
    if r.returncode != 0:
        log.write("오류로 멈춤\n"); failed = 1; break
log.write(f"모두 끝 {time.strftime('%m-%d %H:%M:%S')}\n"); log.close()
sys.exit(failed)
