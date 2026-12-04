# -*- coding: utf-8 -*-
"""직무별 AI 단일 노드 망: 제목이든 직무 키워드든 AI 표현이 있는 AI 채용공고에 'AI' 표시 노드 하나를 붙이고,
그 직무의 공고 전체(AI 채용공고 + 일반 채용공고)로 망을 만들어 AI 노드가 어느 군집에 들어가는지 본다.
41_RQ2_리프트구간.py, 46_IT세부직무_특화.py, 군집_시드30.py가 이 파일의 앞부분(자료 불러오기, 키워드 정제, 주 직무 규칙)을 불러 쓴다.

대상 공고(직무 J마다):
  AI 채용공고 = 분석 표본(AI공고_판정반영_통합.csv) 가운데 주 직무가 J인 공고 → 'AI' 노드를 붙인다.
  일반 채용공고 = 통합 원자료에서 AI 표현 공고(AI공고_통합.csv)가 아니고, 채용 중개 회사 공고가 아니며,
                  AI 채용공고와 같은 주 직무 규칙(중분류 4개 이상 제외, 2~3개는 제목 우선과 키워드 주중분류 다수결, 동률 제외)으로 주 직무가 J인 공고.
키워드: 사람인 직무 키워드(position.job-code.name)에서 업종 키워드(keyword) 칸과 'AI(인공지능)'을 뺀 것(두 집단에 같은 규칙).
망: 회사 가중 빈도 상위 40개 키워드 + AI 노드, 회사 가중 Jaccard(회사 한 곳의 공고 n건을 각 1/n), 함께 나온 공고 5건 이상, Louvain(seed 7).
AI 노드: 군집, 참여계수, Jaccard 상위 이웃, 리프트(AI 채용공고 안 비율 ÷ 직무 전체 비율) 상위 키워드.
출력: 그림확인_AI단일노드망_A.png, 03_결과요약_AI단일노드망_A.md
"""
import os
import sys
from collections import defaultdict
from itertools import combinations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd

plt.rcParams["font.family"] = "Malgun Gothic"; plt.rcParams["axes.unicode_minus"] = False
HERE = os.path.dirname(os.path.abspath(__file__))
TOPN, MINCO = 40, 5
A = pd.read_csv(os.path.join(HERE, "_자료", "사람인_통합_9월10월.csv.gz"), encoding="utf-8-sig", dtype=str, low_memory=False,
                usecols=["id", "company.detail.name", "position.title", "position.job-mid-code.name", "position.job-code.name", "keyword", "분석제외", "시점"])
A = A[A["분석제외"].isna()].copy()
# 채용 중개 회사 공고 제외는 AI 채용공고와 같은 기준: 회사 단위 판정 또는 업종, 직무 키워드의 「헤드헌팅」, 「서치펌」
HH_KW = A["position.job-code.name"].fillna("").map(lambda s: bool({x.strip() for x in s.split(",")} & {"헤드헌팅", "서치펌"}))
A_HHKW = A[HH_KW].copy()  # 점검용(키워드 기준으로 빠진 공고)
A = A[~HH_KW].copy()
A["mids"] = A["position.job-mid-code.name"].fillna("").map(lambda s: [x.strip() for x in s.split(",") if x.strip()])


sys.path.insert(0, HERE)
import 태그정제 as TJ  # noqa: E402  업종 키워드 떼기는 전처리(11)와 같은 규칙
TJ.IND_LEAD = set(open(os.path.join(HERE, "업종키워드_앞떼기.txt"), encoding="utf-8").read().split("\n")) - {""}


_cm = pd.read_csv(os.path.join(HERE, "표기통일_대응.csv"), encoding="utf-8-sig", dtype=str)
CMAP = dict(zip(_cm["원표기"], _cm["대표표기"]))  # 전처리(11)가 만든 표기 통일 대응. AI 채용공고의 직무 키워드와 같은 표기를 씀


def tagset(jc, kw):
    return frozenset(CMAP.get(t, t) for t in TJ.split_names(jc, kw)[1] if t != "AI(인공지능)")


A["tags"] = [tagset(a, b) for a, b in zip(A["position.job-code.name"], A["keyword"])]
from collections import Counter  # noqa: E402
_home = pd.read_csv(os.path.join(HERE, "태그_중분류소속.csv"), encoding="utf-8-sig")
HOME = {str(t): h for t, h in zip(_home["태그"], _home["주중분류"])}  # AI 채용공고의 주 직무 결정(12)과 같은 사전, 같은 조회 방식


def primary(ts, ms):
    if len(ms) == 1:
        return ms[0]
    if len(ms) >= 4 or not ms:
        return None
    c = Counter(HOME.get(t) for t in ts if HOME.get(t) in ms)
    if not c:
        return None
    top = c.most_common()
    return None if len(top) > 1 and top[0][1] == top[1][1] else top[0][0]


A["주직무_원"] = [primary(t, m) for t, m in zip(A["tags"], A["mids"])]
import 최종표본 as _RB  # noqa: E402  일반 채용공고에 제목 우선 규칙, 여러 직무 제목 제외, 분리 공고 키워드 나눔
A = _RB.patch_raw(A, HOME)
import 판본  # noqa: E402  분석 표본 선택(판본.py)
S = pd.read_csv(os.path.join(HERE, "AI공고_판정반영_통합.csv"), encoding="utf-8-sig", dtype={"id": str}, usecols=["id", "주직무", "시점", "AI제목"])
S = S[판본.mask(S)]
cand = set(pd.read_csv(os.path.join(HERE, "AI공고_통합.csv"), encoding="utf-8-sig", dtype={"id": str}, usecols=["id"])["id"])
pj = dict(zip(S["id"], S["주직무"]))
JOBS = ["디자인", "마케팅·홍보·조사", "기획·전략", "미디어·문화·스포츠", "연구·R&D", "IT개발·데이터"]
PAL = ["#4E79A7", "#F28E2B", "#59A14F", "#B07AA1", "#76B7B2", "#EDC948", "#9C755F"]
L = [f"# AI 단일 노드 망: 직무 지도 위에서 AI가 들어가는 군집(판본 {판본.VER}: {판본.NAME})", "", "자동 생성(36_AI단일노드망.py). 직무마다 AI 명시 공고 + AI 비명시 공고, 상위 키워드 40개 + 「AI」 노드.", ""]
fig, axes = plt.subplots(2, 3, figsize=(27, 18))
for ax, J in zip(axes.ravel(), JOBS):
    ai = A[A["id"].map(pj) == J]
    base = A[(~A["id"].isin(cand)) & A["시점"].isin(["9월", "10월"]) & (A["주직무_원"] == J)]
    D = pd.concat([ai.assign(AI=True), base.assign(AI=False)])
    docs = [set(t) | ({"AI"} if a else set()) for t, a in zip(D["tags"], D["AI"])]
    comp = D["company.detail.name"].fillna("").values
    _, inv = np.unique(comp, return_inverse=True); w = 1.0 / np.bincount(inv)[inv]
    f = defaultdict(float)
    for d, wi in zip(docs, w):
        for t in d:
            f[t] += wi
    kw = [t for t in sorted(f, key=lambda t: (-f[t], t)) if t != "AI"][:TOPN]
    V = ["AI"] + kw
    X = np.array([[t in d for t in V] for d in docs], dtype=float)
    fw = (X * w[:, None]).sum(0); co = X.T @ X; cw = X.T @ (X * w[:, None])
    G = nx.Graph(); G.add_nodes_from(V)
    for a, b in combinations(range(len(V)), 2):
        if co[a, b] >= MINCO:
            G.add_edge(V[a], V[b], weight=cw[a, b] / (fw[a] + fw[b] - cw[a, b]))
    comms = sorted(nx.community.louvain_communities(G, weight="weight", seed=7), key=lambda c: -sum(fw[V.index(n)] for n in c))
    cid = {n: k for k, c in enumerate(comms) for n in c}
    s = G.degree("AI", weight="weight"); byc = defaultdict(float)
    for nb in G["AI"]:
        byc[cid[nb]] += G["AI"][nb]["weight"]
    pc = 1 - sum((v / s) ** 2 for v in byc.values()) if s > 0 else 0
    nbrs = sorted(G["AI"], key=lambda n: -G["AI"][n]["weight"])[:8]
    # 리프트: AI 명시 공고 안 비율 ÷ 직무 전체 비율(회사 가중)
    isai = D["AI"].values
    pa = (X[isai] * w[isai][:, None]).sum(0) / w[isai].sum(); pall = fw / w.sum()
    lift = sorted([(V[j], pa[j] / pall[j], pa[j]) for j in range(1, len(V)) if pall[j] > 0 and pa[j] >= 0.05], key=lambda x: -x[1])[:8]
    mates = sorted([n for n in comms[cid["AI"]] if n != "AI"], key=lambda n: -fw[V.index(n)])
    L += [f"## {J}(AI 명시 {len(ai):,}건, 비명시 {len(base):,}건)", "",
          f"- AI 노드의 군집: 군집 {cid['AI'] + 1} — " + ", ".join(mates[:10]),
          f"- 참여계수 {pc:.2f}(0이면 한 군집에만, 1에 가까우면 여러 군집에 고루 이어짐)",
          "- AI와 가장 강하게 이어진 키워드(Jaccard): " + ", ".join(nbrs),
          "- AI 공고에 상대적으로 많은 키워드(리프트, AI 공고 안 비율): " + ", ".join(f"{t} {lf:.1f}배({p:.0%})" for t, lf, p in lift),
          "- 군집 구성: " + " / ".join(f"군집 {k + 1}: " + ", ".join(sorted([n for n in c if n != 'AI'], key=lambda n: -fw[V.index(n)])[:5]) for k, c in enumerate(comms)), ""]
    pos = nx.spring_layout(G, weight="weight", seed=7, k=1.5 / np.sqrt(len(V)), iterations=400)
    ws = np.array([d["weight"] for _, _, d in G.edges(data=True)]); thr = np.quantile(ws, 0.75)
    E = [(u, v) for u, v, d in G.edges(data=True) if d["weight"] >= thr and "AI" not in (u, v)]
    nx.draw_networkx_edges(G, pos, edgelist=E, ax=ax, width=[0.3 + 5 * G[u][v]["weight"] for u, v in E], alpha=0.2, edge_color="#888888")
    EA = [("AI", n) for n in nbrs]
    nx.draw_networkx_edges(G, pos, edgelist=EA, ax=ax, width=2.5, alpha=0.8, edge_color="#D62728")
    nx.draw_networkx_nodes(G, pos, nodelist=kw, ax=ax, node_color=[PAL[cid[n] % len(PAL)] for n in kw],
                           node_size=[150 + 3000 * fw[V.index(n)] / w.sum() for n in kw], alpha=0.85, linewidths=0)
    nx.draw_networkx_nodes(G, pos, nodelist=["AI"], ax=ax, node_color="#D62728", node_shape="*", node_size=1400, linewidths=0)
    for n in V:
        x, y = pos[n]
        ax.text(x, y + 0.03, n, fontsize=14 if n == "AI" else 10, ha="center", va="bottom", color="#B00000" if n == "AI" else "#222222",
                fontweight="bold" if n == "AI" else "normal")
    for k, c in enumerate(comms):
        ax.text(0.01, 0.99 - k * 0.035, f"군집 {k + 1}: " + ", ".join(sorted([n for n in c if n != 'AI'], key=lambda n: -fw[V.index(n)])[:4]) +
                ("  ← AI" if "AI" in c else ""), transform=ax.transAxes, fontsize=11, color=PAL[k % len(PAL)], va="top", fontweight="bold")
    ax.set_title(f"{J} (AI 명시 {len(ai):,} / 비명시 {len(base):,})", fontsize=18); ax.axis("off")
    print(J, "끝")
plt.tight_layout()
out = os.path.join(HERE, 판본.out("그림확인_AI단일노드망.png"))
plt.savefig(out, dpi=110)
open(os.path.join(HERE, 판본.out("03_결과요약_AI단일노드망.md")), "w", encoding="utf-8").write("\n".join(L) + "\n")
print("\n".join(L))
