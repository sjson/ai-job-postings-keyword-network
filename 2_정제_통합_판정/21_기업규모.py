# -*- coding: utf-8 -*-
r"""기업규모 3구분을 붙인다.

  공공기관: 사람인 업종 키워드에 '공공기관' 또는 '공사·공기업'이 있거나, 사람인 업종이 '정부·공공기관·공기업'인 공고(먼저 적용).
  대기업:   공정위 「2026년 공시대상기업집단 계열회사 현황」(2026.4.30 지정, 102개 집단 3,538개사)의 회사명과
            사람인 등록 회사명이 같은 공고. 회사명은 법인 표기(주식회사 등)·띄어쓰기·기호를 빼고, 한글로 쓴 영문 약어
            (엘지, 에스케이 등)를 영문으로 맞춘 뒤 정확히 같을 때만 같다고 본다.
  중견·중소: 나머지. (대학·연구소 등 기관·협회 업종도 여기 들어가며, 업종 대분류로 따로 확인할 수 있다.)
입력: 공정위_2026_계열회사.csv(공정거래위원회 공시대상기업집단 계열회사 현황에서 정리), _자료\사람인_통합_9월10월.csv.gz,
      AI공고_판정반영_통합.csv(화면에 내는 집계용)
출력: 기업규모_통합.csv(id, 회사, 기업규모, 기업집단), 기업규모_대기업매칭.csv(매칭된 회사 목록)
"""
import io
import os
import re
import sys

import pandas as pd

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import 태그정제 as TJ  # noqa: E402
RAW = os.path.join(HERE, "..", "자료_원자료")  # 수집 결과 표(사람인_전수v3_261003.csv, 사람인_통합스냅샷_260928.csv)를 두는 곳
LEGAL = re.compile(r"\(주\)|㈜|（주）|주식회사|\(유\)|유한회사|유한책임회사|\(재\)|재단법인|\(사\)|사단법인|\(합\)|합자회사|합명회사|\(학\)|학교법인|"
                   r"농업회사법인|\(의\)|의료법인|Co\.,?\s*Ltd\.?|Inc\.?|Corp\.?|Corporation|Limited|LLC", re.I)
ALIAS = [("에스케이씨", "SKC"), ("에스케이", "SK"), ("엘지", "LG"), ("케이티앤지", "KT&G"), ("케이티", "KT"), ("씨제이", "CJ"), ("지에스", "GS"),
         ("엘에스", "LS"), ("에이치디", "HD"), ("디엘", "DL"), ("에이치엘", "HL"), ("케이씨씨", "KCC"), ("오씨아이", "OCI"), ("에이치엠엠", "HMM"),
         ("비지에프", "BGF"), ("케이지", "KG"), ("엔에이치", "NH"), ("에스엠", "SM"), ("이랜드", "이랜드"), ("에이치디씨", "HDC"), ("씨제이", "CJ")]


def norm(s):
    s = LEGAL.sub("", str(s)).upper()
    s = re.sub(r"[\s·ㆍ・.,&\-_()（）\[\]'\"]+", "", s)
    for k, e in ALIAS:
        s = s.replace(k, e)
    return s


f = pd.read_csv(os.path.join(HERE, "공정위_2026_계열회사.csv"), encoding="utf-8-sig", dtype=str)
f["키"] = f["회사명"].map(norm)
dup = f[f["키"].duplicated(keep=False)]
ftc = dict(zip(f["키"], f["기업집단명"]))
v = pd.read_csv(os.path.join(HERE, "_자료", "사람인_통합_9월10월.csv.gz"), encoding="utf-8-sig", low_memory=False, dtype=str,
                usecols=["id", "company.detail.name", "keyword", "position.industry.name", "position.job-code.name"])
ind = [set(TJ.split_names(n, k)[0]) for n, k in zip(v["position.job-code.name"], v["keyword"])]
pub = pd.Series([bool(i & {"공공기관", "공사·공기업"}) for i in ind], index=v.index) | (v["position.industry.name"].fillna("") == "정부·공공기관·공기업")
key = v["company.detail.name"].map(norm)
grp = key.map(ftc)
size = pd.Series("중견·중소", index=v.index)
size[grp.notna()] = "대기업"
size[pub] = "공공기관"
out = pd.DataFrame({"id": v["id"], "회사": v["company.detail.name"], "기업규모": size, "기업집단": grp.where(size == "대기업")})
out.to_csv(os.path.join(HERE, "기업규모_통합.csv"), index=False, encoding="utf-8-sig")
m = out[out["기업규모"] == "대기업"].groupby(["기업집단", "회사"]).size().reset_index(name="공고수").sort_values("공고수", ascending=False)
m.to_csv(os.path.join(HERE, "기업규모_대기업매칭.csv"), index=False, encoding="utf-8-sig")
print(f"공정위 계열회사 {len(f):,}개 (정규화 후 이름이 겹치는 회사 {len(dup)}개)")
print("v3 전체:", out["기업규모"].value_counts().to_dict(), "| 대기업 회사", m["회사"].nunique(), "곳, 집단", m["기업집단"].nunique(), "개")
a = pd.read_csv(os.path.join(HERE, "AI공고_판정반영_통합.csv"), encoding="utf-8-sig", dtype={"id": str}, usecols=["id", "회사"])
a = a.merge(out[["id", "기업규모", "기업집단"]], on="id", how="left")
print(f"AI 공고({len(a):,}):", a["기업규모"].value_counts().to_dict(), "| 회사 수:", a.groupby("기업규모")["회사"].nunique().to_dict())
print("AI 공고 대기업 상위:", a[a["기업규모"] == "대기업"]["회사"].value_counts().head(15).to_dict())
print("AI 공고 공공기관 상위:", a[a["기업규모"] == "공공기관"]["회사"].value_counts().head(10).to_dict())
