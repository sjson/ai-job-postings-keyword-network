# -*- coding: utf-8 -*-
r"""연구질문 2: IT 세부 직무 안에서의 특화지수와 회사 단위 재표집 95% 구간.

세부 직무 = IT 직무(주 직무 IT개발·데이터) 공고 가운데 그 직무 키워드가 있는 공고(겹침 허용, 사람인에 소분류가 없음).
기준 = 그 세부 직무의 전체 공고(AI 채용공고 + 일반 채용공고, 36과 같은 정의). 특화지수와 구간은 41과 같은 방식
(회사 가중 1/n, 회사 복원 추출 1,000회, 백분위 구간). 많은 쪽 = AI 채용공고 안 비율 5% 이상이며 하한 > 1. 세부 직무 키워드 자신은 뺀다.
출력: IT세부직무_특화_{판본}.xlsx, 03_결과요약_IT세부직무_{판본}.md
"""
import os
import sys
from collections import Counter

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(HERE, "36_AI단일노드망.py"), encoding="utf-8").read().split("JOBS = [")[0]
g36 = {"__file__": os.path.join(HERE, "36_AI단일노드망.py"), "__name__": "g36"}
exec(compile(_src, "36", "exec"), g36)
A, pj, cand, 판본 = g36["A"], g36["pj"], g36["cand"], g36["판본"]
J = "IT개발·데이터"
SUBS = ["백엔드/서버개발", "웹개발", "프론트엔드", "앱개발", "데이터엔지니어", "데이터분석가", "SE(시스템엔지니어)", "임베디드", "정보보안", "인프라"]
AIBUNDLE = {"머신러닝", "딥러닝", "Tensorflow", "Pytorch", "NLP(자연어처리)", "챗봇", "컴퓨터비전", "영상처리", "이미지프로세싱", "신경망", "알고리즘개발", "데이터 사이언티스트"}
B, MIN_AI_SHARE, SEED = 1000, 0.05, 20261017

ai = A[A["id"].map(pj) == J]
base = A[(~A["id"].isin(cand)) & A["시점"].isin(["9월", "10월"]) & (A["주직무_원"] == J)]
D = pd.concat([ai.assign(AI=True), base.assign(AI=False)]).reset_index(drop=True)
tags = [set(t) for t in D["tags"]]
isai = D["AI"].values
comp = D["company.detail.name"].fillna("").values
rng = np.random.default_rng(SEED)
rows, summ = [], []
for s in SUBS:
    idx = np.array([i for i, t in enumerate(tags) if s in t])
    sub_ai = isai[idx]
    vocab = sorted({t for i in idx for t in tags[i]} - {s})
    vi = {t: k for k, t in enumerate(vocab)}
    X = np.zeros((len(idx), len(vocab)))
    for r, i in enumerate(idx):
        for t in tags[i] - {s}:
            X[r, vi[t]] = 1
    cc, inv = np.unique(comp[idx], return_inverse=True); nc = np.bincount(inv)

    def spec(mult):
        w = mult[inv] / nc[inv]
        W, Wa = w.sum(), (w * sub_ai).sum()
        f, fa = X.T @ w, X.T @ (w * sub_ai)
        with np.errstate(divide="ignore", invalid="ignore"):
            return (fa / Wa) / (f / W), fa / Wa
    obs, aishare = spec(np.ones(len(cc)))
    boot = np.array([spec(rng.multinomial(len(cc), np.full(len(cc), 1 / len(cc))).astype(float))[0] for _ in range(B)])
    lo, hi = np.nanpercentile(boot, 2.5, axis=0), np.nanpercentile(boot, 97.5, axis=0)
    ok = (aishare >= MIN_AI_SHARE) & (lo > 1)
    order = [k for k in np.argsort(-np.nan_to_num(obs)) if ok[k]]
    for rank, k in enumerate(order, 1):
        rows.append(dict(세부직무=s, 순위=rank, 키워드=vocab[k], 특화지수=round(obs[k], 2), 하한=round(lo[k], 2), 상한=round(hi[k], 2),
                         AI안비율=round(aishare[k], 3), AI기술묶음=vocab[k] in AIBUNDLE))
    top5 = [vocab[k] for k in order[:5]]
    kn = np.array([len(tags[i] - {s}) for i in idx])  # 공고당 키워드 수(세부 직무 키워드 제외)
    summ.append(dict(세부직무=s, AI공고=int(sub_ai.sum()), 일반공고=int((~sub_ai).sum()), 회사=len(cc), 상대적으로많은키워드수=len(order),
                     AI공고_평균키워드수=round(float(kn[sub_ai].mean()), 2), 일반공고_평균키워드수=round(float(kn[~sub_ai].mean()), 2),
                     상위5=", ".join(f"{vocab[k]} {obs[k]:.1f}({lo[k]:.1f}~{hi[k]:.1f})" for k in order[:5]),
                     상위5중AI기술묶음=sum(t in AIBUNDLE for t in top5)))
    print(s, summ[-1]["AI공고"], summ[-1]["일반공고"], "|", summ[-1]["상위5"], "| 묶음", summ[-1]["상위5중AI기술묶음"])
R, S = pd.DataFrame(rows), pd.DataFrame(summ)
# 세부 직무 여러 곳에서 공통으로 「많은 쪽」에 든 키워드
cnt = Counter(R["키워드"]); common = [(k, v) for k, v in cnt.most_common() if v >= 5]
print("여러 세부 직무에서 공통(5곳 이상):", common)
with pd.ExcelWriter(os.path.join(HERE, 판본.out("IT세부직무_특화.xlsx"))) as wr:
    S.to_excel(wr, sheet_name="요약", index=False); R.to_excel(wr, sheet_name="키워드", index=False)
    pd.DataFrame(common, columns=["키워드", "세부직무수"]).to_excel(wr, sheet_name="공통", index=False)
L = [f"# IT 세부 직무 안 특화지수(판본 {판본.VER})", "", "자동 생성(46_IT세부직무_특화.py). 회사 복원 추출 1,000회 95% 구간, 많은 쪽 = AI 안 비율 5% 이상, 하한 > 1.", "",
     "| 세부 직무 | AI 공고 | 일반 공고 | 회사 | 상위 5(특화지수, 95% 구간) | 상위 5 중 AI 기술 키워드 |", "|---|---|---|---|---|---|"]
L += [f"| {r.세부직무} | {r.AI공고} | {r.일반공고} | {r.회사} | {r.상위5} | {r.상위5중AI기술묶음} |" for r in S.itertuples()]
L += ["", "여러 세부 직무(5곳 이상)에서 공통으로 상대적으로 많은 키워드: " + ", ".join(f"{k}({v}곳)" for k, v in common)]
open(os.path.join(HERE, 판본.out("03_결과요약_IT세부직무.md")), "w", encoding="utf-8").write("\n".join(L) + "\n")
