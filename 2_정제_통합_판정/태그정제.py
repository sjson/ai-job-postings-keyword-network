# -*- coding: utf-8 -*-
r"""사람인 직무 키워드 정제 규칙. 전처리와 분석 스크립트가 함께 불러 쓴다.

① 업종 키워드 분리: position.job-code.name은 [업종 키워드(keyword 필드) + 직무 키워드] 순서로 들어 있다
   (v3 전체 99.6%가 목록 맨 앞이 keyword 값). 맨 앞의 keyword 묶음을 떼어 업종 키워드로 두고, 나머지만 직무 키워드로 쓴다.
   맨 앞이 keyword와 다르면(0.4%) keyword 값과 같은 이름을 모두 업종 키워드로 본다.
② 표기 통일: 대소문자와 띄어쓰기만 다른 이름은 v3 전체에서 가장 많이 쓰인 표기 하나로 합친다(llm → LLM, Pytorch/PyTorch).
③ 'AI(인공지능)'은 AI 공고를 고르는 기준이므로 직무 키워드에서 뺀다.
④ 9월 28일 자료의 44%는 keyword 칸이 비어 있다(연봉·마감·지원자 칸도 없는 다른 형식). 이런 공고는 목록 맨 앞에서
   IND_LEAD(keyword 칸에 업종 키워드로 나온 횟수가 직무 키워드로 나온 횟수보다 많은 이름, 전처리가 채움)를 연달아 떼어 업종 키워드로 둔다.
"""
import re
from collections import Counter, defaultdict


IND_LEAD = set()


def split_names(names, keyword):
    nm = [t.strip() for t in str(names or "").split(",") if t.strip()]
    kw = [t.strip() for t in (str(keyword).split(",") if isinstance(keyword, str) else []) if t.strip()]
    if not kw and IND_LEAD:
        k = 0
        while k < len(nm) and nm[k] in IND_LEAD:
            k += 1
        return nm[:k], nm[k:]
    if kw and nm[:len(kw)] == kw:
        return kw, nm[len(kw):]
    ks = set(kw)
    return [t for t in nm if t in ks], [t for t in nm if t not in ks]


def _key(t):
    return re.sub(r"\s+", "", t).lower()


def canon_map(job_lists):
    """대소문자·띄어쓰기만 다른 표기를 가장 많이 쓰인 표기로."""
    cnt = Counter(t for ts in job_lists for t in ts)
    by = defaultdict(list)
    for t, n in cnt.items():
        by[_key(t)].append((n, t))
    return {t: max(v)[1] for v in by.values() for _, t in v}


def clean_job(names, keyword, cmap):
    ind, job = split_names(names, keyword)
    job = [cmap.get(t, t) for t in job if t != "AI(인공지능)"]
    return ind, list(dict.fromkeys(job))
