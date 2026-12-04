# -*- coding: utf-8 -*-
"""연구질문 2의 군집 서술 점검: Louvain 시드 0~29에서 본문 문장이 몇 번 성립하는지 센다.
41_RQ2_리프트구간.py와 같은 망(상위 40개 키워드 + AI 표시 노드, 5건 이상 쌍, 회사 가중 Jaccard, 해상도 1).
출력: 군집_시드30.xlsx, 군집_시드30.md"""
import os
import sys
from itertools import combinations

import networkx as nx
import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ.setdefault("VER", "A")
_src = open(os.path.join(HERE, "36_AI단일노드망.py"), encoding="utf-8").read().split("JOBS = [")[0]
g = {"__file__": os.path.join(HERE, "36_AI단일노드망.py"), "__name__": "g36"}
exec(compile(_src, "36", "exec"), g)
A, pj, cand = g["A"], g["pj"], g["cand"]
JOBS = ["디자인", "마케팅·홍보·조사", "기획·전략", "미디어·문화·스포츠", "연구·R&D", "IT개발·데이터"]
SEEDS = range(30)
R = pd.read_excel(os.path.join(HERE, "RQ2_리프트구간_A.xlsx"), sheet_name="리프트")
rows, summ, L = [], [], ["# 군집 서술의 시드 30개 점검", ""]
for J in JOBS:
    ai = A[A["id"].map(pj) == J]
    base = A[(~A["id"].isin(cand)) & A["시점"].isin(["9월", "10월"]) & (A["주직무_원"] == J)]
    D = pd.concat([ai.assign(AI=True), base.assign(AI=False)])
    docs = [set(t) for t in D["tags"]]
    cc, uniq = pd.factorize(D["company.detail.name"].fillna(""))
    w = 1.0 / np.bincount(cc)[cc]
    f = {}
    for d, wi in zip(docs, w):
        for t in d:
            f[t] = f.get(t, 0.0) + wi
    V = sorted(f, key=lambda t: (-f[t], t))[:40]
    X = np.array([[t in d for t in V] for d in docs], dtype=float)
    VA = ["AI"] + V
    XA = np.column_stack([D["AI"].values.astype(float), X])
    fw = (XA * w[:, None]).sum(0); co = XA.T @ XA; cw = XA.T @ (XA * w[:, None])
    G = nx.Graph(); G.add_nodes_from(VA)
    for a, b in combinations(range(len(VA)), 2):
        if co[a, b] >= 5:
            G.add_edge(VA[a], VA[b], weight=cw[a, b] / (fw[a] + fw[b] - cw[a, b]))
    with_ai = {k: 0 for k in V}; largest_strict = largest_tie = 0; sizes_ai = []; pair = np.zeros((len(V), len(V)), int)
    for s in SEEDS:
        comms = nx.community.louvain_communities(G, weight="weight", seed=s)
        cid = {n: k for k, c in enumerate(comms) for n in c}
        sz = [len([n for n in c if n != "AI"]) for c in comms]
        mine = sz[cid["AI"]]; sizes_ai.append(mine)
        others = [x for k, x in enumerate(sz) if k != cid["AI"]]
        largest_strict += int(mine > max(others)); largest_tie += int(mine >= max(others))
        for k in V:
            with_ai[k] += int(cid[k] == cid["AI"])
        lab = np.array([cid[k] for k in V]); pair += (lab[:, None] == lab[None, :])
    dj = R[R["직무"] == J]
    blue = list(dj[dj["많은쪽"]].sort_values("리프트", ascending=False)["키워드"].head(5))
    for k in V:
        rows.append(dict(직무=J, 키워드=k, AI와같은군집_횟수=with_ai[k], 그림3파란=k in blue))
    summ.append(dict(직무=J, AI군집이가장큼_횟수=largest_strict, AI군집이가장크거나동률_횟수=largest_tie, AI군집크기_최소=min(sizes_ai), AI군집크기_최대=max(sizes_ai),
                     항상같은군집=", ".join(k for k in V if with_ai[k] == 30), 일부만=", ".join(f"{k}({with_ai[k]})" for k in V if 0 < with_ai[k] < 30)))
    L += [f"## {J}", f"- AI 표시 노드의 군집이 가장 큼 {largest_strict}/30 (동률 포함 {largest_tie}/30), 군집 크기 {min(sizes_ai)}~{max(sizes_ai)}",
          f"- 30번 모두 AI 표시 노드와 같은 군집: {summ[-1]['항상같은군집'] or '없음'}",
          f"- 일부 시드에서만: {summ[-1]['일부만'] or '없음'}",
          f"- 그림 3 파란 키워드: " + ", ".join(f"{k}({with_ai[k]}/30)" for k in blue), ""]
    if J == "연구·R&D":
        ix = {k: i for i, k in enumerate(V)}
        for a, b in [("반도체", "이화학시험"), ("반도체", "시료분석"), ("학술연구", "임상시험")]:
            if a in ix and b in ix:
                L.append(f"- {a}와 {b}가 같은 군집: {pair[ix[a], ix[b]]}/30")
        L.append("")
with pd.ExcelWriter(os.path.join(HERE, "군집_시드30.xlsx")) as wr:
    pd.DataFrame(summ).to_excel(wr, sheet_name="요약", index=False); pd.DataFrame(rows).to_excel(wr, sheet_name="키워드별", index=False)
open(os.path.join(HERE, "군집_시드30.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
print("\n".join(L))
