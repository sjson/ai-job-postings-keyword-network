# -*- coding: utf-8 -*-
"""표본 구성 흐름(3.1절, 그림 1): 공고마다 해당하는 제외 사유를 모두 기록하고, 대표 사유는
채용 중개 회사(코드와 결과 파일의 이름은 헤드헌팅) → 주 직무 결정(중분류 넷 이상 또는 여러 직무 제목, 주 직무를 정할 수 없음) → AI 관련성 순으로 한 번만 센다.
입력: AI공고_제외사유_통합.csv(최종표본.build 결과). 출력: 표본흐름.csv, 표본흐름.md"""
import os
import sys
from collections import Counter

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import 최종표본 as RB  # noqa: E402

E = pd.read_csv(os.path.join(HERE, "AI공고_제외사유_통합.csv"), encoding="utf-8-sig", dtype={"id": str}, low_memory=False)
home = pd.read_csv(os.path.join(HERE, "태그_중분류소속.csv"), encoding="utf-8-sig").set_index("태그")["주중분류"].to_dict()
new_ids = {v[2] for v in RB.SPLIT.values()}
C = E[~E["id"].isin(new_ids)].copy()  # 후보(분리로 만든 행은 뺌)
mids = C["중분류"].fillna("").map(lambda s: [x for x in s.split("|") if x])
tags = C["직무태그"].fillna("").map(lambda s: [x for x in s.split("|") if x])
names = (C["직무태그"].fillna("") + "|" + C["업종키워드"].fillna("")).str.split("|").map(set)
orig = pd.read_csv(os.path.join(HERE, "..", "2_정제_통합_판정", "AI공고_제외사유_통합.csv"), encoding="utf-8-sig", dtype={"id": str}, low_memory=False).set_index("id")
n_mid = C["id"].map(orig["중분류수"])  # 분리 전 중분류 수
mids0 = C["id"].map(orig["중분류"].fillna("")).map(lambda s: [x for x in s.split("|") if x])
tags0 = C["id"].map(orig["직무태그"].fillna("")).map(lambda s: [x for x in s.split("|") if x])


def primary(ts, ms, title):
    if len(ms) == 1:
        return ms[0]
    if not ms or len(ms) >= 4:
        return None
    tj = RB.title_job(title, ms)
    if tj:
        return tj
    c = Counter(home.get(t) for t in ts if home.get(t) in ms)
    if not c:
        return None
    top = c.most_common()
    return None if len(top) > 1 and top[0][1] == top[1][1] else top[0][0]


hh = names.map(lambda x: bool(x & {"헤드헌팅", "서치펌"})) | C["헤드헌팅판정"].astype(bool)
n4 = n_mid >= 4
multi = C["제목"].fillna("").str.contains(RB.MULTI)
pr = pd.Series([primary(t, m, x) for t, m, x in zip(tags0, mids0, C["제목"].fillna(""))], index=C.index)
noprim = pr.isna() & ~n4 & ~multi & ~C["id"].isin(RB.JOB_FIX)
rs = C["제외사유"].fillna("")
rel = rs.str.startswith("판정표 제외") | (rs == "회사명 자동 제외")
rep = pd.Series("포함", index=C.index)
rep[rel] = "AI 관련성"
rep[noprim] = "주 직무를 정할 수 없음"
rep[n4 | multi] = "중분류 넷 이상 또는 여러 직무 제목"
rep[hh] = "헤드헌팅"
inc_new = set(C.loc[rep == "포함", "id"]); inc_old = set(C.loc[C["제외사유"].isna(), "id"])
C["대표사유"] = rep
C["사유_헤드헌팅"], C["사유_넷이상"], C["사유_여러직무제목"], C["사유_주직무불가"], C["사유_관련성"] = hh.values, n4.values, multi.values, noprim.values, rel.values
kind = rs.str.replace("판정표 제외(", "", regex=False).str.rstrip(")")
C["관련성유형"] = kind.where(rel, "")
C[["id", "회사", "제목", "대표사유", "사유_헤드헌팅", "사유_넷이상", "사유_여러직무제목", "사유_주직무불가", "사유_관련성", "관련성유형", "제외사유"]].to_csv(
    os.path.join(HERE, "표본흐름.csv"), index=False, encoding="utf-8-sig")
U = E[E["제외사유"].isna()]
L = ["# 표본 구성 흐름", "", f"- AI 표현 후보 {len(C):,}건",
     f"- 대표 사유(헤드헌팅 → 주 직무 → 관련성): " + ", ".join(f"{k} {v}" for k, v in rep.value_counts().items()),
     f"  - 중분류 넷 이상 {int((rep.eq('중분류 넷 이상 또는 여러 직무 제목') & n4).sum())}, 여러 직무 제목 {int((rep.eq('중분류 넷 이상 또는 여러 직무 제목') & ~n4).sum())}",
     f"  - 주 직무를 정할 수 없음의 내역: 최다 분류 동률 {int((rep.eq('주 직무를 정할 수 없음') & (mids0.map(len) > 0) & (tags0.map(len) > 0)).sum())}, 직무 키워드 없음 {int((rep.eq('주 직무를 정할 수 없음') & (mids0.map(len) > 0) & (tags0.map(len) == 0)).sum())}, 중분류 없음 {int((rep.eq('주 직무를 정할 수 없음') & (mids0.map(len) == 0)).sum())}",
     f"  - 관련성 유형: " + ", ".join(f"{k} {v}" for k, v in C.loc[rep == 'AI 관련성', '관련성유형'].value_counts().items()),
     f"- 해당 사유 전체(겹침 포함): 헤드헌팅 {int(hh.sum())}, 넷 이상 {int(n4.sum())}, 여러 직무 제목 {int(multi.sum())}, 주 직무 불가 {int(noprim.sum())}, 관련성 {int(rel.sum())}",
     f"- 포함 {len(inc_new):,}건 + 분리 {len(new_ids)}건 = {len(U):,}건 (IT {int((U['주직무'] == 'IT개발·데이터').sum()):,}, 비IT {int((U['주직무'] != 'IT개발·데이터').sum()):,}, 회사 {U['회사'].nunique():,}곳)",
     f"- 제외사유 열 기준과 포함 공고가 같은가: {inc_new == inc_old} (차이 {len(inc_new ^ inc_old)}건)",
     f"- 제외사유 열 기준 집계(관련성 → 헤드헌팅 → 주 직무): " + ", ".join(f"{k} {v}" for k, v in rs[rs != ''].value_counts().items())]
open(os.path.join(HERE, "표본흐름.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
print("\n".join(L))
