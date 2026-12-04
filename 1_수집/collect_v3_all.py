# -*- coding: utf-8 -*-
"""
사람인 채용공고 수집 v3: 게시일 구간별 요청(2026년 10월 3일 기준 자료)

■ v2(collect_v2_all.py)와 다른 점
  - 정렬을 sort=ud(수정일 역순)로 한다. sort=pd(게시일 역순)는 같은 초(대부분 자정 00:00:00)에 게시된 공고가
    수백~수천 건 몰린 구간에서 목록이 되풀이돼 그 뒤 공고를 받지 못한다. 수정 시각은 공고마다 거의 다르다.
  - 구간마다 받은 고유 공고를 API total과 맞춰 본다. 모자라면(total의 99.5% 미만, 2건 넘게) 그 구간을
    다른 정렬(ALT_SORT)로 한 번 더 받아 합친다. 한 쪽이 통째로 이미 받은 공고뿐이면 그 자리에서 멈추고 다시 받기로 넘긴다.
  - published_min과 published_max를 같은 값으로 주면 조건이 무시된다(전체 total이 옴). 그래서 구간 폭은 1초 이상으로 둔다.
  - 하루 상한 DAILY_CAP은 v2 일별 요청 파일의 같은 날 사용분까지 합쳐 센다.

■ 기준 시점
  첫 실행 시각(snapshot_end)까지 게시된 공고 가운데 수집 시점에 게재 중인 공고. 수집에 며칠이 걸리므로
  구간마다 받은 시각이 다르다(원본에 받은 시각을 남김).

실행: py -X utf8 collect_v3_all.py
      py -X utf8 collect_v3_all.py --mock     (가짜 서버로 흐름 시험. 실제 요청 없음, 임시 폴더 사용)
표:   py -X utf8 build_v2_table.py --v3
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

if sys.stdout is not None and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ACCESS_KEY = os.environ.get("SARAMIN_ACCESS_KEY", "")  # 사람인 오픈 API 키는 환경변수 SARAMIN_ACCESS_KEY로 넣는다(공개용에서 키를 지움)
API_URL = "https://oapi.saramin.co.kr/job-search"
FIELDS = "posting-date,expiration-date,keyword-code,count"
COUNT_PER_PAGE = 110
MAX_PER_WINDOW = 2200          # 구간 하나의 공고가 이보다 많으면 반으로 쪼갬(20쪽)
MIN_SPAN = 600                 # 10분보다 짧게는 쪼개지 않음(그래도 많으면 끝까지 받음)
MAX_REQUESTS_PER_RUN = 600     # 폭주 방지. 실제 중단은 code=4·DAILY_CAP
DAILY_CAP = int(os.environ.get("SARAMIN_V3_DAILY_CAP", 300))   # 하루 이 수집이 쓰는 상한. 오류·차단 응답도 셈
SHORT_TOL = (0.005, 2)         # 고유 공고가 total보다 이 비율·건수를 넘게 모자라면 다시 받기
FIRST_SORT = os.environ.get("SARAMIN_V3_FIRST_SORT", "ud")
ALT_SORT = "pd" if FIRST_SORT == "ud" else "ud"
SLEEP = 0.2
KST = datetime.timezone(datetime.timedelta(hours=9))

MOCK = "--mock" in sys.argv
HERE = os.path.dirname(os.path.abspath(__file__))
ONEDRIVE_OUT = os.path.join(os.path.dirname(HERE), "02_원자료", "전수v3_원본응답")
LOCAL = os.environ.get("SARAMIN_V3_DIR") or (
    tempfile.mkdtemp(prefix="saramin_v3_mock_") if MOCK
    else os.path.join(os.environ.get("LOCALAPPDATA", tempfile.gettempdir()), "saramin_v3"))
RAW_DIR = os.path.join(LOCAL, "raw")
STATE = os.path.join(LOCAL, "state.json")
LOG = os.path.join(LOCAL, "수집로그_v3.txt")
DAILY = os.path.join(LOCAL, "일별요청수_v3.json")
V2_DAILY = None if MOCK else os.path.join(os.environ.get("LOCALAPPDATA", ""), "saramin_v2", "일별요청수_v2.json")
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
    if path and os.path.exists(path):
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
    day = now_kst().strftime("%Y-%m-%d")
    n = 0
    for path in (DAILY, V2_DAILY):
        e = load_json(path, {}).get(day, {})
        n += e.get("ok", 0) + e.get("err", 0) + e.get("blocked", 0)
    return n


# ── HTTP (실제 / 가짜) ────────────────────────────────────────────────────────────
class FakeAPI:
    """흐름 시험용 가짜 서버. 일부 공고를 같은 자정 시각에 몰아 두고, sort=pd면 같은 시각 안 순서를
    요청마다 섞는다(실제 API에서 본 되풀이·누락을 흉내). sort=ud는 수정 시각이 모두 달라 순서가 고정."""

    def __init__(self, n=40000, limit=150, seed=1):
        rnd = random.Random(seed)
        end = int(now_kst().timestamp())
        self.jobs = []
        for i in range(n):
            age = int(rnd.expovariate(1 / (20 * 86400))) if rnd.random() < 0.97 else rnd.randint(0, 900 * 86400)
            pt = end - age
            if rnd.random() < 0.15:   # 자정 몰림
                pt = pt - (pt + 9 * 3600) % 86400
            self.jobs.append({"id": str(10_000_000 + i), "posting-timestamp": str(pt),
                              "modification-timestamp": str(pt + rnd.randint(1, 10 ** 6)),
                              "position": {"title": "공고 %d" % i}})
        self.limit, self.used, self.rnd = limit, 0, rnd

    def get(self, params):
        self.used += 1
        if self.used > self.limit:
            return {"code": 4, "message": "일일 최대 요청 가능 횟수가 초과되었습니다."}
        a, b = int(params["published_min"]), int(params["published_max"])
        sel = [j for j in self.jobs if a <= int(j["posting-timestamp"]) <= b]
        if params["sort"] == "pd":
            sel.sort(key=lambda j: (-int(j["posting-timestamp"]), self.rnd.random()))
        else:
            sel.sort(key=lambda j: -int(j["modification-timestamp"]))
        s, c = int(params["start"]), int(params["count"])
        return {"jobs": {"count": len(sel[s * c:(s + 1) * c]), "start": s, "total": str(len(sel)),
                         "job": sel[s * c:(s + 1) * c]}}


_fake = FakeAPI(n=int(os.environ.get("SARAMIN_V3_MOCK_N", 40000)),
                limit=int(os.environ.get("SARAMIN_V3_MOCK_LIMIT", 150))) if MOCK else None
_session = None
_used = 0


def fetch(a, b, page, sort):
    global _used, _session
    if _used >= MAX_REQUESTS_PER_RUN:
        raise RunBudget("실행 예산 %d회 소진" % MAX_REQUESTS_PER_RUN)
    if used_today() >= DAILY_CAP:
        raise RunBudget("오늘 사용 상한 %d회 도달" % DAILY_CAP)
    _used += 1
    params = {"access-key": ACCESS_KEY, "published_min": a, "published_max": b, "count": COUNT_PER_PAGE,
              "start": page, "sort": sort, "fields": FIELDS}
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
            "first_sort": FIRST_SORT, "pending": wins, "current": None, "done": [], "finished": False,
            "raw_files": []}


def raw_writer(state):
    name = "raw_%s.jsonl.gz" % now_kst().strftime("%Y%m%d_%H%M%S")
    state["raw_files"].append(name)
    return gzip.open(os.path.join(RAW_DIR, name), "at", encoding="utf-8"), name


def write_page(fh, a, b, page, sort, jobs):
    fh.write(json.dumps({"fetched_at": now_kst().strftime("%Y-%m-%d %H:%M:%S"), "window": [a, b], "page": page,
                         "sort": sort, "total": jobs.get("total"), "job": jobs.get("job", [])},
                        ensure_ascii=False) + "\n")
    fh.flush()


def ts(x):
    return datetime.datetime.fromtimestamp(x, KST).strftime("%m-%d %H:%M")


def short(cur):
    miss = cur["total"] - len(cur["ids"])
    return miss > max(SHORT_TOL[1], cur["total"] * SHORT_TOL[0])


def finish_window(state, cur):
    """구간을 끝낸다. 고유 공고가 모자라고 아직 한 번만 받았으면 다른 정렬로 다시 받는다(받은 id는 합침)."""
    if short(cur) and cur["attempt"] == 1:
        log("  구간 %s~%s 고유 %d / total %d — %s로 다시 받음" % (
            ts(cur["a"]), ts(cur["b"]), len(cur["ids"]), cur["total"], ALT_SORT))
        cur.update({"attempt": 2, "sort": ALT_SORT, "next_page": 0, "rows": 0})
        return
    done = {k: cur[k] for k in ("a", "b", "total", "attempt")}
    done["uniq"], done["pages"] = len(cur["ids"]), cur["pages"]
    if short(cur):
        log("  구간 %s~%s 두 번 받아도 고유 %d / total %d — 남김" % (ts(cur["a"]), ts(cur["b"]), len(cur["ids"]),
                                                          cur["total"]))
    state["done"].append(done)
    state["current"] = None


def run():
    state = load_json(STATE, None) or initial_state()
    if state["finished"]:
        log("수집 완료 상태 — 할 일 없음 (build_v2_table.py --v3 로 표 만들기)")
        return state
    log("#### 실행 시작 — 남은 구간 %d개, 진행 중 %s, 끝난 구간 %d개, 오늘 이미 쓴 요청 %d" % (
        len(state["pending"]), bool(state["current"]), len(state["done"]), used_today()))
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
                jobs = fetch(a, b, 0, FIRST_SORT)
                total = int(jobs.get("total") or 0)
                if total > MAX_PER_WINDOW and (b - a) > MIN_SPAN:
                    mid = (a + b) // 2
                    state["pending"] = [[mid, b], [a, mid]] + state["pending"][1:]
                    write_page(fh, a, b, 0, FIRST_SORT, jobs)   # 쪼개기 전 첫 쪽도 보관(중복은 표 만들 때 제거)
                    save_json(STATE, state)
                    continue
                state["pending"].pop(0)
                write_page(fh, a, b, 0, FIRST_SORT, jobs)
                got = jobs.get("job", [])
                cur = state["current"] = {"a": a, "b": b, "sort": FIRST_SORT, "attempt": 1, "next_page": 1,
                                          "total": total, "rows": len(got), "pages": 1,
                                          "ids": sorted({str(j["id"]) for j in got})}
                if len(got) < COUNT_PER_PAGE or len(got) >= total:
                    finish_window(state, cur)
                save_json(STATE, state)
            else:
                a, b, p, sort = cur["a"], cur["b"], cur["next_page"], cur["sort"]
                jobs = fetch(a, b, p, sort)
                write_page(fh, a, b, p, sort, jobs)
                got = jobs.get("job", [])
                seen = set(cur["ids"])
                new = {str(j["id"]) for j in got} - seen
                cur["ids"] = sorted(seen | new)
                cur["rows"] += len(got)
                cur["pages"] += 1
                cur["next_page"] = p + 1
                repeat_page = len(got) == COUNT_PER_PAGE and not new and cur["attempt"] == 1
                if repeat_page:
                    log("  구간 %s~%s %d쪽이 모두 이미 받은 공고 — 목록 되풀이로 보고 멈춤" % (ts(a), ts(b), p))
                if len(got) < COUNT_PER_PAGE or cur["rows"] >= cur["total"] or repeat_page:
                    finish_window(state, cur)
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
    uniq = sum(d["uniq"] for d in state["done"])
    tot = sum(d["total"] for d in state["done"])
    log("이번 실행 요청 %d회 | 끝난 구간 %d개(고유 %d / total %d) | 남은 구간 %d개%s" % (
        _used, len(state["done"]), uniq, tot, len(state["pending"]) + (1 if state["current"] else 0),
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
