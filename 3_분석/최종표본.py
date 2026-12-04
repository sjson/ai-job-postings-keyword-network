# -*- coding: utf-8 -*-
"""최종 자료 보정: 독립 판정 협의 결과와 제목 우선 주 직무 규칙을 반영한다.

정제, 통합, 판정 단계의 산출 파일(2_정제_통합_판정 폴더)은 고치지 않는다. build()가 이 폴더에 보정한 AI공고_제외사유_통합.csv, AI공고_판정반영_통합.csv, 기업규모_통합.csv를 쓰고,
36_AI단일노드망.py가 patch_raw()로 일반 채용공고의 주 직무와 분리 공고를 같은 규칙으로 맞춘다.

1부 AI 관련성: 독립 판정 표본의 협의 결과와, 같은 유형이어서 같은 판정을 적용한 공고(아래 DROP, ADD의 공고 id)
2부 주 직무: 제목 우선 규칙(후보 직무의 직무명이 제목에 하나만 있으면 그 직무, 없거나 둘 이상이면 키워드 다수결)
            + 규칙으로 잡히지 않는 협의 결과 6건 개별 반영
여러 직무: 제목에 두 직무가 명시되고 키워드도 갈리는 2건은 키워드를 소속 분류로 나눠 분리(채용 조건, AI 여부는 공고 단위라 양쪽 같음)
일반 채용공고: 같은 제목 우선 규칙과 여러 직무 동시 모집 제목 제외를 일반 채용공고에도 적용
"""
import os
import re

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "2_정제_통합_판정")  # 정제, 통합, 판정 단계의 산출 파일이 있는 곳

# ── 2부 제목 우선 규칙 ──
EXC = r"사업\s*개발|상품\s*개발|신약\s*개발|교육\s*개발|콘텐츠\s*개발|과정\s*개발|연구\s*개발|R&D\s*개발"
RULES = {"연구·R&D": r"(?<!전문)연구원|연구직|연구소",
         "교육": r"강사|교사|튜터|교육\s*운영",
         "IT개발·데이터": r"개발자|프로그래머|아키텍트|개발|소프트웨어\s*엔지니어|SW\s*엔지니어|(?<![가-힣])데이터\s*분석가",
         "기획·전략": r"컨설턴트"}
MULTI = re.compile(r"각\s*부문|부문별|전\s*직군|분야별|각\s*분야|직군별|전\s*부문|\d+\s*개\s*(?:부문|직무|분야)")  # 12_회사명AI_판정.py와 같음


def title_job(title, mids):
    """mids: 중분류 목록. 2~3개일 때만 적용. 후보 직무의 직무명이 제목에 하나만 있으면 그 직무, 아니면 None."""
    if not (2 <= len(mids) <= 3):
        return None
    t2 = re.sub(EXC, " ", str(title))
    hit = [j for j, p in RULES.items() if j in mids and re.search(p, t2)]
    return hit[0] if len(hit) == 1 else None


# ── 1부: 제외로 바꿈(id: 유형) ──
DROP = {
    "55152940": "회사·브랜드·기관명",   # 표본 42번 협의: AI가 들어간 이름의 사업의 행정 인력
    "54311353": "D 업무 대상만",        # 표본 46번 협의: AI 캐릭터의 대사를 쓰는 작가
    "55193536": "D 업무 대상만",        # 표본 97번 협의: 강사가 아닌 교육 운영(AI 교육 서비스가 업무 대상)
    "55103903": "회사·브랜드·기관명",   # 42번 같은 유형(대학 사업단 센터 이름)
    "54702931": "회사·브랜드·기관명",   # 42번 같은 유형(학원 이름)
    "55062573": "회사·브랜드·기관명",   # 42번 같은 유형(대학 부설 연구원의 인재양성사업)
    "55027345": "D 업무 대상만",        # 46번 같은 유형(AI 캐릭터 서비스 마케터)
    "55178212": "D 업무 대상만",        # 97번 같은 유형(교육 운영 지원 퍼실리테이터)
    "54787886": "D 업무 대상만",        # 97번 같은 유형(교육운영PM)
    "54750773": "D 업무 대상만",        # 97번 같은 유형(교육운영 담당자)
    "54989747": "D 업무 대상만",        # 97번 같은 유형(AI개발자 과정 운영매니저)
    "55122309": "인공지능 아님",        # 추가 확인: IB Math AA, AI(과목명)
    "55116281": "D 업무 대상만",        # 추가 확인: AI 영어 학습앱(제품) 강사
}
# ── 1부: 포함으로 바꿈 ──
ADD = {"55145825": "E AI 활용 표현",       # 표본 12번 협의: AI 활용 디자인
       "55072520": "E AI 활용 표현",       # 12번 같은 유형(같은 회사 마케터)
       "54971550": "B 개발 과정 비개발",   # 표본 52번 협의: AI 스타트업 사업 기획자(PM)
       "54929720": "B 개발 과정 비개발"}   # 52번 같은 공고 재게시
# ── 2부: 규칙으로 잡히지 않는 협의 결과(표본 번호) ──
JOB_FIX = {"55040212": "기획·전략",   # 10번
           "55060509": "기획·전략",   # 18번
           "55026485": "연구·R&D",    # 20번
           "54927586": "연구·R&D",    # 48번
           "55133817": "디자인",      # 57번
           "55147044": "IT개발·데이터"}  # 62번(기업이 IT를 고르지 않았으나 협의 결과)
# ── 여러 직무 분리: 원 id → (원 id에 남는 직무, 새 공고 직무, 새 id). 새 공고에는 새 공고 직무 소속 키워드만 간다 ──
SPLIT = {"54797152": ("디자인", "IT개발·데이터", "954797152"),
         "55084807": ("마케팅·홍보·조사", "IT개발·데이터", "955084807")}


def _home():
    h = pd.read_csv(os.path.join(SRC, "태그_중분류소속.csv"), encoding="utf-8-sig")
    return {str(t): j for t, j in zip(h["태그"], h["주중분류"])}, {str(t).lower(): j for t, j in zip(h["태그"], h["주중분류"])}


def build():
    E = pd.read_csv(os.path.join(SRC, "AI공고_제외사유_통합.csv"), encoding="utf-8-sig", dtype={"id": str}, low_memory=False)
    U0 = pd.read_csv(os.path.join(SRC, "AI공고_판정반영_통합.csv"), encoding="utf-8-sig", dtype={"id": str}, low_memory=False)
    assert set(U0["id"]) == set(E.loc[E["제외사유"].isna(), "id"]) and E["id"].is_unique
    E = E.set_index("id", drop=False)
    log = []

    def note(i, kind, before, after):
        log.append({"id": i, "제목": E.at[i, "제목"] if i in E.index else "", "변경": kind, "전": before, "후": after})

    mids = E["중분류"].fillna("").map(lambda s: [x for x in s.split("|") if x])
    # 1부
    for i, typ in DROP.items():
        b = E.at[i, "제외사유"]
        E.at[i, "제외사유"] = f"판정표 제외({typ})"
        note(i, "1부 제외", "포함" if pd.isna(b) else b, E.at[i, "제외사유"])
    for i, typ in ADD.items():
        b = E.at[i, "제외사유"]
        assert str(b).startswith("판정표 제외"), (i, b)
        E.at[i, "제외사유"] = None
        note(i, "1부 포함", b, f"포함({typ})")
    # 2부 제목 우선 규칙: 판정을 통과한 공고(사유 없음 또는 주 직무 미결정)
    elig = E["제외사유"].isna() | (E["제외사유"] == "주 직무를 정할 수 없음")
    for i in E.index[elig]:
        tj = title_job(E.at[i, "제목"], mids[i])
        if tj is None:
            continue
        old = E.at[i, "주직무"]
        if E.at[i, "제외사유"] == "주 직무를 정할 수 없음":
            E.at[i, "제외사유"] = None; E.at[i, "주직무"] = tj
            note(i, "2부 제목 규칙(동률에서 들어옴)", "정할 수 없음", tj)
        elif tj != old:
            E.at[i, "주직무"] = tj
            note(i, "2부 제목 규칙", old, tj)
    for i, j in JOB_FIX.items():
        assert pd.isna(E.at[i, "제외사유"]), i
        old = E.at[i, "주직무"]; E.at[i, "주직무"] = j
        note(i, "2부 협의 개별", old, j)
    # 1부 포함 공고의 주 직무가 정해졌는지(4개 이상, 여러 직무 제목, 동률이면 해당 사유)
    for i in ADD:
        if len(mids[i]) >= 4:
            E.at[i, "제외사유"] = "직무 4개 이상"
        elif MULTI.search(str(E.at[i, "제목"])):
            E.at[i, "제외사유"] = "여러 직무 동시 모집 제목"
        elif pd.isna(E.at[i, "주직무"]):
            E.at[i, "제외사유"] = "주 직무를 정할 수 없음"
        if pd.notna(E.at[i, "제외사유"]):
            note(i, "1부 포함 공고가 다른 사유로 빠짐", "", E.at[i, "제외사유"])
    # 여러 직무 분리
    home, _ = _home()
    new_rows = []
    for i, (j1, j2, nid) in SPLIT.items():
        assert pd.isna(E.at[i, "제외사유"]) and nid not in E.index
        tags = [t for t in str(E.at[i, "직무태그"]).split("|") if t]
        t2 = [t for t in tags if home.get(t) == j2]; t1 = [t for t in tags if t not in t2]
        assert t1 and t2
        r = E.loc[i].copy()
        E.at[i, "직무태그"] = "|".join(t1); E.at[i, "직무태그수"] = len(t1); E.at[i, "주직무"] = j1
        E.at[i, "중분류"] = j1; E.at[i, "중분류수"] = 1; E.at[i, "IT구성"] = "IT 단독" if j1 == "IT개발·데이터" else "IT 미선택"
        r["id"] = nid; r["직무태그"] = "|".join(t2); r["직무태그수"] = len(t2); r["주직무"] = j2
        r["중분류"] = j2; r["중분류수"] = 1; r["IT구성"] = "IT 단독" if j2 == "IT개발·데이터" else "IT 미선택"
        new_rows.append(r)
        note(i, "여러 직무 분리", f"{len(tags)}개 키워드 한 공고", f"{j1} {len(t1)}개 / {j2} {len(t2)}개(새 id {nid})")
    E = pd.concat([E, pd.DataFrame(new_rows).set_index("id", drop=False)])
    E = E.reset_index(drop=True)
    E.to_csv(os.path.join(HERE, "AI공고_제외사유_통합.csv"), index=False, encoding="utf-8-sig")
    U = E[E["제외사유"].isna()].drop(columns=["제외사유"])
    U.to_csv(os.path.join(HERE, "AI공고_판정반영_통합.csv"), index=False, encoding="utf-8-sig")
    S = pd.read_csv(os.path.join(SRC, "기업규모_통합.csv"), encoding="utf-8-sig", dtype={"id": str})
    add = []
    for i, (_, _, nid) in SPLIT.items():
        r = S[S["id"] == i].copy(); r["id"] = nid; add.append(r)
    pd.concat([S] + add).to_csv(os.path.join(HERE, "기업규모_통합.csv"), index=False, encoding="utf-8-sig")
    L = pd.DataFrame(log)
    L.to_csv(os.path.join(HERE, "보정내역.csv"), index=False, encoding="utf-8-sig")
    return E, U, L


def patch_raw(A, HOME):
    """36에서 호출. 일반 채용공고의 주 직무에 같은 제목 규칙과 여러 직무 제목 제외를 적용하고, 분리 공고의 키워드를 나눈다.
    A: 36의 원자료(tags, mids, 주직무_원, position.title). HOME: 태그 → 주중분류."""
    t = A["position.title"].fillna("")
    tj = [title_job(x, m) for x, m in zip(t, A["mids"])]
    A["주직무_원"] = [a if a else b for a, b in zip(tj, A["주직무_원"])]
    A.loc[t.str.contains(MULTI).values, "주직무_원"] = None
    add = []
    for i, (j1, j2, nid) in SPLIT.items():
        idx = A.index[A["id"] == i]
        assert len(idx) == 1, (i, len(idx))
        k = idx[0]
        tags = A.at[k, "tags"]
        t2 = frozenset(x for x in tags if HOME.get(x) == j2); t1 = frozenset(x for x in tags if x not in t2)
        assert t1 and t2, (i, tags)
        r = A.loc[k].copy(); r["id"] = nid; r["tags"] = t2; r["주직무_원"] = None
        A.at[k, "tags"] = t1; A.at[k, "주직무_원"] = None
        add.append(r)
    return pd.concat([A, pd.DataFrame(add)], ignore_index=True)


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    E, U, L = build()
    print("보정 내역", len(L)); print(L["변경"].value_counts().to_string())
    m = U["시점"].isin(["9월", "10월"])
    print("AI 채용공고", int(m.sum()), "IT", int((m & (U["주직무"] == "IT개발·데이터")).sum()), "비IT", int((m & (U["주직무"] != "IT개발·데이터")).sum()))
