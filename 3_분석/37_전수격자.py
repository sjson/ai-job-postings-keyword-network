# -*- coding: utf-8 -*-
"""채용 조건별 네트워크 비교: 채용 조건 축 10개(IT 여부 포함) × 층 3개(전체, IT, 비IT)에서 AI 채용공고의 키워드 네트워크 차이를 모두 검정한다.

결과를 보기 전에 검토 범위(아래 AXES, STRATA)와 판단 기준(q<0.05, 배율 1.5 이상, 회사 단위 강건성 0.8 이상)을 고정하고
모든 칸의 결과를 남긴다. IT 여부는 주 직무 기준.
다섯 지표의 측정, 집단 표시 순열, 회사 단위 강건성(회사마다 공고 한 건만 남긴 표본), Benjamini-Hochberg 보정, 조건 사이 연관(Cramér's V)을 이 파일에서 계산한다.
입력: AI공고_판정반영_통합.csv, 기업규모_통합.csv
출력: 전수격자_결과_A.xlsx, _전수격자_A.pkl, _전수연관_A.pkl, _전수구별태그_A.pkl, 전수격자_로그_A.txt
"""
import io
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations

import networkx as nx
import numpy as np
import pandas as pd
from scipy.stats import chi2_contingency

HERE = os.path.dirname(os.path.abspath(__file__))
R, S, RS, S_ASSOC = 1000, 20, 200, 50
MIN_N, TOPN, MIN_TAG, SEED = 80, 40, 10, 20261016
MEASURES = ["태그 구성(JSD)", "밀도 차", "모듈성 차", "중심 순위 차", "연결 구조 차"]

import 판본  # noqa: E402  분석 표본 선택(판본.py)
U = pd.read_csv(os.path.join(HERE, "AI공고_판정반영_통합.csv"), encoding="utf-8-sig", dtype={"id": str}, low_memory=False)
U = U[판본.mask(U)].reset_index(drop=True)
U["AI"] = True
it = (U["주직무"] == "IT개발·데이터").values
CAP = {"서울", "경기", "인천"}
NONCAP = {"부산", "경남", "충남", "대구", "충북", "경북", "전남광주", "광주", "대전", "전북", "울산", "강원", "제주", "세종"}


def _reg(s):
    lst = [x for x in str(s).split("|") if x and x != "nan"]
    if lst and all(x in CAP for x in lst):
        return "수도권"
    if lst and all(x in NONCAP for x in lst):
        return "비수도권"
    return None


_size = pd.read_csv(os.path.join(HERE, "기업규모_통합.csv"), encoding="utf-8-sig", dtype={"id": str}, usecols=["id", "기업규모"])
exmin = pd.to_numeric(U["경력최소"], errors="coerce")
apply_ = pd.to_numeric(U["지원자수"], errors="coerce"); age = pd.to_numeric(U["게시경과일"], errors="coerce")
AXES = {  # 축 이름: (집단1, 집단2, 공고별 값)
    "IT 여부": ("IT", "비IT", pd.Series(np.where(it, "IT", "비IT"))),
    "학력: 대학원": ("대학원 이상", "학사 이하", U["학력"].map(lambda x: "대학원 이상" if x in ("석사", "박사") else (None if x == "미기재" else "학사 이하"))),
    "학력: 4년제 요구": ("4년제 이상 요구", "그 외(무관·고졸·초대졸)", U["학력"].map(lambda x: "4년제 이상 요구" if x in ("대졸(4년)", "석사", "박사") else (None if x == "미기재" else "그 외(무관·고졸·초대졸)"))),
    "신입 지원": ("신입 지원 가능", "신입 지원 불가", U["경력"].map({"신입": "신입 지원 가능", "신입·경력": "신입 지원 가능", "경력무관": "신입 지원 가능", "경력": "신입 지원 불가"})),
    "경력 연차": ("경력 5년 이상", "경력 5년 미만", pd.Series(np.where(U["경력"].eq("경력") & exmin.notna(), np.where(exmin >= 5, "경력 5년 이상", "경력 5년 미만"), None))),
    "지역": ("수도권", "비수도권", U["시도"].map(_reg)),
    "수도권 안": ("서울", "경기·인천", U["권역"].where(U["권역"].isin(["서울", "경기·인천"]))),
    "기업규모": ("대기업", "중견·중소", U["id"].map(dict(zip(_size["id"], _size["기업규모"]))).map({"대기업": "대기업", "중견·중소": "중견·중소"})),
    "고용형태": ("정규직 단독", "그 외", U["정규직단독"].map({True: "정규직 단독", False: "그 외", "True": "정규직 단독", "False": "그 외"})),  # 결측은 뺌
    "연봉 공개": ("공개", "미공개", U["연봉공개"].map({True: "공개", False: "미공개", "True": "공개", "False": "미공개"})),
    "마감 방식": ("접수마감일", "수시·상시", U["마감유형"].map({"접수마감일": "접수마감일", "채용시": "수시·상시", "상시채용": "수시·상시"})),
    "지원자": ("1명 이상", "0명", pd.Series(np.where(age >= 7, np.where(apply_ > 0, "1명 이상", "0명"), None))),
    "업종": ("IT·웹·통신", "그 외 업종", U["업종대분류"].map(lambda x: None if x in ("미기재", None) or pd.isna(x) else ("IT·웹·통신" if x == "IT·웹·통신" else "그 외 업종"))),
    "AI 표시": ("직무 태그로 표시", "제목에만 표시", pd.Series(np.where(U["AI태그"].astype(bool), "직무 태그로 표시", "제목에만 표시"))),
}
for _k in ("연봉 공개", "마감 방식", "지원자"):  # 공고 행정 정보(연봉 공개, 마감 방식, 지원자)는 조건에서 뺌
    AXES.pop(_k)
AXES.pop("AI 표시")  # AI 표시 방식(직무 키워드 대 제목)은 플랫폼 분류 체계의 특성이라 비교하지 않음
for k, (a, b, v) in AXES.items():
    U["축:" + k] = v.values
STRATA = {"전체": np.ones(len(U), bool), "IT": it, "비IT": ~it}
tags = U["직무태그"].fillna("").map(lambda s: [t for t in s.split("|") if t])
cnt = pd.Series([t for ts in tags for t in set(ts)]).value_counts()
VOC = sorted(cnt[cnt >= MIN_TAG].index.tolist()); col = {t: j for j, t in enumerate(VOC)}
X = np.zeros((len(U), len(VOC)), dtype=np.float32)
for i, ts in enumerate(tags):
    for t in set(ts):
        if t in col:
            X[i, col[t]] = 1
COMP = U["회사"].fillna("").values
ai = U["AI"].values
ORDER = {k: [a, b] for k, (a, b, _) in AXES.items()}
AXNAME = {k: k for k in AXES}


def cells():
    out = []
    for st, sm in STRATA.items():
        for k, (a, b, _) in AXES.items():
            if k == "IT 여부" and st != "전체":
                continue
            v = U["축:" + k].values
            i1, i2 = np.where(sm & (v == a))[0], np.where(sm & (v == b))[0]
            if min(len(i1), len(i2)) >= MIN_N:
                out.append((f"{st}｜{k}", a, b, i1, i2))
            else:
                print(f"판단 불가: {st}｜{k} {a} {len(i1)}건 / {b} {len(i2)}건")
    return out


# ---------- 측정 ----------
def jac(M):
    C = M.T @ M; d = np.diag(C).copy(); den = d[:, None] + d[None, :] - C
    J = np.divide(C, den, out=np.zeros_like(C), where=den > 0); np.fill_diagonal(J, 0); return J


def modularity(J):
    G = nx.from_numpy_array(J)
    if G.size(weight="weight") == 0:
        return 0.0
    return nx.community.modularity(G, nx.community.louvain_communities(G, weight="weight", seed=7), weight="weight")


def rank(a):
    return pd.Series(a).rank().values


def corr(a, b):
    if np.std(a) == 0 or np.std(b) == 0:
        return np.nan
    return float(np.corrcoef(a, b)[0, 1])


IU = np.triu_indices(TOPN, 1)


def measure(Xc, lab, voc, nodes):
    g1, g2 = Xc[lab], Xc[~lab]
    s1, s2 = g1[:, voc].mean(0), g2[:, voc].mean(0)
    if s1.sum() == 0 or s2.sum() == 0:
        return np.full(5, np.nan)
    p, q = s1 / s1.sum(), s2 / s2.sum(); m = (p + q) / 2
    kl = lambda a: float(np.sum(a[a > 0] * np.log2(a[a > 0] / m[a > 0])))
    jsd = math.sqrt(max(0.0, 0.5 * kl(p) + 0.5 * kl(q)))
    J1, J2 = jac(g1[:, nodes]), jac(g2[:, nodes])
    den = abs(J1[IU].mean() - J2[IU].mean())
    mod = abs(modularity(J1) - modularity(J2))
    cen = 1 - corr(rank(J1.sum(1)), rank(J2.sum(1)))
    edg = 1 - corr(J1[IU], J2[IU])
    return np.array([jsd, den, mod, cen, edg])


def perm_test(Xc, lab, voc, nodes, reps, rng):
    obs = measure(Xc, lab, voc, nodes)
    null = np.array([measure(Xc, rng.permutation(lab), voc, nodes) for _ in range(reps)])
    p = (np.sum(null >= obs, axis=0) + 1) / (reps + 1)
    return obs, null, p


def run_cell(k):
    axis, n1, n2, i1, i2 = CELLS[k]
    rng = np.random.default_rng(SEED + k); t0 = time.time()
    rows = np.concatenate([i1, i2]); lab = np.r_[np.ones(len(i1), bool), np.zeros(len(i2), bool)]
    Xc = X[rows]; tot = Xc.sum(0)
    voc = np.where(tot >= MIN_TAG)[0]; nodes = np.argsort(-tot, kind="stable")[:TOPN]  # 동점 순서 고정(재현성)
    obs, null, p = perm_test(Xc, lab, voc, nodes, R, rng)
    comp = COMP[rows]; hits = np.zeros(5); used = 0
    for _ in range(S):
        order = rng.permutation(len(rows)); _, first = np.unique(comp[order], return_index=True); keep = order[first]
        if lab[keep].sum() < 10 or (~lab[keep]).sum() < 10:
            continue
        _, _, ps = perm_test(Xc[keep], lab[keep], voc, nodes, RS, rng); hits += ps < 0.05; used += 1
    # 구별 태그(칸 안 비율 차이, 칸 안 FDR)
    s1, s2 = Xc[lab][:, voc].mean(0), Xc[~lab][:, voc].mean(0); pp = tot[voc] / len(rows)
    z = (s1 - s2) / np.sqrt(pp * (1 - pp) * (1 / len(i1) + 1 / len(i2)) + 1e-12)
    pz = np.array([math.erfc(abs(x) / math.sqrt(2)) for x in z]); sig = bh(pz) < 0.05
    fmt = lambda j: f"{VOC[voc[j]]}({s1[j] * 100:.0f}%/{s2[j] * 100:.0f}%)"
    up = [fmt(j) for j in np.argsort(-z) if sig[j] and z[j] > 0][:6]; dn = [fmt(j) for j in np.argsort(z) if sig[j] and z[j] < 0][:6]
    return dict(k=k, axis=axis, g1=n1, g2=n2, n1=len(i1), n2=len(i2), obs=obs, nullmean=null.mean(0), p=p,
                robust=hits / used if used else np.full(5, np.nan), used=used, up=up, dn=dn, sec=time.time() - t0)


def bh(p):
    p = np.asarray(p, float); n = np.sum(~np.isnan(p)); q = np.full_like(p, np.nan)
    idx = np.where(~np.isnan(p))[0]; o = idx[np.argsort(p[idx])]
    ranked = p[o] * n / np.arange(1, n + 1); ranked = np.minimum.accumulate(ranked[::-1])[::-1]
    q[o] = np.minimum(ranked, 1); return q


CELLS = cells()

# ---------- 축 연관(카이제곱, Cramér's V) ----------
def cramer(t):
    chi2, p, _, _ = chi2_contingency(t, correction=False); n = t.values.sum(); r = min(t.shape) - 1
    return math.sqrt(chi2 / (n * r)) if r > 0 else np.nan, p


def assoc():
    rng = np.random.default_rng(SEED - 1); out = []
    axes = ["축:" + k for k in AXES if k != "시점(점검)"]
    pairs = [(a, b, ai) for a, b in combinations(axes, 2)]
    for a, b, mask in pairs:
        d = U[mask].copy()
        if a == "AI여부":
            d["AI여부"] = np.where(d["AI"], "AI 태그", "IT 비AI")
        d = d[d[a].notna() & d[b].notna()]
        t = pd.crosstab(d[a], d[b])
        if min(t.shape) < 2:
            continue
        v, p = cramer(t); hits = 0
        for _ in range(S_ASSOC):
            keep = d.iloc[rng.permutation(len(d))].drop_duplicates("회사")
            tt = pd.crosstab(keep[a], keep[b])
            if min(tt.shape) >= 2:
                hits += cramer(tt)[1] < 0.05
        out.append(dict(축1=a[2:], 축2=b[2:], n=len(d), V=v, p=p, 강건성=hits / S_ASSOC))
    return pd.DataFrame(out)


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", line_buffering=True)
    log = open(os.path.join(HERE, 판본.out("전수격자_로그.txt")), "w", encoding="utf-8")

    def say(s):
        print(s); log.write(s + "\n"); log.flush()

    say(f"판본 {판본.VER}({판본.NAME}), 공고 {len(U):,}건, 칸 {len(CELLS)}개, 태그 어휘 {len(VOC)}개, 순열 {R}회, 회사 단위 {S}×{RS}회, 작업자 {min(8, os.cpu_count())}명")
    res = []
    with ProcessPoolExecutor(max_workers=min(8, os.cpu_count())) as ex:
        for r in ex.map(run_cell, range(len(CELLS))):
            res.append(r); say(f"[{len(res)}/{len(CELLS)}] {r['axis']}: {r['g1']}({r['n1']}) 대 {r['g2']}({r['n2']}) {r['sec']:.0f}초 p={np.round(r['p'], 3)}")
    say("축 연관 계산"); As = assoc()

    rows = []
    for r in res:
        for j, m in enumerate(MEASURES):
            rows.append(dict(칸=r["k"], 축=r["axis"], 집단1=r["g1"], 집단2=r["g2"], n1=r["n1"], n2=r["n2"], 측정=m, 값=r["obs"][j],
                             null평균=r["nullmean"][j], 배율=r["obs"][j] / r["nullmean"][j] if r["nullmean"][j] > 0 else np.nan,
                             p=r["p"][j], 강건성=r["robust"][j], 강건성표본=r["used"]))
    G = pd.DataFrame(rows)
    fam = ~G["축"].str.contains("시점")  # 이름에 '시점'이 든 점검용 축은 FDR 가족에서 뺌(본 분석의 조건에는 없음)
    allp = np.r_[G.loc[fam, "p"].values, As["p"].values]; q = bh(allp)
    G["q"] = np.nan; G.loc[fam, "q"] = q[:int(fam.sum())]; As["q"] = q[int(fam.sum()):]
    tmp_q = None
    G["선정"] = (G["q"] < 0.05) & (G["배율"] >= 1.5) & (G["강건성"] >= 0.8)
    G["유의하나약함"] = (G["q"] < 0.05) & ~G["선정"]
    As["선정"] = (As["q"] < 0.05) & (As["V"] >= 0.10) & (As["강건성"] >= 0.8)
    As["유의하나약함"] = (As["q"] < 0.05) & ~As["선정"]
    T = pd.DataFrame([dict(칸=r["k"], 축=r["axis"], 집단1=r["g1"], 집단2=r["g2"], 집단1에_많은_태그=", ".join(r["up"]), 집단2에_많은_태그=", ".join(r["dn"])) for r in res])
    with pd.ExcelWriter(os.path.join(HERE, 판본.out("전수격자_결과.xlsx"))) as w:
        G.to_excel(w, sheet_name="격자", index=False); As.to_excel(w, sheet_name="축연관", index=False); T.to_excel(w, sheet_name="구별태그", index=False)
    G.to_pickle(os.path.join(HERE, 판본.out("_전수격자.pkl"))); As.to_pickle(os.path.join(HERE, 판본.out("_전수연관.pkl"))); T.to_pickle(os.path.join(HERE, 판본.out("_전수구별태그.pkl")))
    say(f"격자 검정 {len(G)}개 중 선정 {int(G['선정'].sum())}, 유의하나 약함 {int(G['유의하나약함'].sum())} | 축 연관 {len(As)}개 중 선정 {int(As['선정'].sum())}")
    log.close()
