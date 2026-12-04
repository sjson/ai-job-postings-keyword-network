# -*- coding: utf-8 -*-
"""분석 준비: 정제, 통합, 판정 단계의 산출 파일을 이 폴더로 가져오고,
독립 판정 협의 결과를 반영한 최종 자료(AI공고_판정반영_통합.csv, AI공고_제외사유_통합.csv, 기업규모_통합.csv)를 만든다."""
import os
import shutil
import sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "2_정제_통합_판정")
for f in ("업종키워드_앞떼기.txt", "태그_중분류소속.csv", "AI공고_통합.csv", "표기통일_대응.csv"):
    shutil.copy2(os.path.join(SRC, f), os.path.join(HERE, f))
os.makedirs(os.path.join(HERE, "_자료"), exist_ok=True)
shutil.copy2(os.path.join(SRC, "_자료", "사람인_통합_9월10월.csv.gz"), os.path.join(HERE, "_자료", "사람인_통합_9월10월.csv.gz"))
sys.path.insert(0, HERE)
import 최종표본  # noqa: E402

E, U, L = 최종표본.build()
m = U["시점"].isin(["9월", "10월"])
print("AI 채용공고", int(m.sum()), "IT", int((m & (U["주직무"] == "IT개발·데이터")).sum()), "비IT", int((m & (U["주직무"] != "IT개발·데이터")).sum()))
