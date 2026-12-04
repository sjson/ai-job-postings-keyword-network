# -*- coding: utf-8 -*-
r"""공고 제목에서 AI가 어떤 말과 붙어 쓰이는지 정리하는 제목 처리 규칙.

대상: AI공고_판정반영_통합.csv 중 제목에 AI·인공지능이 있는 공고.
처리:
  ① 제목에서 등록 회사명을 지운다(12_회사명AI_판정.py와 같은 규칙). HTML 기호(&amp;)는 되돌린다.
  ② kiwi 형태소 분석으로 일반명사(NNG), 고유명사(NNP), 영문(SL)만 남긴다. 명사 뒤 접미사(형, 적)는 앞 명사에 붙인다(생성형).
     '인공지능'은 'AI'로 통일, 영문은 대문자 약어는 그대로, 나머지는 첫 글자만 대문자.
  ③ AI 결합어: 제목의 AI마다 바로 뒤 단어와 묶어 'AI ○○', 바로 앞 단어와 묶어 '○○ AI' 노드를 만든다(불용어는 건너뜀).
     묶인 단어는 따로 세지 않는다. 앞뒤가 모두 불용어라 묶이지 않은 AI는 노드로 두지 않는다(모든 노드에 붙는 허브가 되므로).
  ④ 불용어(채용 상투어, 지역명, 고용형태·경력·학력 표현, 한 글자 한글)는 아래 STOP 목록 그대로 뺀다.
38_MRQAP_전수.py가 이 파일의 자료 불러오기와 제목 처리 규칙을 불러 쓴다.
"""
import html
import io
import os
import re
import sys
from collections import Counter

import numpy as np
import pandas as pd
from kiwipiepy import Kiwi

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# 자료 불러오기
U = pd.read_csv(os.path.join(HERE, "AI공고_판정반영_통합.csv"), encoding="utf-8-sig", dtype={"id": str}, low_memory=False)
U["개발활용"] = U["IT구성"].map({"IT 단독": "AI 개발", "IT와 다른 직종": "개발·활용 겸", "IT 미선택": "AI 활용"})
U["학력5"] = U["학력"].replace({"석사": "대학원", "박사": "대학원"}).where(lambda x: x != "미기재")
U["경력3"] = U["경력"].replace({"신입": "신입 포함", "신입·경력": "신입 포함"}).where(lambda x: x != "미기재")
U["권역3"] = U["권역"].where(U["권역"].isin(["서울", "경기·인천", "비수도권"]))
U["고용"] = np.where(U["정규직단독"], "정규직 단독", "그 외")

AI_RE = re.compile(r"인공지능|(?<![A-Za-z])AI(?![A-Za-z])|(?<![A-Za-z])A\.I\.?(?![A-Za-z])")
LEGAL = re.compile(r"\(주\)|㈜|（주）|주식회사|\(유\)|유한회사|\(재\)|재단법인|\(사\)|사단법인|Co\.,?\s*Ltd\.?|Inc\.?|Corp\.?", re.I)
SEPC = r"[\s·ㆍ・.,&\-_]"
STOP = set("""채용 모집 구인 공고 모심 영입 초빙 찾음 인재 인원 직원 사원 담당 담당자 팀원 팀장 경력 신입 경력직 신입직 경력자 신입사원 정규직 계약직
정규 계약 전환 인턴 인턴십 프리랜서 파트 파트타임 아르바이트 알바 기간제 파견 위촉 재택 근무 상주 출퇴근 연봉 성과급 급여 협의 우대 필수 가능 가능자
무관 이상 이하 미만 년 년차 명 급 부문 분야 직군 직무 포지션 수시 상시 상반기 하반기 공개 대규모 본사 지사 지점 회사 기업 당사 그룹 계열사
하이 고졸 초대졸 대졸 학사 석사 박사 졸업 서울 경기 인천 부산 대구 대전 광주 울산 세종 강원 충북 충남 전북 전남 경북 경남 제주 전국 강남 강북 판교
성수 구로 가산 마곡 분당 수원 성남 송파 서초 마포 영등포 금천 여의도 역삼 선릉 홍대 용산 종로 중구 동탄 평택 천안 청주 창원 김해 해외 국내 지역
주니어 시니어 미들 리드 매니저급 과장 차장 부장 대리 주임 실장 이사 임원 사원급 과장급 차장급 부장급 대리급 함께 성장 가족 동료 오픈 포지션
NEW New Hiring hiring Recruit 모집중 진행 마감 시 및 등 외 중 각 전 후 내 위 신규 추가 충원 결원 대체 육아휴직""".split())
STOP_EN = {s.lower() for s in STOP if re.fullmatch(r"[A-Za-z]+", s)}
kiwi = Kiwi()


def cores(c):
    k = re.sub(SEPC + "+", "", LEGAL.sub("", str(c)))
    return {x for x in {k, k.replace("에이아이", "AI")} if len(x) >= 2}


def clean_title(t, c):
    t = html.unescape(str(t))
    for k in cores(c):
        t = re.sub((SEPC + "*").join(map(re.escape, k)), " ", t, flags=re.I)
    return re.sub(r"[\[\]()【】{}<>|/·~!@#$%^*=:;,?\"'“”‘’]", " ", t)


def norm_en(w):
    if w.upper() in ("AI", "LLM", "AX", "DX", "UX", "UI", "PM", "PO", "SW", "HW", "IT", "ML", "CS", "BD", "QA", "SaaS".upper(), "R&D", "CV", "NLP", "AIOT"):
        return {"SAAS": "SaaS", "AIOT": "AIoT"}.get(w.upper(), w.upper())
    if w.isupper():
        return w
    return w[:1].upper() + w[1:].lower() if w.isascii() else w


def tokens(t):
    """명사·영문만. 원문에서 띄어쓰기 없이 붙어 있던 한글 명사는 한 단어로 다시 붙인다(딥러닝, 자율주행, 유지보수)."""
    out, end, kor = [], -1, False
    for tk in kiwi.tokenize(t):
        if tk.tag == "XSN" and out and tk.form in ("형", "적") and tk.start == end:
            out[-1] += tk.form; end = tk.start + tk.len; continue
        if tk.tag in ("NNG", "NNP"):
            w = "AI" if tk.form == "인공지능" else tk.form
            if w != "AI" and kor and tk.start == end and out and out[-1] != "AI":
                out[-1] += w
            else:
                out.append(w)
            kor = w != "AI"; end = tk.start + tk.len
        elif tk.tag == "SL":
            out.append(norm_en(tk.form)); kor = False; end = tk.start + tk.len
        else:
            kor = False
    return out


def is_stop(w):
    return (w in STOP or w.lower() in STOP_EN or re.fullmatch(r"\d+", w) is not None
            or (len(w) == 1 and not w.isascii()) or (len(w) == 1 and w.isascii() and w not in ("C", "R")))


def title_doc(t, c):
    tk = tokens(clean_title(t, c)); used, nodes = set(), []
    for k, w in enumerate(tk):
        if w != "AI":
            continue
        used.add(k)
        nx_ = next((j for j in range(k + 1, len(tk)) if not is_stop(tk[j])), None)
        pv = next((j for j in range(k - 1, -1, -1) if not is_stop(tk[j])), None)
        if nx_ is not None and nx_ == k + 1 or (nx_ is not None and all(is_stop(tk[j]) for j in range(k + 1, nx_)) and nx_ - k <= 2):
            if tk[nx_] != "AI":
                nodes.append(f"AI {tk[nx_]}"); used.add(nx_)
        if pv is not None and (pv == k - 1 or (k - pv <= 2 and all(is_stop(tk[j]) for j in range(pv + 1, k)))):
            if tk[pv] != "AI" and pv not in used:
                nodes.append(f"{tk[pv]} AI"); used.add(pv)
    nodes += [w for j, w in enumerate(tk) if j not in used and not is_stop(w) and w != "AI"]
    return frozenset(nodes)


title_ai = U["AI제목"].astype(bool).values
tdocs = np.array([title_doc(t, c) if a else frozenset() for t, c, a in zip(U["제목"], U["회사"], title_ai)], dtype=object)

