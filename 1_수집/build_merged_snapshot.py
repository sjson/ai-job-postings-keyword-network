# -*- coding: utf-8 -*-
r"""
사람인 9월 기준 자료 통합: 게시일 구간별 수집(v2)과 직무 중분류별 수집(v1)을 공고 id로 합친다

  왜 합치나
    v2는 게시일 구간을 sort=pd(게시일 역순)로 받았는데, 같은 초(대부분 자정 00:00:00)에 게시된 공고가
    수백~수천 건 몰린 구간에서는 같은 공고가 되풀이되고 그 뒤 공고를 받지 못하였다.
    v1은 직무 중분류마다 따로 받아 이 공고들을 대부분 받았으므로 v1로 보충한다.

  통합 기준 = 2026-09-28 12:10(v2 기준 시점)에 게재 중인 공고
    - v2 공고 전부
    - v1에만 있는 공고 가운데 마감이 기준 시점 뒤이거나 마감일이 비어 있는 공고
    ※ 두 수집 사이에 마감되거나 삭제된 공고가 일부 섞인다. 그래서 한 시점의 게재 공고라기보다
      기준 시점을 전후하여 게재된 공고에 가깝다.

  열: v1 표(midcode_ai_전수.csv)와 같은 열(수집중분류명: v1 값, 없으면 API 첫 중분류) + v2에만 있는 열(지원자 수, 조회수, 연봉, 경력 최소와 최대, 마감 유형, 키워드)
      공통 공고는 v2 값을 쓰고, 직무 중분류는 v1 소속(수집 코드, 소속표)을 합친다
      출처 열: v2 / v2+v1 / v1보충
  입력: 02_원자료\사람인_전수v2_<날짜>.csv (build_v2_table.py), ..\midcode_ai_전수.csv, ..\midcode_membership.csv
  산출: 02_원자료\사람인_통합스냅샷_260928.csv, 02_원자료\사람인_통합스냅샷_구성.csv
  실행: py -X utf8 build_merged_snapshot.py
"""
import glob
import json
import os
import sys

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DER = os.path.join(ROOT, "02_원자료")
V2 = sorted(glob.glob(os.path.join(DER, "사람인_전수v2_2*.csv")))[-1]
STATE = os.path.join(DER, "전수v2_원본응답", "state.json")
OUT = os.path.join(DER, "사람인_통합스냅샷_260928.csv")
OUT_MIX = os.path.join(DER, "사람인_통합스냅샷_구성.csv")

V1_COLS = ["id", "title", "company", "job_mid_name", "job_code_names", "job_code_ids", "has_ai_tag", "industry",
           "experience", "education", "job_type", "location", "posting_date", "expiration_date", "url"]
V2_MAP = {"position.title": "title", "company.detail.name": "company", "position.job-mid-code.name": "job_mid_name",
          "position.job-code.name": "job_code_names", "position.job-code.code": "job_code_ids",
          "position.industry.name": "industry", "position.experience-level.name": "experience",
          "position.required-education-level.name": "education", "position.job-type.name": "job_type",
          "position.location.name": "location", "posting-date": "posting_date", "expiration-date": "expiration_date",
          "url": "url", "id": "id",
          # v2에만 있는 열
          "apply-cnt": "apply_cnt", "read-cnt": "read_cnt", "salary.code": "salary_code", "salary.name": "salary_name",
          "position.experience-level.min": "exp_min", "position.experience-level.max": "exp_max",
          "close-type.name": "close_type", "keyword": "keyword", "_fetched_at": "v2_fetched_at"}


def main():
    snap = json.load(open(STATE, encoding="utf-8"))["snapshot_end"]
    snap_ts = pd.Timestamp(snap, unit="s", tz="Asia/Seoul")
    v2 = pd.read_csv(V2, dtype=str, keep_default_na=False, encoding="utf-8-sig")[list(V2_MAP)].rename(columns=V2_MAP)
    v2["has_ai_tag"] = v2["job_code_ids"].map(lambda s: "1" if "856" in s.split(",") else "0")
    v1 = pd.read_csv(os.path.join(ROOT, "midcode_ai_전수.csv"), dtype=str, keep_default_na=False, encoding="utf-8-sig")
    mem = pd.read_csv(os.path.join(ROOT, "midcode_membership.csv"), dtype=str, keep_default_na=False,
                      encoding="utf-8-sig")
    # v1 직무 소속(수집 코드 이름 + 소속표 코드 이름) — 코드 이름은 v1 수집기의 TARGETS에서
    src = open(os.path.join(ROOT, "collect_by_midcode.py"), encoding="utf-8").read()
    code_name = dict(eval(src.split("TARGETS = ")[1].split("\n]")[0] + "\n]"))
    mem["직종"] = mem["수집중분류코드"].map(code_name)
    v1_mids = mem.groupby("id")["직종"].apply(lambda s: set(s.dropna())).to_dict()
    for i, n in zip(v1["id"], v1["수집중분류명"]):
        v1_mids.setdefault(i, set()).add(n)
    v1_main = dict(zip(v1["id"], v1["수집중분류명"]))   # 대표 중분류: v1 값, 없으면 API 첫 중분류

    def add_mids(row):
        s = [x for x in row["job_mid_name"].split(",") if x]
        extra = sorted(v1_mids.get(row["id"], set()) - set(s))
        return ",".join(s + extra)

    in2 = set(v2["id"])
    v2["출처"] = ["v2+v1" if i in v1_mids else "v2" for i in v2["id"]]
    v2["job_mid_name"] = v2.apply(add_mids, axis=1)

    only = v1[~v1["id"].isin(in2)][V1_COLS].copy()
    exp = pd.to_datetime(only["expiration_date"].str[:19], errors="coerce").dt.tz_localize("Asia/Seoul")
    keep = exp.isna() | (exp >= snap_ts)
    only = only[keep].copy()
    only["job_mid_name"] = only.apply(add_mids, axis=1)
    only["출처"] = "v1보충"
    out = pd.concat([v2, only], ignore_index=True)
    out["수집중분류명"] = [v1_main.get(i) or m.split(",")[0] for i, m in zip(out["id"], out["job_mid_name"])]
    out["자정게시"] = (out["posting_date"].str[11:19] == "00:00:00").map(int)
    cols = V1_COLS + ["수집중분류명", "출처", "자정게시"] + [c for c in V2_MAP.values() if c not in V1_COLS]
    out = out[cols]
    out.to_csv(OUT, index=False, encoding="utf-8-sig")

    mix = pd.DataFrame([
        {"구분": "v2 고유 공고", "건수": len(v2)},
        {"구분": "  그중 v1에도 있음", "건수": int((v2["출처"] == "v2+v1").sum())},
        {"구분": "  그중 v2에만(9/23 이후 게시·21개 직종 밖 등)", "건수": int((v2["출처"] == "v2").sum())},
        {"구분": "v1에만 있는 공고", "건수": int((~v1["id"].isin(in2)).sum())},
        {"구분": "  그중 스냅샷 전 마감(제외)", "건수": int((~keep).sum())},
        {"구분": "  그중 보충(마감이 스냅샷 뒤·마감일 빈칸)", "건수": len(only)},
        {"구분": "통합 스냅샷", "건수": len(out)},
        {"구분": "  자정 00:00:00 게시", "건수": int(out["자정게시"].sum())},
        {"구분": "  직무 중분류 없음", "건수": int((out["job_mid_name"] == "").sum())},
    ])
    mix.to_csv(OUT_MIX, index=False, encoding="utf-8-sig")
    print(mix.to_string(index=False))
    print("→", OUT)


if __name__ == "__main__":
    main()
