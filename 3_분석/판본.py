# -*- coding: utf-8 -*-
"""분석 표본 선택. 본 분석에 쓴 표본 정의(A) 하나만 둔다.

  A = 2026년 9월 28일과 10월 3일 기준 자료, AI 표현 = 직무 키워드 또는 제목
환경변수 VER로 고른다(없으면 A). 분석 표본(AI공고_판정반영_통합.csv)을 거르고, 출력 파일 이름에 판 이름을 붙인다.
"""
import os

import numpy as np

VER = os.environ.get("VER", "A")
NAME = {"A": "9·10월, 태그+제목"}[VER]
TITLE_ONLY = False
SEP_ONLY = True


def mask(df):
    m = np.ones(len(df), bool)
    if SEP_ONLY:
        m &= df["시점"].isin(["9월", "10월"]).values
    if TITLE_ONLY:
        m &= df["AI제목"].astype(str).isin(["True", "1", "1.0"]).values
    return m


def out(name):
    """출력 파일 이름에 판 이름을 붙인다: 전수격자_결과.xlsx → 전수격자_결과_A.xlsx"""
    b, e = os.path.splitext(name)
    return f"{b}_{VER}{e}"
