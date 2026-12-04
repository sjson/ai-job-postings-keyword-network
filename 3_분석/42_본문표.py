# -*- coding: utf-8 -*-
r"""본문 표 출력: 37, 41, 38의 결과 파일을 읽어 표 모양으로 정리한다.
아래와 시트 이름의 표 번호는 이 스크립트 안의 번호이며, 원고의 표 번호와의 대응은 README.md에 있다.

읽는 것(같은 판본의 결과 파일)
  표 2: AI공고_제외사유_통합.csv, _자료\사람인_통합_9월10월.csv.gz
  표 3, 4, 5: 37_전수격자.py의 조건 정의(소스를 불러 씀)와 _전수격자_{판본}.pkl, _전수구별태그_{판본}.pkl
  표 6: RQ2_리프트구간_{판본}.xlsx(41)
  표 7: MRQAP_전수_{층}_{판본}.xlsx(38). 분류만 넣은 모형의 R²는 같은 중분류 행렬의 QAP 상관 제곱(설명 변수 하나인 회귀의 R²)
출력: 본문표_{판본}.xlsx(표마다 시트 하나 + 검산 시트), 03_결과요약_본문표_{판본}.md(미리보기)
기호(표 4): ● 선정(q<.05, 배율 1.5 이상, 회사 강건성 0.8 이상), ○ 유의하나 기준 미달(q<.05), × 차이 확인 안 됨, - 판단 불가(집단 80건 미만)
"""
import os
import re
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
P = lambda f: os.path.join(HERE, f)
import sys  # noqa: E402
sys.path.insert(0, HERE)
import 판본  # noqa: E402

# 표의 글자에는 가운데 점을 쓰지 않는다(쉼표, 와/과). 사람인 직무 분류는 짧은 이름으로.
JOBSHORT = {"IT개발·데이터": "IT", "기획·전략": "기획", "연구·R&D": "연구개발", "마케팅·홍보·조사": "마케팅", "디자인": "디자인",
            "미디어·문화·스포츠": "미디어", "교육": "교육", "생산": "생산", "영업·판매·무역": "영업", "총무·법무·사무": "사무",
            "회계·세무·재무": "회계", "건설·건축": "건설"}
NODOT = {"중견·중소": "중견과 중소", "경기·인천": "경기와 인천", "IT·웹·통신": "IT, 웹, 통신", "회사·브랜드·기관명": "회사, 브랜드, 기관명"}
nodot = lambda x: NODOT.get(x, x).replace("·", ", ") if isinstance(x, str) else x

# 37의 조건 정의와 표본(판본 적용)을 그대로 불러온다(검정은 돌리지 않음: __main__ 아님)
g37 = {"__file__": P("37_전수격자.py"), "__name__": "g37"}
exec(compile(open(P("37_전수격자.py"), encoding="utf-8").read(), "37", "exec"), g37)
U, AXES, STRATA = g37["U"], g37["AXES"], g37["STRATA"]

AXLAB = {"IT 여부": "IT 직무 여부", "학력: 대학원": "대학원 학력 요구", "학력: 4년제 요구": "4년제 학력 요구", "신입 지원": "신입 지원 가능",
         "경력 연차": "경력 연차", "지역": "근무 지역", "수도권 안": "수도권 안", "기업규모": "기업규모", "고용형태": "고용형태", "업종": "업종"}
GLAB = {"대학원 이상": "석박사 요구", "학사 이하": "그 외 학력", "4년제 이상 요구": "4년제 이상 요구", "그 외(무관·고졸·초대졸)": "학력무관, 고졸, 초대졸",
        "신입 지원 가능": "신입 가능", "신입 지원 불가": "경력만"}
COND = {"학력(4년제 요구)": "4년제 학력 요구", "학력(대학원)": "대학원 학력 요구", "신입": "신입 지원 가능", "경력 5년 이상": "경력 연차(5년 이상)",
        "지역": "근무 지역", "기업규모": "기업규모", "정규직 단독": "고용형태(정규직 단독)", "IT 업종": "업종(IT, 웹, 통신)", "제목": "제목 AI 표현",
        "같은 중분류": "같은 중분류(통제)"}
MEAS = ["태그 구성(JSD)", "밀도 차", "모듈성 차", "중심 순위 차", "연결 구조 차"]
MLAB = ["키워드 구성", "밀도", "모듈성", "중심 순위", "연결 구조"]
LAYERS = ["전체", "IT", "비IT"]
sheets, notes, L = {}, [], [f"# 본문 표 미리보기(판본 {판본.VER}: {판본.NAME})", "", f"자동 생성(42_본문표.py) {time.strftime('%Y-%m-%d %H:%M')}.", ""]


def md(df, title):
    global L
    L += [f"## {title}", "", "| " + " | ".join(map(str, df.columns)) + " |", "|" + "---|" * len(df.columns)]
    L += ["| " + " | ".join("" if pd.isna(x) else str(x) for x in r) + " |" for r in df.itertuples(index=False)]
    L.append("")


# ── 표 2 표본 흐름 ──
raw = pd.read_csv(P(os.path.join("_자료", "사람인_통합_9월10월.csv.gz")), encoding="utf-8-sig", dtype=str, usecols=["시점"], low_memory=False)
E = pd.read_csv(P("AI공고_제외사유_통합.csv"), encoding="utf-8-sig", dtype=str, low_memory=False)
months = ["9월", "10월"]
E = E[E["시점"].isin(months)]
if 판본.TITLE_ONLY:
    E = E[E["AI제목"].astype(str).isin(["True", "1"])]
why = E["제외사유"].fillna("")
grp = lambda s: ("헤드헌팅" if s == "헤드헌팅" else "직무 중분류 4개 이상, 여러 직무 동시 모집" if s in ("직무 4개 이상", "여러 직무 동시 모집 제목")
                 else "주 직무를 정할 수 없음" if s == "주 직무를 정할 수 없음" else "업무 관련성 판정" if s else "")
gw = why.map(grp)
import 최종표본 as _RB  # noqa: E402  분리로 생긴 행은 AI 관련 표현 공고 수에서 빼고 따로 적음
_nsplit = int(E["id"].isin([v[2] for v in _RB.SPLIT.values()]).sum())
det = why[gw == "업무 관련성 판정"].str.replace("판정표 제외", "").str.strip("()").replace({"회사명 자동 제외": "회사·브랜드·기관명"})
det = det.replace({"회사·브랜드·기관명": "회사, 브랜드, 기관명"}).value_counts()
T2 = pd.DataFrame([
    ("게재 공고(공고 id, 같은 회사 같은 제목 재게시 중복 제거)", f"{int(raw['시점'].isin(months).sum()):,}"),
    ("AI 관련 표현이 있는 공고", f"{len(E) - _nsplit:,}"),
    ("제외: 헤드헌팅", f"{int((gw == '헤드헌팅').sum()):,}"),
    ("제외: 직무 중분류 4개 이상, 여러 직무 동시 모집", f"{int((gw == '직무 중분류 4개 이상, 여러 직무 동시 모집').sum()):,}"),
    ("제외: 주 직무를 정할 수 없음", f"{int((gw == '주 직무를 정할 수 없음').sum()):,}"),
    ("제외: 업무 관련성 판정", f"{int((gw == '업무 관련성 판정').sum()):,} (" + ", ".join(f"{k} {v}" for k, v in det.items()) + ")"),
    ("여러 직무를 함께 모집한 공고의 직무별 분리", f"+{_nsplit}"),
    ("AI 채용공고(분석 표본)", f"{len(U):,} (회사 {U['회사'].nunique():,}곳)"),
    ("IT 직무", f"{int(STRATA['IT'].sum()):,}"),
    ("비IT 직무", f"{int(STRATA['비IT'].sum()):,} (" + ", ".join(f"{JOBSHORT.get(k, k)} {v}" for k, v in U.loc[STRATA['비IT'], '주직무'].value_counts().head(5).items()) + " 등)"),
], columns=["단계", "공고 수"])
assert int((gw == "").sum()) == len(U), (int((gw == "").sum()), len(U))  # 제외사유 파일과 분석 표본이 맞는지
sheets["표2_표본"] = T2; md(T2, "표 2. 자료와 표본")

# ── 표 3 조건 정의와 집단별 공고 수 ──
rows = []
for k, (a, b, _) in AXES.items():
    if k in ("IT 여부", "시점(점검)"):
        continue
    v = U["축:" + k].values
    r = dict(조건=AXLAB.get(k, k), 집단1=nodot(GLAB.get(a, a)), 집단2=nodot(GLAB.get(b, b)))
    for st in LAYERS:
        sm = STRATA[st]
        r[f"{st} 집단1"] = int((sm & (v == a)).sum()); r[f"{st} 집단2"] = int((sm & (v == b)).sum())
    rows.append(r)
T3 = pd.DataFrame(rows); sheets["표3_조건"] = T3; md(T3, "표 3. 채용 조건과 집단별 공고 수")

# ── 표 4 RQ1 격자 ──
G = pd.read_pickle(P(판본.out("_전수격자.pkl")))
G["층"] = G["축"].str.split("｜").str[0]; G["조건"] = G["축"].str.split("｜").str[1]
sym = lambda d: "●" if d["선정"] else ("○" if d["유의하나약함"] else "×")
rows = []
for k in AXES:
    if k in ("IT 여부", "시점(점검)"):
        continue
    r = {"조건": AXLAB.get(k, k)}
    for st in LAYERS:
        d = G[(G["층"] == st) & (G["조건"] == k)].set_index("측정")
        r[st] = "-" if d.empty else " ".join(sym(d.loc[m]) for m in MEAS)
    rows.append(r)
T4 = pd.DataFrame(rows); sheets["표4_RQ1격자"] = T4
md(T4, "표 4. RQ1 조건별 네트워크 차이(층마다 " + ", ".join(MLAB) + " 순, ● 선정, ○ 유의하나 기준 미달, × 확인 안 됨, - 판단 불가)")
G4 = G.assign(지표=G["측정"].map(dict(zip(MEAS, MLAB))))[["층", "조건", "집단1", "집단2", "n1", "n2", "지표", "값", "null평균", "배율", "p", "q", "강건성", "선정", "유의하나약함"]]
sheets["검산_RQ1격자"] = G4

# ── 표 5 RQ1 구별 키워드(선정 칸) ──
T = pd.read_pickle(P(판본.out("_전수구별태그.pkl")))
sel = G.groupby("축")["선정"].sum()
rows = []
for r in T.itertuples():
    st, k = r.축.split("｜")
    if k in ("IT 여부", "시점(점검)") or sel.get(r.축, 0) == 0:
        continue
    rows.append(dict(층=st, 조건=AXLAB.get(k, k), 집단1=nodot(GLAB.get(r.집단1, r.집단1)), 집단1에_많은_키워드=r.집단1에_많은_태그,
                     집단2=nodot(GLAB.get(r.집단2, r.집단2)), 집단2에_많은_키워드=r.집단2에_많은_태그))
T5 = pd.DataFrame(rows); sheets["표5_RQ1키워드"] = T5
md(T5, "표 5. RQ1 차이가 난 조건의 구별 키워드(괄호는 집단1 비율/집단2 비율, 칸 안 FDR q<.05)")

# ── 표 6 RQ2 리프트 ──
R6 = pd.read_excel(P(판본.out("RQ2_리프트구간.xlsx")), sheet_name="리프트")
C6 = pd.read_excel(P(판본.out("RQ2_리프트구간.xlsx")), sheet_name="AI군집").set_index("직무")  # AI 노드가 속한 군집(41)
rows = []
for job, d in R6.groupby("직무", sort=False):
    up = d[(d["AI공고비율"] >= 0.05) & d["하한1초과"]].sort_values("리프트", ascending=False).head(6)
    dn = d[d["적은쪽"]].sort_values("리프트").head(6)
    r0 = d.iloc[0]
    rows.append({"직무": JOBSHORT.get(job, job), "AI 채용공고(회사)": f"{r0.AI공고:,}({r0.AI회사:,})", "일반 채용공고": f"{r0.비명시공고:,}",
                 "AI 채용공고에서 상대적으로 많은 키워드": ", ".join(f"{x.키워드} {x.리프트:.1f}({x.하한:.1f}~{x.상한:.1f})" for x in up.itertuples()),
                 "상대적으로 적은 키워드": ", ".join(f"{x.키워드} {x.리프트:.1f}" for x in dn.itertuples()),
                 "AI 노드가 속한 군집의 주요 키워드": ", ".join(str(C6.loc[job, "AI군집_주요키워드"]).split(", ")[:5]),
                 "참여계수": f"{C6.loc[job, '참여계수']:.2f}"})
T6 = pd.DataFrame(rows); sheets["표6_RQ2리프트"] = T6; sheets["검산_RQ2리프트"] = R6; sheets["검산_RQ2군집"] = C6.reset_index()
md(T6, "표 6. RQ2 직무별 AI 채용공고에서 상대적으로 많은 키워드와 적은 키워드(해당 직무 전체 공고 대비 특화지수, 95% 구간)")

# ── 표 7 RQ3 MRQAP ──
rows, chk = {}, []
r2 = {}
for st in LAYERS:
    f = P(판본.out(f"MRQAP_전수_{st}.xlsx"))
    R = pd.read_excel(f, sheet_name="MRQAP"); C = pd.read_excel(f, sheet_name="QAP상관")
    chk.append(R.assign(층=st))
    for k, d in R.groupby("설명행렬", sort=False):
        d60 = d[d["노드수"] == 60]
        nsig = int((d["p_DSP"] < 0.05).sum())
        if d60.empty:
            cell = f"제외({nsig}/{len(d)})"
        else:
            b, p = float(d60["표준화계수"].iloc[0]), float(d60["p_DSP"].iloc[0])
            cell = f"{b:+.2f}{'*' if p < 0.05 else ''} ({nsig}/{len(d)})"
        rows.setdefault(COND.get(k, k), {})[st] = cell
    same = C[(C["행렬"] == "같은 중분류") & (C["노드수"] == 60)]["QAP상관"]
    r2[st] = (float(same.iloc[0]) ** 2 if len(same) else np.nan, float(R[R["노드수"] == 60]["R2"].iloc[0]))
order = list(COND.values())
T7 = pd.DataFrame([{"조건": k, **{st: rows.get(k, {}).get(st, "해당 없음") for st in LAYERS}} for k in order if k in rows])
T7 = pd.concat([T7, pd.DataFrame([{"조건": "R²: 같은 중분류만", **{st: f"{r2[st][0]:.2f}" for st in LAYERS}},
                                  {"조건": "R²: 전체 모형", **{st: f"{r2[st][1]:.2f}" for st in LAYERS}}])], ignore_index=True)
sheets["표7_RQ3"] = T7; sheets["검산_RQ3"] = pd.concat(chk, ignore_index=True)
md(T7, "표 7. RQ3 키워드 쌍 MRQAP(노드 60개 표준화계수, * DSP p<.05, 괄호는 노드 40, 60, 80개 모형 중 유의한 수)")

# ── 검산 시트: 표 주석용 정보 ──
info = [("판본", f"{판본.VER}: {판본.NAME}"), ("생성 시각", time.strftime("%Y-%m-%d %H:%M")),
        ("분석 표본", f"{len(U):,}건, 회사 {U['회사'].nunique():,}곳 (IT {int(STRATA['IT'].sum()):,}, 비IT {int(STRATA['비IT'].sum()):,})"),
        ("AI 채용공고 정의", "제목 또는 직무 키워드에 AI 관련 표현, 업무 관련성 판정 기준 충족(판정규칙_직무기능.py)"),
        ("일반 채용공고(RQ2)", "같은 수집 자료(9월과 10월 전수)에서 AI 관련 표현이 없는 공고, 헤드헌팅 제외, 같은 주 직무 규칙"),
        ("가중", "회사 한 곳의 공고 n건을 각 1/n(회사 가중)"),
        ("RQ1 검정", "라벨 순열 1,000회, 회사당 1건 재표집 20×200회, 전체 BH-FDR, 선정 = q<.05, 배율 1.5 이상, 강건성 0.8 이상, 집단 80건 미만은 판단 불가"),
        ("RQ1 노드", "칸마다 두 집단 합쳐 빈도 상위 40개, 어휘는 10건 이상 키워드"),
        ("RQ2", "직무별 상위 40개 키워드 + AI 노드(AI 채용공고 여부 표시), 군집 = 함께 나온 공고 5건 이상 쌍의 회사 가중 Jaccard 망 Louvain(seed 7), 참여계수는 보조 수치, 특화지수(현시비교우위 RCA와 같은 구조) = AI 채용공고 안 비율 ÷ 해당 직무 전체 공고 안 비율, 회사 복원 추출 1,000회 95% 구간, 많은 쪽은 AI 안 비율 5% 이상이며 하한 > 1, 적은 쪽은 상한 < 1"),
        ("RQ3", "키워드 쌍 MRQAP(Dekker DSP 10,000회), 종속 = 회사 가중 Jaccard, 설명 = 배타 공고의 조건 구성 유사성(1 − |차이|), 통제 = 같은 중분류, 노드 60개(본 모형), 40개와 80개(일치 확인). 같은 중분류가 쌍의 95% 이상이면 모형에서 뺌")]
for f in [판본.out("_전수격자.pkl"), 판본.out("RQ2_리프트구간.xlsx")] + [판본.out(f"MRQAP_전수_{s}.xlsx") for s in LAYERS] + ["AI공고_판정반영_통합.csv"]:
    info.append(("입력 " + f, time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(P(f))))))
sheets["검산_정보"] = pd.DataFrame(info, columns=["항목", "내용"])
L += ["## 검산 정보", ""] + [f"- {a}: {b}" for a, b in info]

with pd.ExcelWriter(P(판본.out("본문표.xlsx"))) as w:
    for k, d in sheets.items():
        d.to_excel(w, sheet_name=k, index=False)
        ws = w.sheets[k]
        for j, c in enumerate(d.columns):
            width = min(60, max(len(str(c)), *(len(str(x)) for x in d[c].head(50))) + 2) if len(d) else len(str(c)) + 2
            if hasattr(ws, "set_column"):  # xlsxwriter
                ws.set_column(j, j, width)
            else:  # openpyxl
                ws.column_dimensions[ws.cell(1, j + 1).column_letter].width = width
open(P(판본.out("03_결과요약_본문표.md")), "w", encoding="utf-8").write("\n".join(L) + "\n")
print("\n".join(L))
