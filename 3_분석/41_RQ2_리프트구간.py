# -*- coding: utf-8 -*-
r"""연구질문 2 본문 표: 직무마다 AI 명시 공고에 상대적으로 많은 키워드(리프트)와 회사 단위 95% 구간.

36_AI단일노드망.py와 같은 자료·키워드(직무마다 회사 가중 빈도 상위 40개)를 쓴다(앞부분을 그대로 불러옴).
  리프트 = AI 명시 공고 안 비율 ÷ 그 직무 전체(AI 명시 + 비명시) 비율, 둘 다 회사 가중(회사 한 곳의 공고 n건을 각 1/n).
  95% 구간 = 그 직무 공고를 낸 회사를 복원 추출(1,000회)해 다시 계산한 리프트의 2.5~97.5 백분위.
  표에는 AI 공고 안 비율 5% 이상인 키워드를 리프트 순으로 싣고, 하한이 1을 넘으면 ✓(AI 공고에 더 많다고 볼 수 있음).
출력: RQ2_리프트구간_{판본}.xlsx, 03_결과요약_RQ2_리프트구간_{판본}.md
"""
import os

from itertools import combinations

import networkx as nx
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, "36_AI단일노드망.py"), encoding="utf-8").read().split("JOBS = [")[0]
g = {"__file__": os.path.join(HERE, "36_AI단일노드망.py"), "__name__": "g36"}
exec(compile(_src, "36", "exec"), g)
A, pj, cand, 판본 = g["A"], g["pj"], g["cand"], g["판본"]
JOBS = ["디자인", "마케팅·홍보·조사", "기획·전략", "미디어·문화·스포츠", "연구·R&D", "IT개발·데이터"]
TOPN, B, SEED, MIN_SHARE = 40, 1000, 20261016, 0.05

rows, crow, prow = [], [], []
for J in JOBS:
    ai = A[A["id"].map(pj) == J]
    base = A[(~A["id"].isin(cand)) & A["시점"].isin(["9월", "10월"]) & (A["주직무_원"] == J)]
    D = pd.concat([ai.assign(AI=True), base.assign(AI=False)])
    docs = [set(t) for t in D["tags"]]
    cc, uniq = pd.factorize(D["company.detail.name"].fillna("")); nc = len(uniq)
    w = 1.0 / np.bincount(cc)[cc]
    f = {}
    for d, wi in zip(docs, w):
        for t in d:
            f[t] = f.get(t, 0.0) + wi
    V = sorted(f, key=lambda t: (-f[t], t))[:TOPN]
    X = np.array([[t in d for t in V] for d in docs], dtype=float)
    isai = D["AI"].values
    # 회사별 합: 재표집은 회사 뽑힌 횟수 m을 곱해 다시 더하면 된다
    S_ai = np.zeros((nc, len(V))); W_ai = np.zeros(nc); S_all = np.zeros((nc, len(V))); W_all = np.zeros(nc)
    np.add.at(S_ai, cc[isai], X[isai] * w[isai][:, None]); np.add.at(W_ai, cc[isai], w[isai])
    np.add.at(S_all, cc, X * w[:, None]); np.add.at(W_all, cc, w)

    def lift(m):
        pa = (m @ S_ai) / (m @ W_ai); pall = (m @ S_all) / (m @ W_all)
        return pa / np.where(pall > 0, pall, np.nan), pa

    obs, pa = lift(np.ones(nc))
    pall_obs = S_all.sum(0) / W_all.sum()  # 직무 전체 채용공고의 회사 가중 출현율
    n_ai_kw = X[isai].sum(0)               # 그 키워드가 나온 AI 채용공고 수
    rng = np.random.default_rng(SEED + sum(map(ord, J)))
    bs = np.array([lift(np.bincount(rng.integers(0, nc, nc), minlength=nc).astype(float))[0] for _ in range(B)])
    lo, hi = np.nanpercentile(bs, [2.5, 97.5], axis=0)
    n_ai_comp = len(set(cc[isai]))
    for j in np.argsort(-obs):
        if np.isnan(obs[j]):
            continue
        # 상위 40개 키워드를 모두 남긴다. 많은 쪽: 하한 > 1이고 AI 채용공고의 5% 이상.
        # 적은 쪽: 상한 < 1이고 전체 채용공고의 5% 이상(AI 채용공고에 한 번도 없는 키워드는 미출현으로 따로 표시).
        rows.append(dict(판본=판본.VER, 직무=J, AI공고=int(isai.sum()), AI회사=n_ai_comp, 비명시공고=int((~isai).sum()), 키워드=V[j],
                         AI공고비율=round(float(pa[j]), 4), 리프트=round(float(obs[j]), 3), 하한=round(float(lo[j]), 3), 상한=round(float(hi[j]), 3),
                         하한1초과=bool(lo[j] > 1), 상한1미만=bool(hi[j] < 1), 전체비율=round(float(pall_obs[j]), 4), AI출현공고=int(n_ai_kw[j]),
                         많은쪽=bool(lo[j] > 1 and pa[j] >= MIN_SHARE), 적은쪽=bool(hi[j] < 1 and pall_obs[j] >= MIN_SHARE and n_ai_kw[j] > 0),
                         AI미출현=bool(n_ai_kw[j] == 0)))
    # AI 노드 군집: AI 노드가 어느 군집에 들어가는지 본다.
    # 36_AI단일노드망.py와 같은 망: AI 채용공고에 「AI」 노드(AI 채용공고 여부 표시)를 붙이고, 상위 40개 키워드와 함께
    # 함께 나온 공고 5건 이상 쌍을 회사 가중 Jaccard로 잇고, Louvain(seed 7). 그림은 이 배정을 그대로 쓴다.
    VA = ["AI"] + V
    XA = np.column_stack([isai.astype(float), X])
    fwA = (XA * w[:, None]).sum(0); coA = XA.T @ XA; cwA = XA.T @ (XA * w[:, None])
    GA = nx.Graph(); GA.add_nodes_from(VA)
    for a, b in combinations(range(len(VA)), 2):
        if coA[a, b] >= 5:
            GA.add_edge(VA[a], VA[b], weight=cwA[a, b] / (fwA[a] + fwA[b] - cwA[a, b]))
    comms = sorted(nx.community.louvain_communities(GA, weight="weight", seed=7), key=lambda c: -sum(fwA[VA.index(n)] for n in c))
    cid = {n: k for k, c in enumerate(comms) for n in c}
    sA = GA.degree("AI", weight="weight"); byc = {}
    for nb in GA["AI"]:
        byc[cid[nb]] = byc.get(cid[nb], 0.0) + GA["AI"][nb]["weight"]
    pc = 1 - sum((v / sA) ** 2 for v in byc.values()) if sA > 0 else 0.0
    mates = sorted([n for n in comms[cid["AI"]] if n != "AI"], key=lambda n: -fwA[VA.index(n)])
    crow.append(dict(판본=판본.VER, 직무=J, AI군집번호=cid["AI"] + 1, 군집수=len(comms), AI군집크기=len(mates),
                     AI군집_주요키워드=", ".join(mates[:8]), 참여계수=round(pc, 3)))
    prow += [dict(직무=J, 노드=n, 군집=cid[n]) for n in VA]
    print(J, "끝")
R = pd.DataFrame(rows)
with pd.ExcelWriter(os.path.join(HERE, 판본.out("RQ2_리프트구간.xlsx"))) as wr:  # 첫 시트는 리프트(42가 읽음)
    R.to_excel(wr, sheet_name="리프트", index=False)
    pd.DataFrame(crow).to_excel(wr, sheet_name="AI군집", index=False)
    pd.DataFrame(prow).to_excel(wr, sheet_name="군집배정", index=False)
C = pd.DataFrame(crow).set_index("직무")
L = [f"# 연구질문 2: 직무별 AI 명시 공고의 리프트와 회사 단위 95% 구간(판본 {판본.VER}: {판본.NAME})", "",
     f"자동 생성(41_RQ2_리프트구간.py). 회사 복원 추출 {B}회. AI 공고 안 비율 {MIN_SHARE:.0%} 이상 키워드, 리프트 순 상위 8개. ✓는 하한 > 1. 아래 줄은 상위 40개 키워드 가운데 상한 < 1(AI 공고에 덜 나옴).", ""]
for J, d in R.groupby("직무", sort=False):
    r0 = d.iloc[0]
    L += [f"## {J}(AI 채용공고 {r0.AI공고:,}건, {r0.AI회사:,}곳, 일반 채용공고 {r0.비명시공고:,}건)", "",
          f"- AI 노드가 속한 군집: {C.loc[J, 'AI군집_주요키워드']} (군집 {C.loc[J, '군집수']}개 중, 참여계수 {C.loc[J, '참여계수']:.2f})", "",
          "| 키워드 | AI 채용공고 안 비율 | 리프트(95% 구간) |", "|---|---|---|"]
    up = d[d["AI공고비율"] >= MIN_SHARE]
    L += [f"| {r.키워드} | {r.AI공고비율:.0%} | {r.리프트:.1f} ({r.하한:.1f}~{r.상한:.1f}){' ✓' if r.하한1초과 else ''} |" for r in up.head(8).itertuples()]
    dn = d[d["적은쪽"]].sort_values("리프트")
    zero = d[d["AI미출현"]]
    L += ["", "AI 공고에 덜 나오는 키워드(상한 < 1): " + (", ".join(f"{r.키워드} {r.리프트:.1f}({r.하한:.1f}~{r.상한:.1f})" for r in dn.itertuples()) or "없음")]
    L += ["", "AI 채용공고에 한 번도 나타나지 않은 키워드: " + (", ".join(f"{r.키워드}(전체 {r.전체비율:.1%})" for r in zero.itertuples()) or "없음")]
    L.append("")
open(os.path.join(HERE, 판본.out("03_결과요약_RQ2_리프트구간.md")), "w", encoding="utf-8").write("\n".join(L) + "\n")
print("\n".join(L))
