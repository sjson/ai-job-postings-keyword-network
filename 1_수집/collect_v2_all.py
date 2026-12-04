# -*- coding: utf-8 -*-
r"""
사람인 채용공고 수집 v2: 게시일 구간별 요청, 모든 필드와 원본 응답 보관(2026년 9월 28일 기준 자료)

■ 방식
  - 게시일 구간(published_min, published_max)으로 나눠 받는다.
    구간 하나에 공고가 MAX_PER_WINDOW(2,200 = 20쪽)를 넘으면 반으로 쪼개 받는다.
  - 모든 필드를 받는다: fields=posting-date,expiration-date,keyword-code,count
    (연봉, 지원자 수, 조회수, 마감 유형, 공고 상태, 코드값, 경력 최소와 최대, 기업 링크까지)
  - 원본 응답(JSON)을 그대로 gzip으로 보관한다. 표는 build_v2_table.py가 원본에서 만든다.
  - 수집 중에는 로컬 폴더(%LOCALAPPDATA%\saramin_v2)에 쓰고, 실행이 끝날 때마다 결과 폴더로 복사한다.

■ 기준 시점
  첫 실행 시각(snapshot_end)까지 게시된 공고 가운데 수집 시점에 게재 중인 공고. 수집에 여러 날이 걸리므로
  구간마다 받은 시각이 다르다(원본에 받은 시각을 남김).

■ 일일 요청
  이 수집은 하루 DAILY_CAP회까지만 요청한다. 상한에 닿거나 code=4를 받으면 저장하고 멈췄다가 다음 실행에서 이어받는다.

실행: py -X utf8 collect_v2_all.py
      py -X utf8 collect_v2_all.py --mock     (가짜 서버로 흐름 시험. 실제 요청 없음, 임시 폴더 사용)
"""
import datetime
import gzip
import json
import os
import random
import shutil
import sys
import tempfile
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace") if hasattr(sys.stdout, "reconfigure") else None

ACCESS_KEY = os.environ.get("SARAMIN_ACCESS_KEY", "")  # 사람인 오픈 API 키는 환경변수 SARAMIN_ACCESS_KEY로 넣는다(공개용에서 키를 지움)
API_URL = "https://oapi.saramin.co.kr/job-search"
FIELDS = "posting-date,expiration-date,keyword-code,count"
COUNT_PER_PAGE = 110
MAX_PER_WINDOW = 2200          # 구간 하나의 공고가 이보다 많으면 반으로 쪼갬(20쪽)
MIN_SPAN = 600                 # 10분보다 짧게는 쪼개지 않음(그래도 많으면 끝까지 받음)
MAX_REQUESTS_PER_RUN = 600     # 폭주 방지. 실제 중단은 code=4
DAILY_CAP = 300                # 하루 이 수집이 쓰는 상한. 오류·차단 응답도 셈
SLEEP = 0.2
KST = datetime.timezone(datetime.timedelta(hours=9))

MOCK = "--mock" in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
ONEDRIVE_OUT = os.path.join(os.path.dirname(HERE), "02_원자료", "전수v2_원본응답")
LOCAL = os.environ.get("SARAMIN_V2_DIR") or (
    tempfile.mkdtemp(prefix="saramin_v2_mock_") if MOCK
    else os.path.join(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()), "saramin_v2"))
RAW_DIR = os.path.join(LOCAL, "raw")
STATE = os.path.join(LOCAL, "state.json")
LOG = os.path.join(LOCAL, "수집로그_v2.txt")
DAILY = os.path.join(LOCAL, "일별요청수_v2.json")
os.makedirs(RAW_DIR, exist_ok=True)


class DailyLimit(Exception):
    pass


class RunBudget(Exception):
    pass


def now_kst():
    return datetime.datetime.now(KST)


def log(msg):
    line = "%s %s" % (now_kst().strftime("%m-%d %H:%M:%S"), msg)
    print(line)
    with open(LOG, "a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def save_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


def count_request(kind):
    d = load_json(DAILY, {})
    day = now_kst().strftime("%Y-%m-%d")
    e = d.setdefault(day, {"ok": 0, "blocked": 0, "err": 0})
    e[kind] = e.get(kind, 0) + 1
    if kind == "blocked" and "limit_at" not in e:
        e["limit_at"], e["limit_time"] = e["ok"], now_kst().strftime("%H:%M:%S")
    save_json(DAILY, d)


def used_today():
    e = load_json(DAILY, {}).get(now_kst().strftime("%Y-%m-%d"), {})
    return e.get("ok", 0) + e.get("err", 0) + e.get("blocked", 0)


# ── HTTP (실제 / 가짜) ────────────────────────────────────────────────────────────
class FakeAPI:
    """흐름 시험용 가짜 서버: 공고 게시 시각을 최근일수록 많게 만들고, 하루 한도도 흉내 낸다."""

    def __init__(self, n=40000, limit=150, seed=1):
        rnd = random.Random(seed)
        end = int(now_kst().timestamp())
        self.jobs = []
        for i in range(n):
            age = int(rnd.expovariate(1 / (20 * 86400))) if rnd.random() < 0.97 else rnd.randint(0, 900 * 86400)
            self.jobs.append({"id": str(10_000_000 + i), "posting-timestamp": str(end - age),
                              "position": {"title": "공고 %d" % i}})
        self.jobs.sort(key=lambda j: -int(j["posting-timestamp"]))
        self.limit, self.used = limit, 0

    def get(self, params):
        self.used += 1
        if self.used > self.limit:
            return {"code": 4, "message": "일일 최대 요청 가능 횟수가 초과되었습니다."}
        a, b = int(params["published_min"]), int(params["published_max"])
        sel = [j for j in self.jobs if a <= int(j["posting-timestamp"]) <= b]
        s, c = int(params["start"]), int(params["count"])
        return {"jobs": {"count": len(sel[s * c:(s + 1) * c]), "start": s, "total": str(len(sel)),
                         "job": sel[s * c:(s + 1) * c]}}


_fake = FakeAPI(n=int(os.environ.get("SARAMIN_V2_MOCK_N", 40000)),
                limit=int(os.environ.get("SARAMIN_V2_MOCK_LIMIT", 150))) if MOCK else None
_session = None
_used = 0


def fetch(a, b, page):
    global _used, _session
    if _used >= MAX_REQUESTS_PER_RUN:
        raise RunBudget("실행 예산 %d회 소진" % MAX_REQUESTS_PER_RUN)
    if used_today() >= DAILY_CAP:
        raise RunBudget("오늘 사용 상한 %d회 도달" % DAILY_CAP)
    _used += 1
    params = {"access-key": ACCESS_KEY, "published_min": a, "published_max": b, "count": COUNT_PER_PAGE,
              "start": page, "sort": "pd", "fields": FIELDS}
    last = None
    for attempt in range(4):
        if used_today() >= DAILY_CAP:
            raise RunBudget("오늘 사용 상한 %d회 도달" % DAILY_CAP)
        try:
            if MOCK:
                data = _fake.get(params)
            else:
                import requests
                _session = _session or requests.Session()
                data = _session.get(API_URL, params=params, timeout=40).json()
            if str(data.get("code", "")) == "4":
                count_request("blocked")
                raise DailyLimit(data.get("message", "일일 한도 초과"))
            if "jobs" not in data:
                raise RuntimeError("응답에 jobs 없음: %s" % str(data)[:200])
            count_request("ok")
            return data["jobs"]
        except DailyLimit:
            raise
        except Exception as exc:
            count_request("err")
            last = exc
            time.sleep(1.5 * (attempt + 1) if not MOCK else 0)
    raise RuntimeError("4회 재시도 실패: %s" % last)


# ── 상태 ────────────────────────────────────────────────────────────────────────
def initial_state():
    end = int(now_kst().timestamp())
    day = 86400
    wins = []
    # 최근 90일은 하루 단위, 그 이전은 한 덩어리(오래된 상시채용 공고) — 많으면 알아서 쪼개짐
    t = end
    for _ in range(90):
        wins.append([t - day, t])
        t -= day
    wins.append([int(datetime.datetime(2000, 1, 1, tzinfo=KST).timestamp()), t])
    return {"snapshot_end": end, "snapshot_end_kst": now_kst().strftime("%Y-%m-%d %H:%M"),
            "pending": wins, "current": None, "done": [], "finished": False, "raw_files": []}


def raw_writer(state):
    name = "raw_%s.jsonl.gz" % now_kst().strftime("%Y%m%d_%H%M%S")
    state["raw_files"].append(name)
    return gzip.open(os.path.join(RAW_DIR, name), "at", encoding="utf-8"), name


def write_page(fh, a, b, page, jobs):
    fh.write(json.dumps({"fetched_at": now_kst().strftime("%Y-%m-%d %H:%M:%S"), "window": [a, b], "page": page,
                         "total": jobs.get("total"), "job": jobs.get("job", [])}, ensure_ascii=False) + "\n")
    fh.flush()


def ts(x):
    return datetime.datetime.fromtimestamp(x, KST).strftime("%m-%d %H:%M")


def run():
    state = load_json(STATE, None) or initial_state()
    if state["finished"]:
        log("수집 완료 상태 — 할 일 없음 (build_v2_table.py로 표 만들기)")
        return state
    log("#### 실행 시작 — 남은 구간 %d개, 진행 중 %s, 끝난 구간 %d개" % (
        len(state["pending"]), bool(state["current"]), len(state["done"])))
    fh, name = raw_writer(state)
    save_json(STATE, state)
    stopped = None
    try:
        while True:
            cur = state["current"]
            if cur is None:
                if not state["pending"]:
                    state["finished"] = True
                    log("모든 구간 완료")
                    break
                a, b = state["pending"][0]
                jobs = fetch(a, b, 0)
                total = int(jobs.get("total") or 0)
                if total > MAX_PER_WINDOW and (b - a) > MIN_SPAN:
                    mid = (a + b) // 2
                    state["pending"] = [[mid, b], [a, mid]] + state["pending"][1:]
                    write_page(fh, a, b, 0, jobs)      # 쪼개기 전 첫 쪽도 보관(중복은 표 만들 때 제거)
                    save_json(STATE, state)
                    continue
                state["pending"].pop(0)
                write_page(fh, a, b, 0, jobs)
                got = len(jobs.get("job", []))
                state["current"] = {"a": a, "b": b, "next_page": 1, "total": total, "rows": got}
                if got < COUNT_PER_PAGE or got >= total:
                    state["done"].append(state["current"])
                    state["current"] = None
                save_json(STATE, state)
            else:
                a, b, p = cur["a"], cur["b"], cur["next_page"]
                jobs = fetch(a, b, p)
                write_page(fh, a, b, p, jobs)
                got = len(jobs.get("job", []))
                cur["rows"] += got
                cur["next_page"] = p + 1
                if got < COUNT_PER_PAGE or cur["rows"] >= cur["total"]:
                    state["done"].append(cur)
                    state["current"] = None
                save_json(STATE, state)
            if not MOCK:
                time.sleep(SLEEP)
    except (DailyLimit, RunBudget) as exc:
        stopped = str(exc)
    except Exception as exc:
        stopped = "오류: %s" % exc
    finally:
        fh.close()
        save_json(STATE, state)
    rows = sum(d["rows"] for d in state["done"])
    log("이번 실행 요청 %d회 | 끝난 구간 %d개(받은 행 %d) | 남은 구간 %d개%s" % (
        _used, len(state["done"]), rows, len(state["pending"]) + (1 if state["current"] else 0),
        (" | 중단: " + stopped) if stopped else ""))
    return state


def sync_to_onedrive():
    """로컬 결과를 OneDrive로 복사(바뀐 파일만)."""
    if MOCK:
        return
    os.makedirs(os.path.join(ONEDRIVE_OUT, "raw"), exist_ok=True)
    pairs = [(os.path.join(RAW_DIR, f), os.path.join(ONEDRIVE_OUT, "raw", f)) for f in os.listdir(RAW_DIR)]
    pairs += [(p, os.path.join(ONEDRIVE_OUT, os.path.basename(p))) for p in (STATE, LOG, DAILY) if os.path.exists(p)]
    for s, d in pairs:
        if not os.path.exists(d) or os.path.getsize(d) != os.path.getsize(s) or os.path.getmtime(d) < os.path.getmtime(s):
            shutil.copy2(s, d)


if __name__ == "__main__":
    st = run()
    try:
        sync_to_onedrive()
    except Exception as exc:
        log("OneDrive 복사 실패(다음 실행에서 다시 복사): %s" % exc)
    if MOCK:
        print("MOCK_DIR=" + LOCAL)
