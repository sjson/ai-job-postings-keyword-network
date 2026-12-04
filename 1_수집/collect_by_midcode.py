# -*- coding: utf-8 -*-
"""
사람인 채용공고: 직무 중분류(job_mid_cd)별 수집

■ 방식
  직무 중분류 21개를 차례로 요청해 그 분류에 게재 중인 공고를 받는다.
  한 공고가 여러 중분류에 걸리므로 공고는 id 기준으로 한 번만 저장하고, 중분류 소속은 소속표에 따로 남긴다.
  2026년 9월 28일 기준 자료에서 게시일 구간별 요청으로 받지 못한 공고를 보충하는 데 쓴다(build_merged_snapshot.py).

■ 페이징
  start를 0, 1, 2, ...로 올려 한 쪽(110건)이 가득 차지 않을 때까지 받는다.

■ 일일 한도
  한도를 넘으면 응답이 {"code":4, "message":"일일 최대 요청 가능 횟수가 초과되었습니다."}로 온다.
  이때 바로 저장하고 멈춘다. 진행상태 파일에 중분류별 완료 쪽을 남겨 다음 실행에서 그 다음 쪽부터 이어받는다.

■ 중분류 소속을 셀 때
  이미 받은 id는 표에 다시 쓰지 않으므로, 중분류 X의 공고는
  수집중분류명이 X 또는 job_mid_name에 X 또는 소속표에 (X, id)인 공고로 센다.

■ 산출
  midcode_ai_전수.csv        받은 공고 전체(id 중복 없음), 제목과 직무 키워드의 AI 표시 열 포함
  midcode_membership.csv    (중분류 코드, id) 소속표. 이미 받은 id도 기록
  midcode_progress.json     중분류별 진행 쪽과 완료 여부
  midcode_일별요청수.json    날짜별 정상, 한도, 오류 호출 수와 그날 한도에 닿은 시점
"""

import csv
import json
import os
import sys
import time

import requests

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# ─────────────────────────────────────────────────────────────
ACCESS_KEY = os.environ.get("SARAMIN_ACCESS_KEY", "")  # 사람인 오픈 API 키는 환경변수 SARAMIN_ACCESS_KEY로 넣는다(공개용에서 키를 지움)
API_URL = "https://oapi.saramin.co.kr/job-search"

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_CSV = os.path.join(HERE, "midcode_ai_전수.csv")
PROGRESS = os.path.join(HERE, "midcode_progress.json")
LOG_PATH = os.path.join(HERE, "midcode_수집로그.txt")
MEMBERSHIP = os.path.join(HERE, "midcode_membership.csv")
DAILY = os.path.join(HERE, "midcode_일별요청수.json")


class _Tee:
    """무인 실행(작업 스케줄러) 때도 경과를 남기도록 stdout을 로그 파일에 복제."""

    def __init__(self, path):
        self.term = sys.stdout
        self.fh = open(path, "a", encoding="utf-8")

    def write(self, s):
        try:
            self.term.write(s)
        except Exception:
            pass
        self.fh.write(s)
        self.fh.flush()

    def flush(self):
        try:
            self.term.flush()
        except Exception:
            pass
        self.fh.flush()


sys.stdout = _Tee(LOG_PATH)

COUNT_PER_PAGE = 110          # API 최대
MAX_REQUESTS_PER_RUN = 600    # 폭주 방지용 상한. 실제 중단은 API의 code=4가 결정한다
                              # (한도를 몰라도 되게: 걸리면 저장하고 멈춘 뒤 다음 실행에서 이어받음)
SLEEP = 0.2

# 수집 대상(받는 순서): 사람인 직무 중분류 코드와 이름
TARGETS = [
    ("2",  "IT개발·데이터"),
    ("15", "디자인"),
    ("16", "기획·전략"),
    ("13", "미디어·문화·스포츠"),
    ("19", "교육"),
    ("14", "마케팅·홍보·조사"),
    ("4",  "총무·법무·사무"),
    ("3",  "회계·세무·재무"),
    ("5",  "인사·노무·HRD"),
    ("9",  "연구·R&D"),
    ("12", "상품기획·MD"),
    ("17", "금융·보험"),
    ("8",  "영업·판매·무역"),
    ("21", "고객상담·TM"),
    ("18", "구매·자재·물류"),
    ("11", "생산"),
    ("22", "건설·건축"),
    ("20", "공공·복지"),
    ("10", "서비스"),
    ("6",  "의료"),
    ("7",  "운전·운송·배송"),
    # 23·24·25는 공고가 나오지만 공고의 직무 코드에 그 번호가 없어 이름을 못 읽음 → 제외
]

AI_CODE = "856"                                        # AI(인공지능)
TITLE_TERMS = ("AI", "인공지능", "LLM", "GPT", "머신러닝", "딥러닝", "생성형",
               "프롬프트", "챗봇", "CHATGPT", "COPILOT")
# ─────────────────────────────────────────────────────────────


class DailyLimit(Exception):
    pass


class RunBudget(Exception):
    pass


session = requests.Session()
_requests_used = 0


def _today():
    return time.strftime("%Y-%m-%d")


def _load_daily():
    if os.path.exists(DAILY):
        with open(DAILY, encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def _count(kind):
    """날짜별 실제 호출 수. ok = 정상 응답, blocked = 한도 응답, err = 통신 오류(재시도).
    그날 처음 막혔을 때의 ok 누계를 limit_at에 남긴다 → 하루 한도 실측값."""
    daily = _load_daily()
    d = daily.setdefault(_today(), {"ok": 0, "blocked": 0, "err": 0})
    d[kind] = d.get(kind, 0) + 1
    if kind == "blocked" and "limit_at" not in d:
        d["limit_at"] = d["ok"]
        d["limit_time"] = time.strftime("%H:%M:%S")
    with open(DAILY, "w", encoding="utf-8") as fh:
        json.dump(daily, fh, ensure_ascii=False, indent=1)


def fetch(mid_code, page, count=COUNT_PER_PAGE):
    """한 페이지. 한도/예산 도달 시 예외."""
    global _requests_used
    if _requests_used >= MAX_REQUESTS_PER_RUN:
        raise RunBudget("실행 예산 %d회 소진" % MAX_REQUESTS_PER_RUN)
    _requests_used += 1

    params = {
        "access-key": ACCESS_KEY,
        "job_mid_cd": mid_code,
        "count": count,
        "start": page,
        "fields": "posting-date,expiration-date",
        "sort": "pd",
    }
    last_err = None
    for attempt in range(4):
        try:
            resp = session.get(API_URL, params=params, timeout=40)
            data = resp.json()
            # 한도 초과는 최상위 code=4로 온다(error.code가 아님)
            if str(data.get("code", "")) == "4":
                _count("blocked")
                raise DailyLimit(data.get("message", "일일 한도 초과"))
            _count("ok")
            return data.get("jobs", {})
        except DailyLimit:
            raise
        except Exception as exc:
            _count("err")
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError("4회 재시도 실패: %s" % last_err)


def flatten(job, mid_code, mid_name):
    pos = job.get("position", {})
    jcode = pos.get("job-code", {})
    mcode = pos.get("job-mid-code", {})
    codes = [c.strip() for c in str(jcode.get("code", "")).split(",") if c.strip()]
    title = str(pos.get("title", ""))
    upper = title.upper()
    return {
        "수집중분류코드": mid_code,
        "수집중분류명": mid_name,
        "id": job.get("id", ""),
        "title": title,
        "company": job.get("company", {}).get("detail", {}).get("name", ""),
        "job_mid_name": mcode.get("name", ""),
        "job_code_names": jcode.get("name", ""),
        "job_code_ids": jcode.get("code", ""),
        "has_ai_tag": int(AI_CODE in codes),
        "ai_in_title": int(any(t in upper for t in TITLE_TERMS)),
        "industry": pos.get("industry", {}).get("name", ""),
        "experience": pos.get("experience-level", {}).get("name", ""),
        "education": pos.get("required-education-level", {}).get("name", ""),
        "job_type": pos.get("job-type", {}).get("name", ""),
        "location": pos.get("location", {}).get("name", ""),
        "posting_date": job.get("posting-date", ""),
        "expiration_date": job.get("expiration-date", ""),
        "url": job.get("url", ""),
    }


FIELDS = ["수집중분류코드", "수집중분류명", "id", "title", "company", "job_mid_name",
          "job_code_names", "job_code_ids", "has_ai_tag", "ai_in_title", "industry",
          "experience", "education", "job_type", "location", "posting_date",
          "expiration_date", "url"]


def load_progress():
    if os.path.exists(PROGRESS):
        with open(PROGRESS, encoding="utf-8") as fh:
            return json.load(fh)
    return {}


def save_progress(prog):
    with open(PROGRESS, "w", encoding="utf-8") as fh:
        json.dump(prog, fh, ensure_ascii=False, indent=1)


def existing_ids():
    """재실행 시 중복 방지."""
    ids = set()
    if os.path.exists(OUT_CSV):
        with open(OUT_CSV, encoding="utf-8-sig", newline="") as fh:
            for row in csv.DictReader(fh):
                ids.add(row.get("id", ""))
    return ids


def append_rows(rows):
    if not rows:
        return
    new = not os.path.exists(OUT_CSV)
    with open(OUT_CSV, "a", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        if new:
            writer.writeheader()
        writer.writerows(rows)


MEMBER_FIELDS = ["수집일시", "수집중분류코드", "id", "job_mid_codes", "job_mid_names"]


def membership_row(job, mid_code, stamp):
    mcode = job.get("position", {}).get("job-mid-code", {})
    return {"수집일시": stamp, "수집중분류코드": mid_code, "id": str(job.get("id", "")),
            "job_mid_codes": mcode.get("code", ""), "job_mid_names": mcode.get("name", "")}


def append_membership(rows):
    if not rows:
        return
    new = not os.path.exists(MEMBERSHIP)
    with open(MEMBERSHIP, "a", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=MEMBER_FIELDS)
        if new:
            writer.writeheader()
        writer.writerows(rows)


def probe_totals(prog):
    """아직 시작하지 않은 중분류의 API total만 먼저 받아 둔다(중분류마다 요청 1회, 한 번만)."""
    for mid_code, mid_name in TARGETS:
        entry = prog.get(mid_code, {})
        if entry.get("state") == "done" or entry.get("api_total"):
            continue
        jobs = fetch(mid_code, 0, count=1)
        entry = prog.setdefault(mid_code, {"state": "todo", "next_page": 0, "collected": 0})
        entry["api_total"] = jobs.get("total")
        entry["api_total_at"] = time.strftime("%Y-%m-%d %H:%M")
        save_progress(prog)
        print("[공고 수만] %s job_mid_cd=%s  API total = %s" % (mid_name, mid_code, jobs.get("total")))


def main():
    import datetime
    print("\n" + "#" * 96)
    print("# 실행 %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("#" * 96)

    prog = load_progress()
    seen = existing_ids()
    print("기존 적재 %d건 / 진행상태 %s\n" % (len(seen), {k: v.get("state") for k, v in prog.items()}))

    if all(prog.get(c, {}).get("state") == "done" for c, _ in TARGETS):
        print("모든 대상 직종 수집 완료. 작업 스케줄러 등록분은 이제 지워도 됩니다.")
        print('  Unregister-ScheduledTask -TaskName "사람인_직종전수수집" -Confirm:$false')

    stopped = None
    try:
        probe_totals(prog)
    except (DailyLimit, RunBudget) as exc:
        stopped = str(exc)
        print("   중단(공고 수 확인 중): %s" % stopped)

    for mid_code, mid_name in TARGETS:
        if stopped:
            break
        entry = prog.get(mid_code, {"state": "todo", "next_page": 0, "collected": 0})
        if entry.get("state") == "done":
            print("[건너뜀] %s — 이미 완료 (%d건)" % (mid_name, entry.get("collected", 0)))
            continue

        page = int(entry.get("next_page", 0))
        got_here = int(entry.get("collected", 0))
        print("\n[%s] job_mid_cd=%s  page %d 부터" % (mid_name, mid_code, page))

        try:
            while True:
                jobs = fetch(mid_code, page)
                if page == 0:
                    print("   API total = %s" % jobs.get("total"))
                    entry["api_total"] = jobs.get("total")
                batch = jobs.get("job", []) or []
                stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
                rows = []
                members = []
                for j in batch:
                    jid = str(j.get("id", ""))
                    if not jid:
                        continue
                    members.append(membership_row(j, mid_code, stamp))   # 이미 받은 id도 소속은 남김
                    if jid not in seen:
                        seen.add(jid)
                        rows.append(flatten(j, mid_code, mid_name))
                append_rows(rows)
                append_membership(members)
                got_here += len(rows)

                page += 1
                entry.update({"state": "partial", "next_page": page, "collected": got_here})
                prog[mid_code] = entry
                save_progress(prog)

                if page % 20 == 0:
                    print("   page %3d 누적 %d (요청 %d회)" % (page, got_here, _requests_used))

                if len(batch) < COUNT_PER_PAGE:
                    entry["state"] = "done"
                    prog[mid_code] = entry
                    save_progress(prog)
                    print("   완료: %d건" % got_here)
                    break
                time.sleep(SLEEP)

        except (DailyLimit, RunBudget) as exc:
            stopped = str(exc)
            print("   중단: %s (page %d 까지 저장)" % (stopped, page))
            break
        except Exception as exc:
            stopped = "오류: %s" % exc
            print("   중단: %s" % stopped)
            break

    # ── 요약 ──
    print("\n" + "=" * 96)
    print("직종별 AI 요구 비율")
    print("=" * 96)
    if not os.path.exists(OUT_CSV):
        print("수집 데이터 없음")
        return

    # 중분류 소속 = 수집중분류명 OR job_mid_name OR 소속표(문서 문자열의 '중분류 소속을 셀 때')
    code_name = dict(TARGETS)
    target_names = set(code_name.values())
    member = {}
    if os.path.exists(MEMBERSHIP):
        with open(MEMBERSHIP, encoding="utf-8-sig", newline="") as fh:
            for m in csv.DictReader(fh):
                member.setdefault(m["id"], set()).add(code_name.get(m["수집중분류코드"], ""))

    stat = {}
    with open(OUT_CSV, encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            names = {row["수집중분류명"]}
            names |= {x.strip() for x in row["job_mid_name"].split(",") if x.strip()}
            names |= member.get(row["id"], set())
            t = row["has_ai_tag"] == "1"
            ti = row["ai_in_title"] == "1"
            for name in names & target_names:
                s = stat.setdefault(name, {"n": 0, "tag": 0, "title": 0, "any": 0})
                s["n"] += 1
                s["tag"] += t
                s["title"] += ti
                s["any"] += (t or ti)

    print("  (한 공고가 여러 직종에 들어가므로 직종 합계 > 고유 공고 수. 받은 직종만 표시)")
    print("  %-18s %8s %8s %8s %9s %8s %9s %10s" %
          ("직종", "API", "소속", "제목AI", "제목율", "태그", "태그율", "합집합율"))
    for name, s in sorted(stat.items(), key=lambda x: -x[1]["n"]):
        code = next(c for c, n in TARGETS if n == name)
        if prog.get(code, {}).get("state") != "done":
            continue
        api = prog.get(code, {}).get("api_total", "")
        print("  %-18s %8s %8d %8d %8.2f%% %8d %8.2f%% %9.2f%%" %
              (name, api, s["n"], s["title"], s["title"] / s["n"] * 100,
               s["tag"], s["tag"] / s["n"] * 100, s["any"] / s["n"] * 100))

    done = [n for c, n in TARGETS if prog.get(c, {}).get("state") == "done"]
    todo = [n for c, n in TARGETS if prog.get(c, {}).get("state") != "done"]
    print("\n완료: %s" % (", ".join(done) or "없음"))
    print("남음: %s" % (", ".join(todo) or "없음"))
    print("이번 실행 요청 %d회" % _requests_used)
    d = _load_daily().get(_today())
    if d:
        line = "오늘(%s) 누적: 정상 %d회 / 한도응답 %d회 / 통신오류 %d회" % (
            _today(), d.get("ok", 0), d.get("blocked", 0), d.get("err", 0))
        if "limit_at" in d:
            line += "  → 하루 한도 실측 %d회 (%s에 막힘)" % (d["limit_at"], d["limit_time"])
        print(line)
    if stopped:
        print("\n!! %s" % stopped)
        print("   한도가 풀린 뒤 같은 명령을 다시 실행하면 중단 지점부터 이어받습니다.")


if __name__ == "__main__":
    main()
