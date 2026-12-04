# -*- coding: utf-8 -*-
r"""통합 원자료에서 AI 표현이 있는 공고를 뽑고, 채용 조건을 사람인 값 그대로 정리한다.

AI 표현 공고 = 기업이 고른 직무 키워드(position.job-code.name)에 'AI(인공지능)'이 있거나,
              기업이 쓴 공고 제목(position.title)에 'AI' 또는 '인공지능'이 있거나,
              정식 항목 밖의 직무 키워드에 'AI' 또는 '인공지능' 표기가 있는 공고.
              'AI'는 앞뒤가 영문자가 아닐 때만 셈(MAIL, TRAIN 같은 단어 속 글자는 제외). 대소문자 구분 없음. 제목은 'A.I.' 표기도 셈.
이 단계의 공고는 후보이며, AI 관련성 판정과 주 직무 배정은 12_회사명AI_판정.py에서 한다.

입력: _자료\사람인_통합_9월10월.csv.gz(30_통합원자료.py)
출력: AI공고_통합.csv, 태그_중분류소속.csv, 업종키워드_앞떼기.txt, 표기통일_대응.csv, 전처리_집계.txt
실행: py -X utf8 11_전처리_AI공고.py
"""
import io
import os
import sys

import re
from collections import Counter, defaultdict

import pandas as pd

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "..", "자료_원자료")  # 수집 결과 표(사람인_전수v3_261003.csv, 사람인_통합스냅샷_260928.csv)를 두는 곳
SNAP = pd.Timestamp("2026-10-03 10:14")
AI_TAG = "AI(인공지능)"
AI_RE = re.compile(r"인공지능|(?<![A-Za-z])[Aa][Ii](?![A-Za-z])|(?<![A-Za-z])[Aa]\.[Ii]\.?(?![A-Za-z])")  # 대소문자 구분 없음
AI_KW = re.compile(r"인공지능|(?<![A-Za-z])[Aa][Ii](?![A-Za-z])")  # 정식 항목 밖의 직무 키워드 AI 표기
BRACKET = re.compile(r"\[[^\]]*\]|\([^)]*\)|【[^】]*】")
ML_TAGS = {"머신러닝", "딥러닝", "생성형ai", "생성형AI"}
MIDS = ["IT개발·데이터", "연구·R&D", "기획·전략", "생산", "영업·판매·무역", "마케팅·홍보·조사", "디자인", "총무·법무·사무",
        "구매·자재·물류", "교육", "회계·세무·재무", "건설·건축", "미디어·문화·스포츠", "상품기획·MD", "인사·노무·HRD", "의료",
        "서비스", "고객상담·TM", "금융·보험", "운전·운송·배송", "공공·복지"]
EDU = {"0": "학력무관", "1": "고졸", "6": "고졸", "2": "초대졸", "7": "초대졸", "3": "대졸(4년)", "8": "대졸(4년)",
       "4": "석사", "9": "석사", "5": "박사"}
EXP = {"0": "경력무관", "1": "신입", "2": "경력", "3": "신입·경력"}
CAP, GG = {"서울"}, {"경기", "인천"}
NONCAP = {"부산", "경남", "충남", "대구", "충북", "경북", "전남광주", "광주", "대전", "전북", "울산", "강원", "제주", "세종"}  # 사람인 시도 표기 그대로
SAL_HIDE = {"99", "0", "24"}
IND_MAJ = {"1": "서비스업", "2": "제조·화학", "3": "IT·웹·통신", "4": "은행·금융업", "5": "미디어·디자인", "6": "교육업",
           "7": "의료·제약·복지", "8": "판매·유통", "9": "건설업", "10": "기관·협회"}  # 사람인 업종 대분류(업종 코드 끝 두 자리를 뺀 앞자리)


def ind_major(code):
    first = str(code).split(",")[0].strip()  # 업종을 여러 개 고른 공고는 첫 업종 기준
    return IND_MAJ.get(first[:-2], "미기재") if len(first) >= 3 else "미기재"
  # 면접후 결정, 회사내규에 따름, 면접후 협의

out = []


def say(s=""):
    print(s); out.append(s)


v = pd.read_csv(os.path.join(HERE, "_자료", "사람인_통합_9월10월.csv.gz"), encoding="utf-8-sig", low_memory=False, dtype=str)  # 9월·10월 통합(30_통합원자료.py)
say(f"v3 전체 {len(v):,}건 (고유 id {v['id'].nunique():,})")
tags = v["position.job-code.name"].fillna("").map(lambda s: [t.strip() for t in s.split(",") if t.strip()])
codes = v["position.job-code.code"].fillna("").map(lambda s: {t.strip() for t in s.split(",")})
mids = v["position.job-mid-code.name"].fillna("").map(lambda s: [t.strip() for t in s.split(",") if t.strip()])
title = v["position.title"].fillna("")
by_tag = tags.map(lambda t: AI_TAG in t)
by_title = title.str.contains(AI_RE)
by_title_out = title.map(lambda t: bool(AI_RE.search(BRACKET.sub(" ", t))))
is_ai = by_tag | by_title  # 아래에서 직무 키워드의 AI 표기(by_kw)를 더함
# 직무 키워드 정제(태그정제.py): 업종 키워드 분리, 표기 통일
import 태그정제 as TJ
_kwc = Counter(t.strip() for s in v["keyword"].dropna() for t in s.split(",") if t.strip())
_jbc = Counter(t for n, k in zip(v["position.job-code.name"], v["keyword"]) if isinstance(k, str) for t in TJ.split_names(n, k)[1])
TJ.IND_LEAD = {t for t, c in _kwc.items() if c > _jbc[t]}  # keyword 칸이 빈 공고의 맨 앞 업종 키워드 떼기
open(os.path.join(HERE, "업종키워드_앞떼기.txt"), "w", encoding="utf-8").write("\n".join(sorted(TJ.IND_LEAD)) + "\n")  # 36이 같은 규칙을 쓰도록
say(f"keyword 칸이 빈 공고 {v['keyword'].isna().sum():,}건, 맨 앞에서 뗄 업종 이름 {len(TJ.IND_LEAD)}개")
_split = [TJ.split_names(n, k) for n, k in zip(v["position.job-code.name"], v["keyword"])]
cmap = TJ.canon_map([j for _, j in _split])
pd.DataFrame([(a, b) for a, b in sorted(cmap.items()) if a != b], columns=["원표기", "대표표기"]).to_csv(os.path.join(HERE, "표기통일_대응.csv"), index=False, encoding="utf-8-sig")  # 36이 같은 대응을 쓰도록
_clean = [TJ.clean_job(n, k, cmap) for n, k in zip(v["position.job-code.name"], v["keyword"])]
inds = pd.Series([i for i, _ in _clean], index=v.index); jobs = pd.Series([j for _, j in _clean], index=v.index)
kw_ai = pd.Series([[t for t in j if t != AI_TAG and AI_KW.search(t)] for _, j in _split], index=v.index)  # 업종 키워드를 뗀 직무 키워드 기준
by_kw = kw_ai.map(bool)
is_ai = by_tag | by_title | by_kw
say(f"정식 항목 밖의 직무 키워드 AI 표기 {by_kw.sum():,}건 (그중 정식 항목도 제목도 없는 공고 {(by_kw & ~by_tag & ~by_title).sum():,}건)")
say(f"직무 키워드 정제: 업종 키워드를 뗀 공고 {sum(bool(i) for i in inds):,}건, 표기 통일로 합친 이름 {sum(1 for a, b in cmap.items() if a != b):,}개")
say(f"AI 공고 {is_ai.sum():,}건 = 태그 {by_tag.sum():,} 또는 제목 {by_title.sum():,} (둘 다 {(by_tag & by_title).sum():,})")
say(f"  태그만 {(by_tag & ~by_title).sum():,}, 둘 다 {(by_tag & by_title).sum():,}, 제목만 {(~by_tag & by_title).sum():,} (그중 괄호 안에만 {(~by_tag & by_title & ~by_title_out).sum():,})")


def build(m):
    d = v[m]
    t, md = tags[m], mids[m]
    loc = d["position.location.name"].fillna("").str.replace("&gt;", ">", regex=False)
    sido = loc.map(lambda s: [x.split(">")[0].strip() for x in s.split(",") if x.strip()])

    def region(lst):
        if not lst: return "미기재"
        g = {"서울" if x in CAP else "경기·인천" if x in GG else "비수도권" if x in NONCAP else "전국" if x == "전국" else "해외" for x in lst}
        return g.pop() if len(g) == 1 else "복수권역"

    jt = d["position.job-type.name"].fillna("")
    sc = d["salary.code"].fillna("")
    post = pd.to_datetime(d["posting_kst"], errors="coerce")
    r = pd.DataFrame({
        "id": d["id"], "시점": d["시점"], "url": d["url"], "회사": d["company.detail.name"], "제목": d["position.title"],
        "게시시각": d["posting_kst"], "마감시각": d["expiration_kst"], "게시경과일": ((pd.to_datetime(d["스냅샷"]) - post).dt.total_seconds() / 86400).round(2),
        "직무태그": jobs[m].map("|".join), "직무태그수": jobs[m].map(len), "업종키워드": inds[m].map("|".join),
        "직무태그_원본": t.map(lambda x: "|".join(y for y in x if y != AI_TAG)),
        "AI코드181": codes[m].map(lambda c: "181" in c), "ML태그": t.map(lambda x: bool(set(x) & ML_TAGS)),
        "중분류": md.map("|".join), "중분류수": md.map(len),
        "IT구성": md.map(lambda x: "IT 미선택" if "IT개발·데이터" not in x else ("IT 단독" if len(x) == 1 else "IT와 다른 직종")),
        "학력_사람인": d["position.required-education-level.name"], "학력": d["position.required-education-level.code"].map(EDU).fillna("미기재"),
        "경력_사람인": d["position.experience-level.name"], "경력": d["position.experience-level.code"].map(EXP).fillna("미기재"),
        "경력최소": pd.to_numeric(d["position.experience-level.min"], errors="coerce"), "경력최대": pd.to_numeric(d["position.experience-level.max"], errors="coerce"),
        "근무지_사람인": loc, "시도": sido.map("|".join), "권역": sido.map(region), "복수근무지": sido.map(len) > 1,
        "고용형태_사람인": jt, "정규직포함": jt.map(lambda x: "정규직" in [y.strip() for y in x.split(",")]),
        "정규직단독": jt.eq("정규직").where(jt.ne(""), None),  # 고용형태 칸이 비면 결측
        "업종": d["position.industry.name"].fillna("미기재"),
        "업종코드": d["position.industry.code"], "업종대분류": d["position.industry.code"].fillna("").map(ind_major),
        "연봉_사람인": d["salary.name"], "연봉코드": sc, "연봉공개": (~sc.isin(SAL_HIDE)).where(sc.ne(""), None),  # 연봉 칸이 없는 9월 28일 자료 형식은 결측
        "연봉유형": sc.map(lambda c: "미기재" if c == "" else "미공개" if c in SAL_HIDE else "연봉" if c.isdigit() and int(c) < 99 else
                       {"101": "월급", "102": "주급", "103": "일급", "104": "시급", "105": "건당"}.get(c, "기타")),
        "마감유형": d["close-type.name"], "지원자수": pd.to_numeric(d["apply-cnt"], errors="coerce"), "조회수": pd.to_numeric(d["read-cnt"], errors="coerce"),
    })
    for k in MIDS:
        r["중_" + k] = md.map(lambda x, k=k: k in x)
    r["AI태그"], r["AI제목"], r["AI제목괄호밖"] = by_tag[m].values, by_title[m].values, by_title_out[m].values
    r["AI키워드"] = by_kw[m].values; r["AI키워드표기"] = kw_ai[m].map("|".join).values
    r["AI표시"] = ["둘 다" if a and b else "태그만" if a else "제목만" if b else "키워드만" for a, b in zip(r["AI태그"], r["AI제목"])]
    return r


seg = v[["id", "분석제외", "중개유형"]]  # 통합 원자료에 헤드헌팅 판정이 들어 있음
hh = dict(zip(seg["id"], seg["분석제외"].fillna(""))); st = dict(zip(seg["id"], seg["중개유형"].fillna("")))

a = build(is_ai)
a["헤드헌팅판정"] = a["id"].map(hh).fillna("").ne("")  # flag_intermediary.py의 회사 단위 판정(통합 원자료의 분석제외 열)
a["중개유형"] = a["id"].map(st).fillna("")
a.to_csv(os.path.join(HERE, "AI공고_통합.csv"), index=False, encoding="utf-8-sig")

# 태그의 중분류 소속: 중분류를 하나만 고른 전 직종 공고에서 그 태그가 가장 많이 나온 중분류.
# 가장 많은 중분류의 몫이 50% 미만이면 '여러 직종 공통'.
mc = defaultdict(Counter)
for tg, md in zip(tags, mids):
    if len(md) == 1:
        for t in tg:
            mc[t][md[0]] += 1
rows = []
for t, c in mc.items():
    n = sum(c.values()); top, k = c.most_common(1)[0]
    rows.append(dict(태그=t, 공고수=n, 주중분류=top if k / n >= 0.5 else "여러 직종 공통", 몫=round(k / n, 3)))
pd.DataFrame(rows).sort_values("공고수", ascending=False).to_csv(os.path.join(HERE, "태그_중분류소속.csv"), index=False, encoding="utf-8-sig")

say(f"\n[AI 공고 {len(a):,}건의 축별 분포]")
for col in ["AI표시", "AI제목괄호밖", "IT구성", "업종대분류", "학력", "경력", "권역", "정규직단독", "연봉공개", "연봉유형", "마감유형", "복수근무지", "AI코드181", "ML태그", "헤드헌팅판정", "중개유형"]:
    say(f"- {col}: " + ", ".join(f"{k} {n:,}" for k, n in a[col].value_counts().items()))
say("- 중분류(복수 선택 펼침): " + ", ".join(f"{k} {int(a['중_' + k].sum()):,}" for k in MIDS if a["중_" + k].sum()))
say(f"- 중분류 수: 1개 {int((a['중분류수'] == 1).sum()):,}, 2개 이상 {int((a['중분류수'] >= 2).sum()):,}")
say("- 업종 상위 12: " + ", ".join(f"{k} {n:,}" for k, n in a["업종"].value_counts().head(12).items()) + f" (고유 {a['업종'].nunique()}개)")
say(f"- 회사 {a['회사'].nunique():,}곳, 공고 5건 이상 회사 {(a['회사'].value_counts() >= 5).sum()}곳, 최다 " +
    ", ".join(f"{k} {n}" for k, n in a["회사"].value_counts().head(5).items()))
say(f"- 직무태그 수(AI 태그 제외) 중앙값 {a['직무태그수'].median():.0f}, 지원자 0명 {int((a['지원자수'] == 0).sum()):,}건, 게시경과일 중앙값 {a['게시경과일'].median():.1f}일")
open(os.path.join(HERE, "전처리_집계.txt"), "w", encoding="utf-8").write("\n".join(out) + "\n")
