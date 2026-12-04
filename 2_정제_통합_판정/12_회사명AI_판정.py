# -*- coding: utf-8 -*-
"""AI 표현 공고(11_전처리_AI공고.py의 AI공고_통합.csv)의 AI 관련성을 판정하고 주 직무를 배정한다.

1단계 자동 제외: AI 태그가 없고, 제목에서 등록 회사명(법인 표기 제거, 띄어쓰기·가운데점 무시, '에이아이'='AI')을
               지우면 AI 표현이 남지 않는 공고. 판정 없이 제외.
2단계 판정표:   AI 태그가 없고, 회사명을 지운 뒤 남은 AI 표현이 모두 괄호([], (), 【】) 안에 있는 공고.
               규칙으로 '제안'(유형)과 '처리제안'을 채우고, '판정' 칸은 연구자가 채운다(제외 / 유지).
               제안 유형은 판정규칙_직무기능.py(직무 기능 × 괄호 속 AI의 성격).
2-2단계:       AI 태그가 없고 괄호 밖 제목에 AI가 있는 공고도 같은 기준으로 판정표에 올린다
               (판정규칙_직무기능.classify_title, 채용 중개 회사 공고는 3단계에서 빠지므로 올리지 않음).
               제목에는 없고 정식 항목 밖의 직무 키워드에만 AI 표기가 있는 공고는 '확인 필요'로 올린다.
판정 대상 아님: AI 태그가 있는 공고(기업이 직무 분류로 AI를 고름) → 유지.
3단계 채용 중개 회사 제외: 직무 태그에 '헤드헌팅' 또는 '서치펌'이 있는 공고(사람인 값)
               또는 flag_intermediary.py의 회사 단위 판정으로 통합 원자료에 분석제외가 표시된 공고(헤드헌팅, 파견·대행).
               결과 파일의 제외 사유 이름은 '헤드헌팅'으로 적힌다.

판정 반영: 판정표의 '판정'이 비어 있으면 '제안' 유형의 기본 처리(A·B·E 유지, 나머지 제외, 확인 필요는 잠정 제외)를 적용.
4단계 주 직무 배정: 직무 4개 이상·여러 직무 동시 모집 제목 제외, 2~3개는 키워드 다수결로 주 직무(주직무 열).
입력: AI공고_통합.csv, 태그_중분류소속.csv, 판정표_회사명AI.xlsx(연구자가 '판정'을 채운 판정표. 있으면 '판정'과 '메모'를 보존해 반영)
출력: 판정표_회사명AI.xlsx, AI공고_제외사유_통합.csv, AI공고_판정반영_통합.csv, 판정_집계.txt
실행: py -X utf8 12_회사명AI_판정.py
"""
import io
import os
import re
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import 판정규칙_직무기능 as RULE  # noqa: E402

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
AI_RE = re.compile(r"인공지능|(?<![A-Za-z])[Aa][Ii](?![A-Za-z])|(?<![A-Za-z])[Aa]\.[Ii]\.?(?![A-Za-z])")  # 대소문자 구분 없음
BR = re.compile(r"\[[^\]]*\]|\([^)]*\)|【[^】]*】")
LEGAL = re.compile(r"\(주\)|㈜|（주）|주식회사|\(유\)|유한회사|유한책임회사|\(재\)|재단법인|\(사\)|사단법인|농업회사법인|\(합\)|합자회사|"
                   r"\(학\)|학교법인|\(의\)|의료법인|Co\.,?\s*Ltd\.?|Inc\.?|Corp\.?|LLC", re.I)
SEPC = r"[\s·ㆍ・.,&\-_]"
NOT_AI = re.compile(r"Photoshop|포토샵|PDF|인디자인|InDesign|일러스트레이터 파일|편집,\s*AI,\s*브랜딩", re.I)
INTRO = re.compile(r"기업|상장|스타트업|플랫폼|솔루션|헬스케어|헬스테크|사업부|사업부문|Fintech|핀테크|신약|반도체|학습플랫폼|Leading|센터", re.I)
JOBISH = re.compile(r"활용|우대|필수|가능|경험|개발|엔지니어|담당|디렉터|제작|편집|운영|연구|분야|전환|Native|Agentic|Engineering", re.I)
DEFAULT = {"회사·브랜드명": "제외", "인공지능 아님": "제외", "회사·제품 소개": "제외", "직무 내용": "유지"}


def cores(c):
    k = re.sub(SEPC + "+", "", LEGAL.sub("", str(c)))
    return {x for x in {k, k.replace("에이아이", "AI")} if len(x) >= 2}


def strip_company(t, c):
    for k in cores(c):
        t = re.sub((SEPC + "*").join(map(re.escape, k)), " ", t, flags=re.I)
    return t


GENERIC = re.compile(r"금융|의료|헬스|보안|제조|교육|에듀|핀테크|물류|피지컬|생성형|버티컬|산업|Enterprise|Physical|Vision|Edu|Health", re.I)


def suggest(bracket, company, title):
    if NOT_AI.search(bracket):
        return "인공지능 아님"
    names = [k for k in cores(company) if len(k) >= 3]
    for b in BR.findall(title):  # 원래 제목의 괄호에 회사명과 세 글자 이상 겹치는 표현과 AI가 함께 있으면 회사·브랜드명
        if AI_RE.search(b):
            bb = re.sub(SEPC + "+", "", b)
            if any(k[i:i + 3].lower() in bb.lower() for k in names for i in range(len(k) - 2)):
                return "회사·브랜드명"
    m = re.match(r"\s*\[\s*([A-Za-z가-힣_]{2,12})\s*AI\s*\]", title)  # 제목 맨 앞 [OO AI] 형태의 브랜드
    if m and not GENERIC.search(m.group(1)):
        return "회사·브랜드명"
    if INTRO.search(bracket) and not JOBISH.search(bracket):
        return "회사·제품 소개"
    return "직무 내용"


a = pd.read_csv(os.path.join(HERE, "AI공고_통합.csv"), encoding="utf-8-sig", dtype={"id": str}, low_memory=False)
na = ~a["AI태그"]
stripped = [strip_company(t, c) for t, c in zip(a["제목"], a["회사"])]
left = pd.Series([bool(AI_RE.search(t)) for t in stripped], index=a.index)
left_out = pd.Series([bool(AI_RE.search(BR.sub(" ", t))) for t in stripped], index=a.index)
tai = a["AI제목"].astype(bool)
auto = na & tai & ~left
cand = na & tai & left & ~left_out

tg0 = (a["직무태그"].fillna("") + "|" + a["업종키워드"].fillna("")).str.split("|").map(set)
hh0 = tg0.map(lambda x: bool(x & {"헤드헌팅", "서치펌"})) | a["헤드헌팅판정"].astype(bool)
outside = na & left_out & ~hh0
kwonly = na & ~tai & a["AI키워드"].astype(bool) & ~hh0  # 제목에는 없고 직무 키워드에만 AI 표기(정식 항목 아님): 연구자 판정


def proc(kind):
    return "확인" if kind == "확인 필요" else "확인(묶음)" if "묶음" in kind else RULE.RANK[kind]


rows = []
for i in a.index[cand]:
    br = " / ".join(b for b in BR.findall(stripped[i]) if AI_RE.search(b))
    kind = RULE.classify(br, a.at[i, "제목"], suggest(br, a.at[i, "회사"], a.at[i, "제목"]) == "회사·브랜드명")
    rows.append(dict(id=a.at[i, "id"], 회사=a.at[i, "회사"], 제목=a.at[i, "제목"], 괄호속AI=br, 제안=kind,
                     처리제안=proc(kind), 판정="", 메모="", 구분="괄호 안 AI"))
for i in a.index[outside]:
    kind = RULE.classify_title(stripped[i], a.at[i, "제목"])
    rows.append(dict(id=a.at[i, "id"], 회사=a.at[i, "회사"], 제목=a.at[i, "제목"], 괄호속AI="", 제안=kind,
                     처리제안=proc(kind), 판정="", 메모="", 구분="괄호 밖 AI"))
for i in a.index[kwonly]:
    rows.append(dict(id=a.at[i, "id"], 회사=a.at[i, "회사"], 제목=a.at[i, "제목"], 괄호속AI=a.at[i, "AI키워드표기"], 제안="확인 필요",
                     처리제안="확인", 판정="", 메모="", 구분="직무 키워드 AI"))
J = pd.DataFrame(rows)
J["_o"] = J["처리제안"].map({"확인": 0, "확인(묶음)": 1, "제외": 2, "유지": 3})
J = J.sort_values(["_o", "제안", "구분", "제목"]).drop(columns="_o")[["id", "구분", "회사", "제목", "괄호속AI", "제안", "처리제안", "판정", "메모"]]
jp = os.path.join(HERE, "판정표_회사명AI.xlsx")
if os.path.exists(jp):  # 연구자가 채운 판정 보존
    old = pd.read_excel(jp, dtype={"id": str}).fillna("")
    keep = old.set_index("id")[["판정", "메모"]]
    J = J.set_index("id"); J.update(keep); J = J.reset_index()
    print("기존 판정표의 판정·메모를 보존함(새 후보는 덧붙임)")
J.to_excel(jp, index=False)
J["적용"] = [p if p in ("제외", "유지") else RULE.RANK[s] for p, s in zip(J["판정"], J["제안"])]
tg = (a["직무태그"].fillna("") + "|" + a["업종키워드"].fillna("")).str.split("|").map(set)  # 헤드헌팅·서치펌은 대개 업종 키워드 자리에 있음
hh_tag = tg.map(lambda x: bool(x & {"헤드헌팅", "서치펌"}))
hh_rule = a["헤드헌팅판정"].astype(bool)
reason = pd.Series("", index=a.index)
reason[auto] = "회사명 자동 제외"
jx = a["id"].isin(J.loc[J["적용"] == "제외", "id"])
reason[jx & (reason == "")] = "판정표 제외(" + a.loc[jx, "id"].map(J.set_index("id")["제안"]).fillna("") + ")"
hh = hh_tag | hh_rule
reason[hh & (reason == "")] = "헤드헌팅"
# 4단계 주 직무 배정: 공고마다 직무(사람인 중분류) 하나.
#   직무를 4개 이상 고른 공고, 제목이 여러 직무 동시 모집(각 부문·부문별·전 직군·분야별 등)인 공고는 제외.
#   2~3개를 고른 공고는 직무 키워드(job_code)의 주중분류(태그_중분류소속.csv) 다수결로 주 직무를 정하고, 동률이거나 정할 수 없으면 제외.
from collections import Counter  # noqa: E402
home = pd.read_csv(os.path.join(HERE, "태그_중분류소속.csv"), encoding="utf-8-sig").set_index("태그")["주중분류"].to_dict()
mids = a["중분류"].fillna("").map(lambda s: [x for x in s.split("|") if x])
tagl = a["직무태그"].fillna("").map(lambda s: [t for t in s.split("|") if t])
MULTI = re.compile(r"각\s*부문|부문별|전\s*직군|분야별|각\s*분야|직군별|전\s*부문|\d+\s*개\s*(?:부문|직무|분야)")


def primary(ts, ms):
    if len(ms) == 1:
        return ms[0]
    c = Counter(home.get(t) for t in ts if home.get(t) in ms)
    if not c:
        return None
    top = c.most_common()
    return None if len(top) > 1 and top[0][1] == top[1][1] else top[0][0]


a["주직무"] = [primary(t, m) if len(m) < 4 else None for t, m in zip(tagl, mids)]
free = reason == ""
reason[free & (mids.map(len) >= 4)] = "직무 4개 이상"
reason[(reason == "") & a["제목"].fillna("").str.contains(MULTI)] = "여러 직무 동시 모집 제목"
reason[(reason == "") & a["주직무"].isna()] = "주 직무를 정할 수 없음"
a["제외사유"] = reason
a.to_csv(os.path.join(HERE, "AI공고_제외사유_통합.csv"), index=False, encoding="utf-8-sig")
out = a[reason == ""].drop(columns=["제외사유"])
out.to_csv(os.path.join(HERE, "AI공고_판정반영_통합.csv"), index=False, encoding="utf-8-sig")

L = [f"AI 표현 공고 {len(a):,}건",
     f"1단계 자동 제외 {int(auto.sum())}건",
     f"2단계 판정표 {len(J)}건(괄호 안 {int((J['구분'] == '괄호 안 AI').sum())}, 괄호 밖 {int((J['구분'] == '괄호 밖 AI').sum())}): 제안 " + ", ".join(f"{k} {v}" for k, v in J["제안"].value_counts().items()),
     f"  연구자 판정 채움 {int((J['판정'] != '').sum())}건, 비어 있어 제안 기본 처리로 잠정 적용 {int((J['판정'] == '').sum())}건",
     f"  제외 {int((J['적용'] == '제외').sum())}건, 유지 {int((J['적용'] == '유지').sum())}건",
     f"3단계 헤드헌팅: 태그 {int(hh_tag.sum())}건, 판정 규칙 {int(hh_rule.sum())}건, 합집합 {int(hh.sum())}건 (앞 단계와 겹치지 않는 추가 제외 {int((reason == '헤드헌팅').sum())}건)",
     "제외 사유별: " + ", ".join(f"{k} {v}" for k, v in reason[reason != ""].value_counts().items()),
     f"분석 대상 {len(out):,}건 (제외 합계 {int((reason != '').sum())}건)"]
print("\n".join(L))
open(os.path.join(HERE, "판정_집계.txt"), "w", encoding="utf-8").write("\n".join(L) + "\n")
