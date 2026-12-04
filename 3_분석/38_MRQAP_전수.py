# -*- coding: utf-8 -*-
"""키워드 쌍 MRQAP: 채용 조건 행렬을 모두 한 모형에 넣고 층(STRATUM 환경변수: 전체, IT, 비IT)과 노드 수 40, 60, 80마다 돌린다.
종속 = 회사 가중 Jaccard, 설명 = 두 키워드의 배타 공고에서 조건 구성의 유사성(1 − |차이|),
통제 = 같은 중분류(두 키워드의 주중분류가 같으면 1, 태그_중분류소속.csv).
제목 행렬(제목 AI 결합어 범주 분포의 1 − JSD)은 계산만 하고 모형에는 넣지 않는다.

MRQAP 구현은 같은 폴더 qap_mrqap.py의
offdiag, pearson, qap_corr, mrqap(Dekker 등 2007 DSP와 FLSP, 순열 10,000회), std_beta(표준화 계수, R² 검산).
제목 AI 결합어는 19_제목AI네트워크.py의 규칙(title_doc)에 동의어 표를 더한다.
출력: MRQAP_전수_{층}_A.xlsx, 03_결과요약_MRQAP_전수_{층}_A.md
"""
import ast
import io
import math
import os
import sys
from collections import Counter

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
QAP_SRC = os.path.join(HERE, "qap_mrqap.py")
SEED, N_PERM, MIN_CO, MIN_EXCL = 20261014, 10000, 10, 3

# ── QAP, MRQAP 함수 불러오기(qap_mrqap.py) ──
_tree = ast.parse(open(QAP_SRC, encoding="utf-8").read())
_ns = {"np": np, "N_PERM": N_PERM}
exec(compile(ast.Module([n for n in _tree.body if isinstance(n, ast.FunctionDef)
                         and n.name in ("offdiag", "pearson", "qap_corr", "mrqap", "std_beta")], []), QAP_SRC, "exec"), _ns)
qap_corr, mrqap, std_beta = _ns["qap_corr"], _ns["mrqap"], _ns["std_beta"]

# ── 제목 AI 결합어(19의 규칙) ──
g = {"__file__": os.path.join(HERE, "19_제목AI네트워크.py"), "__name__": "g19"}
exec(compile(open(os.path.join(HERE, "19_제목AI네트워크.py"), encoding="utf-8").read().split("\n\ndef analysis_net")[0], "19", "exec"), g)
U, tdocs, title_ai = g["U"], g["tdocs"], g["title_ai"]
import 판본  # noqa: E402  분석 표본 선택(판본.py): 제목 범주 상위 20도 분석 표본 안에서 정한다
_v = 판본.mask(U); U = U[_v].reset_index(drop=True); tdocs = tdocs[_v]; title_ai = title_ai[_v]
SYN = {"engineer": "엔지니어", "agent": "에이전트", "agentic": "에이전트", "developer": "개발자", "개발": "개발자", "solution": "솔루션",
       "service": "서비스", "data": "데이터", "platform": "플랫폼", "research": "연구", "researcher": "연구", "content": "콘텐츠",
       "contents": "콘텐츠", "컨텐츠": "콘텐츠", "video": "영상", "marketing": "마케팅", "education": "교육"}


def norm_phrase(x):
    w = x.split()
    if w[0] == "AI" and len(w) == 2:
        return "AI " + SYN.get(w[1].lower(), w[1])
    if w[-1] == "AI" and len(w) == 2:
        return SYN.get(w[0].lower(), w[0]) + " AI"
    return x


phr = [sorted({norm_phrase(x) for x in d if "AI" in x.split() and not any(c in x for c in ("주식회사", "(주)", "㈜"))}) for d in tdocs]  # 회사명 잔재 제거
top = [k for k, _ in sorted(Counter(p for ps in phr for p in ps).items(), key=lambda kv: (-kv[1], kv[0]))[:20]]  # 동점은 이름순
CATS = top + ["기타 결합어", "제목 AI(결합 없음)", "제목에 AI 없음"]
TV = np.zeros((len(U), len(CATS)))
for i, ps in enumerate(phr):
    if not title_ai[i]:
        TV[i, -1] = 1
    elif not ps:
        TV[i, -2] = 1
    else:
        for p in ps:
            TV[i, CATS.index(p) if p in top else CATS.index("기타 결합어")] += 1 / len(ps)

# ── 층: 공고와 제목 범주를 함께 거른다 ──
STRATUM = os.environ.get("STRATUM", "전체")
_it = (U["주직무"] == "IT개발·데이터").values
_m = {"전체": np.ones(len(U), bool), "IT": _it, "비IT": ~_it}[STRATUM]
U = U[_m].reset_index(drop=True); TV = TV[_m]
print(f"판본 {판본.VER}({판본.NAME}) 층 {STRATUM}: 공고 {len(U):,}건")

# ── 조건 변수 ──
CAP = {"서울", "경기", "인천"}
NONCAP = {"부산", "경남", "충남", "대구", "충북", "경북", "전남광주", "광주", "대전", "전북", "울산", "강원", "제주", "세종"}


def reg(s):
    l = [x for x in str(s).split("|") if x and x != "nan"]
    return 0.0 if l and all(x in CAP for x in l) else (1.0 if l and all(x in NONCAP for x in l) else np.nan)


size = pd.read_csv(os.path.join(HERE, "기업규모_통합.csv"), encoding="utf-8-sig", dtype={"id": str}, usecols=["id", "기업규모"])
sz = U["id"].map(dict(zip(size["id"], size["기업규모"])))
exmin = pd.to_numeric(U["경력최소"], errors="coerce"); _ap = pd.to_numeric(U["지원자수"], errors="coerce"); _age = pd.to_numeric(U["게시경과일"], errors="coerce")
COND = {"학력(대학원)": U["학력"].map(lambda x: np.nan if x == "미기재" else float(x in ("석사", "박사"))).values,
        "학력(4년제 요구)": U["학력"].map(lambda x: np.nan if x == "미기재" else float(x in ("대졸(4년)", "석사", "박사"))).values,
        "신입": U["경력"].map({"신입": 1.0, "신입·경력": 1.0, "경력무관": 1.0, "경력": 0.0}).values,
        "경력 5년 이상": np.where(U["경력"].eq("경력") & exmin.notna(), (exmin >= 5).astype(float), np.nan),
        "지역": U["시도"].map(reg).values,
        "기업규모": sz.map({"대기업": 1.0, "중견·중소": 0.0}).values,
        "정규직 단독": U["정규직단독"].map({True: 1.0, False: 0.0, "True": 1.0, "False": 0.0}).astype(float).values,
        "연봉 공개": U["연봉공개"].map({True: 1.0, False: 0.0, "True": 1.0, "False": 0.0}).astype(float).values,
        "접수마감일": U["마감유형"].map({"접수마감일": 1.0, "채용시": 0.0, "상시채용": 0.0}).values,
        "지원자 있음": np.where(_age >= 7, (_ap > 0).astype(float), np.nan),
        "IT 업종": U["업종대분류"].map(lambda x: np.nan if x == "미기재" or pd.isna(x) else float(x == "IT·웹·통신")).values,
        "AI 태그 표시": U["AI태그"].astype(bool).astype(float).values}
for _k in ("연봉 공개", "접수마감일", "지원자 있음"):  # 공고 행정 칸은 조건에서 뺌(37과 같음)
    COND.pop(_k)
COND.pop("AI 태그 표시")  # AI 표시 방식(직무 키워드 대 제목)은 플랫폼 특성이라 모형에서 뺌
NAMES = list(COND)
EXTRA = []  # 제목 AI 결합어 범주 행렬은 채용 요건이나 기업 특성이 아니어서 모형에서 뺌(행렬 계산은 남김)
jobs = U["직무태그"].fillna("").map(lambda s: {t for t in s.split("|") if t}).values
comp_codes, _ = pd.factorize(U["회사"].fillna(""))
NC = comp_codes.max() + 1


def cw_mean(mask, z):
    """회사 가중 평균: 회사마다 유효 공고의 평균을 내고 회사들을 평균. z가 2차원이면 열마다."""
    z = z[mask]; c = comp_codes[mask]
    if z.ndim == 1:
        ok = ~np.isnan(z)
        if ok.sum() == 0:
            return np.nan, 0
        s = np.bincount(c[ok], weights=z[ok], minlength=NC); n = np.bincount(c[ok], minlength=NC)
        has = n > 0
        return float((s[has] / n[has]).mean()), int(has.sum())
    n = np.bincount(c, minlength=NC); has = n > 0
    out = np.stack([np.bincount(c, weights=z[:, j], minlength=NC)[has] / n[has] for j in range(z.shape[1])], 1)
    return out.mean(0), int(has.sum())


def jsd(p, q):
    p = p / p.sum(); q = q / q.sum(); m = (p + q) / 2
    f = lambda a: float(np.sum(a[a > 0] * np.log2(a[a > 0] / m[a > 0])))
    return math.sqrt(max(0.0, 0.5 * f(p) + 0.5 * f(q)))


def matrices(top_n):
    w = 1.0 / np.bincount(comp_codes)[comp_codes]
    f = Counter()
    for i, js in enumerate(jobs):
        for t in js:
            f[t] += w[i]
    ncomp = {t: len({comp_codes[i] for i in range(len(U)) if t in jobs[i]}) for t in f}
    nodes = [t for t in sorted(f, key=lambda t: (-f[t], t)) if ncomp[t] >= MIN_CO][:top_n]  # 동점은 이름순(재현성)
    A = np.array([[t in js for t in nodes] for js in jobs])
    n = len(nodes)
    Y = np.zeros((n, n)); X = {k: np.zeros((n, n)) for k in NAMES + ["제목"]}; fallback = 0
    fw = (A * w[:, None]).sum(0)
    for a in range(n):
        for b in range(a + 1, n):
            both = (w * (A[:, a] & A[:, b])).sum()
            Y[a, b] = Y[b, a] = both / (fw[a] + fw[b] - both)
            ea, eb = A[:, a] & ~A[:, b], A[:, b] & ~A[:, a]
            if len(set(comp_codes[ea])) < MIN_EXCL or len(set(comp_codes[eb])) < MIN_EXCL:
                ea, eb = A[:, a], A[:, b]; fallback += 1
            for k in NAMES:
                pa, _ = cw_mean(ea, COND[k]); pb, _ = cw_mean(eb, COND[k])
                X[k][a, b] = X[k][b, a] = 1 - abs(pa - pb) if not (np.isnan(pa) or np.isnan(pb)) else np.nan
            ta, _ = cw_mean(ea, TV); tb, _ = cw_mean(eb, TV)
            X["제목"][a, b] = X["제목"][b, a] = 1 - jsd(ta, tb)
    for k, M in X.items():  # 결측(그 축 유효 공고가 없는 쌍)은 그 행렬의 평균으로 채우고 수를 보고
        miss = np.isnan(M) & ~np.eye(n, dtype=bool)
        if miss.any():
            M[miss] = np.nanmean(M[~np.eye(n, dtype=bool)])
            print(f"   {k}: 결측 쌍 {int(miss.sum() // 2)}개를 평균으로 채움")
    home = pd.read_csv(os.path.join(HERE, "태그_중분류소속.csv"), encoding="utf-8-sig").set_index("태그")["주중분류"].to_dict()
    X["같은 중분류"] = np.array([[float(home.get(a) == home.get(b) and home.get(a) is not None) for b in nodes] for a in nodes])
    return nodes, Y, X, fallback


rows, corr_rows, out, rows2 = [], [], [], []
for top_n in (60, 40, 80):
    rng = np.random.default_rng(SEED + top_n)
    nodes, Y, X, fb = matrices(top_n)
    n = len(nodes); pairs = n * (n - 1) // 2
    out.append(f"## 노드 {n}개 (쌍 {pairs:,}개, 배타 표본이 모자라 전체 공고로 계산한 쌍 {fb}개)")
    for k in NAMES + EXTRA + ["같은 중분류"]:
        r, p, _ = qap_corr(Y, X[k], rng, n_perm=N_PERM)
        corr_rows.append(dict(노드수=n, 행렬=k, QAP상관=round(r, 4), p=p))
    ks_all = ["같은 중분류"] + NAMES + EXTRA
    off = ~np.eye(n, dtype=bool)
    xc = pd.DataFrame(np.corrcoef([X[k][off] for k in ks_all]), index=ks_all, columns=ks_all).round(3)
    out.append("- 설명 행렬끼리 상관(같은 중분류와): " + ", ".join(f"{k} {xc.loc['같은 중분류', k]:+.2f}" for k in ks_all[1:]))
    if top_n == 60:
        XC = xc
    _same = X["같은 중분류"][off].mean()
    _ks = (["같은 중분류"] if min(_same, 1 - _same) >= 0.05 else []) + NAMES + EXTRA  # 거의 모든 쌍이 같은 중분류이면(IT 층 노드 40 등) 상수와 겹쳐 뺌
    if "같은 중분류" not in _ks:
        out.append(f"- 같은 중분류 행렬은 쌍의 {_same:.0%}가 1이라 거의 상수 → 모형에서 뺌")
    for mname, ks in [("전수 모형(분류 통제)", _ks)]:
        beta, r2, p_dsp, p_fl = mrqap(Y, [X[k] for k in ks], ks, rng, n_perm=N_PERM)
        bs = std_beta(Y, [X[k] for k in ks], beta, r2)
        for j, k in enumerate(ks):
            rows.append(dict(노드수=n, 모형=mname, 설명행렬=k, B=beta[j + 1], 표준화계수=round(bs[j], 4), p_DSP=p_dsp[j], p_FLSP=p_fl[j], R2=round(r2, 4), p_DSP_계수비교=mrqap.last_p_coef[j]))
        order = sorted(ks, key=lambda k: -abs(bs[ks.index(k)]))
        out.append(f"- {mname}: R² {r2:.3f} | 순위(|표준화계수|): " + " > ".join(
            f"{k}({bs[ks.index(k)]:+.3f}{'*' if p_dsp[ks.index(k)] < 0.05 else ''})" for k in order))
    if STRATUM == "비IT":  # 비교용(본문에 싣지 않음): 관측이 적은 대학원 학력과 기업규모 행렬을 뺀 모형
        ks2 = [k for k in _ks if k not in ("학력(대학원)", "기업규모")]
        b2, r22, p2, _ = mrqap(Y, [X[k] for k in ks2], ks2, np.random.default_rng(SEED + top_n + 1), n_perm=N_PERM)
        s2 = std_beta(Y, [X[k] for k in ks2], b2, r22)
        rows2.extend(dict(노드수=n, 모형="비교용: 대학원 학력과 기업규모 제외", 설명행렬=k, 표준화계수=round(s2[j], 4), p_DSP=p2[j], R2=round(r22, 4)) for j, k in enumerate(ks2))
    print("\n".join(out[-3:]))
R = pd.DataFrame(rows); C = pd.DataFrame(corr_rows)
with pd.ExcelWriter(os.path.join(HERE, 판본.out(f"MRQAP_전수_{STRATUM}.xlsx"))) as wr:
    R.to_excel(wr, sheet_name="MRQAP", index=False); C.to_excel(wr, sheet_name="QAP상관", index=False)
    pd.DataFrame({"제목범주": CATS}).to_excel(wr, sheet_name="제목범주", index=False)
    XC.to_excel(wr, sheet_name="설명행렬상관")
    if rows2:
        pd.DataFrame(rows2).to_excel(wr, sheet_name="비교용모형", index=False)
L = [f"# 전수 MRQAP: {STRATUM}(판본 {판본.VER}: {판본.NAME}, 공고 {len(U):,}건)", "", "자동 생성(38_MRQAP_전수.py). *는 DSP p < 0.05(순열 10,000회).", ""] + out
L += ["", "## 단순 QAP 상관(노드 60개)", "", "| 행렬 | r | p |", "|---|---|---|"]
L += [f"| {r.행렬} | {r.QAP상관:+.3f} | {r.p:.4f} |" for r in C[C["노드수"] == C["노드수"].iloc[0]].itertuples()]
L += ["", "## 제목 범주(AI 결합어 상위 20 + 기타)", "", ", ".join(CATS)]
open(os.path.join(HERE, 판본.out(f"03_결과요약_MRQAP_전수_{STRATUM}.md")), "w", encoding="utf-8").write("\n".join(L) + "\n")
