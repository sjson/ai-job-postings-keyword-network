# -*- coding: utf-8 -*-
r"""9월·10월 두 기준 시점의 자료를 합친 원자료를 만든다.

입력(사람인 원자료, ..\\자료_원자료):
  10월: 사람인_전수v3_261003.csv (2026-10-03 10:14 기준 게재 중, 게시일 구간 전수)
  9월:  사람인_통합스냅샷_260928.csv (2026-09-28 12:10 기준 게재 중, 게시일 구간 전수 + 직무 중분류 전수로 누락 보충)
처리:
  ① 9월 자료의 열 이름을 10월(v3) 이름으로 맞춘다. 9월에 없는 코드(경력·학력 코드)는 사람인 이름→코드 대응(10월 자료에서 뽑음)으로 채운다.
  ② 공고 번호(id)로 중복 제거 — 두 시점에 모두 있으면 10월 것을 남긴다.
  ③ 재게시 묶음 — 같은 회사(법인 표기·띄어쓰기 제거)·같은 제목(띄어쓰기 제거)·같은 직무 중분류 목록이면 하나로 본다.
     10월 것을 먼저, 같은 시점 안에서는 게시 시각이 늦은 것을 남긴다.
  ④ 채용 중개 회사 판정: flag_intermediary.py의 회사 단위 규칙을 합친 자료 전체에 한 번 적용(중개유형 열).
     헤드헌팅과 파견·대행 공고는 분석제외 열에 표시한다.
출력: _자료\사람인_통합_9월10월.csv.gz(10월 v3 열 이름 + 시점, 스냅샷, 분석제외, 중개유형), _자료\통합_집계.txt
"""
import io
import os
import re
import sys

import pandas as pd

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.environ.get("SARAMIN_RAW") or os.path.join(HERE, "..", "자료_원자료")  # 수집 결과 표(사람인_전수v3_261003.csv, 사람인_통합스냅샷_260928.csv)를 두는 곳
SCR = os.path.join(HERE, "..", "1_수집")
OUT = os.path.join(HERE, "_자료"); os.makedirs(OUT, exist_ok=True)
L = []


def say(s):
    print(s); L.append(s)


o = pd.read_csv(os.path.join(RAW, "사람인_전수v3_261003.csv"), encoding="utf-8-sig", low_memory=False, dtype=str)
s = pd.read_csv(os.path.join(RAW, "사람인_통합스냅샷_260928.csv"), encoding="utf-8-sig", low_memory=False, dtype=str)
say(f"10월 {len(o):,}건, 9월 {len(s):,}건")

# ① 9월 → v3 열 이름
exp_code = o.groupby("position.experience-level.name")["position.experience-level.code"].agg(lambda x: x.mode().iat[0]).to_dict()
edu_code = o.groupby("position.required-education-level.name")["position.required-education-level.code"].agg(lambda x: x.mode().iat[0]).to_dict()


def exp_to_code(n):
    n = str(n)
    if n in exp_code:
        return exp_code[n]
    return "0" if "무관" in n else "3" if n.startswith("신입/경력") else "1" if n == "신입" else "2" if n.startswith("경력") else None


def iso_to_kst(x):
    t = pd.to_datetime(x, errors="coerce", utc=True)
    return t.dt.tz_convert("Asia/Seoul").dt.strftime("%Y-%m-%d %H:%M")


s2 = pd.DataFrame({
    "id": s["id"], "url": s["url"], "company.detail.name": s["company"], "position.title": s["title"],
    "position.job-code.name": s["job_code_names"], "position.job-code.code": s["job_code_ids"], "keyword": s["keyword"],
    "position.job-mid-code.name": s["job_mid_name"], "position.industry.name": s["industry"], "position.industry.code": None,
    "position.experience-level.name": s["experience"], "position.experience-level.code": s["experience"].map(exp_to_code),
    "position.experience-level.min": s["exp_min"], "position.experience-level.max": s["exp_max"],
    "position.required-education-level.name": s["education"], "position.required-education-level.code": s["education"].map(edu_code),
    "position.job-type.name": s["job_type"], "position.location.name": s["location"],
    "salary.code": s["salary_code"], "salary.name": s["salary_name"], "close-type.name": s["close_type"],
    "apply-cnt": s["apply_cnt"], "read-cnt": s["read_cnt"],
    "posting_kst": iso_to_kst(s["posting_date"]), "expiration_kst": iso_to_kst(s["expiration_date"]), "company.detail.href": None})
say(f"9월 경력 코드 못 채움 {int(s2['position.experience-level.code'].isna().sum())}건, 학력 코드 못 채움 {int((s2['position.required-education-level.code'].isna() & s2['position.required-education-level.name'].notna()).sum())}건")
keep_cols = list(s2.columns)

o2 = o[keep_cols].copy()
o2["시점"], o2["스냅샷"] = "10월", "2026-10-03 10:14"
s2["시점"], s2["스냅샷"] = "9월", "2026-09-28 12:10"

# ② id 중복 제거(10월 우선)
parts = [o2, s2]
A = pd.concat(parts, ignore_index=True)
A = A.drop_duplicates("id", keep="first")
say(f"공고 번호 기준 고유 {len(A):,}건 (10월 {int((A['시점'] == '10월').sum()):,}, 9월에만 {int((A['시점'] == '9월').sum()):,})")

# ③ 재게시 묶음
LEG = re.compile(r"\(주\)|㈜|（주）|주식회사|\(유\)|유한회사|\(재\)|재단법인|\(사\)|사단법인")
key = (A["company.detail.name"].fillna("").str.replace(LEG, "", regex=True).str.replace(r"\s+", "", regex=True) + "|"
       + A["position.title"].fillna("").str.replace(r"\s+", "", regex=True) + "|" + A["position.job-mid-code.name"].fillna(""))
A = A.assign(_k=key, _ord=A["시점"].map({"10월": 2, "9월": 1}), _t=A["posting_kst"].fillna(""))
A = A.sort_values(["_ord", "_t"], ascending=[False, False])
before = len(A)
A = A.drop_duplicates("_k", keep="first").drop(columns=["_k", "_ord", "_t"])
say(f"재게시 묶음 {before - len(A):,}건 → 분석 모집단 {len(A):,}건 (10월 {int((A['시점'] == '10월').sum()):,}, 9월에만 {int((A['시점'] == '9월').sum()):,})")

# ④ 채용 중개 회사 판정(회사 단위 규칙, 합친 자료 전체에 한 번)
sys.path.insert(0, SCR)
import flag_intermediary as FI  # noqa: E402
view = pd.DataFrame({"title": A["position.title"].fillna(""), "company": A["company.detail.name"].fillna(""),
                     "industry": A["position.industry.name"].fillna(""), "job_type": A["position.job-type.name"].fillna(""),
                     "experience": A["position.experience-level.name"].fillna("")}, index=A.index)
post, firms = FI.flag(view)
A["중개유형"] = post["중개유형"].values
# 채용 중개 회사(헤드헌팅, 인력 파견, 채용 대행)의 공고는 공고의 회사 정보가 실제 채용기업과 달라 모두 분석에서 뺀다
A["분석제외"] = A["중개유형"].where(A["중개유형"].isin(["헤드헌팅", "파견·대행"]))
say(f"헤드헌팅 {int((A['중개유형'] == '헤드헌팅').sum()):,}건, 파견·대행 {int((A['중개유형'] == '파견·대행').sum()):,}건")

A.sort_values(["시점", "id"]).to_csv(os.path.join(OUT, "사람인_통합_9월10월.csv.gz"), index=False, encoding="utf-8-sig", compression="gzip")
open(os.path.join(OUT, "통합_집계.txt"), "w", encoding="utf-8").write("\n".join(L) + "\n")
say("저장: _자료\\사람인_통합_9월10월.csv.gz")
