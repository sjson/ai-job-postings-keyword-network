# -*- coding: utf-8 -*-
"""
사람인 공고의 채용 중개 회사 표시: 헤드헌팅(서치펌) / 파견·대행

  왜: 헤드헌팅 공고는 회사 이름이 실제 고용주가 아니라 서치펌이고(고객사는 '[반도체 지주사]'처럼 가림),
      같은 자리가 고용주 직접 공고와 겹칠 수 있으며 경력직으로 쏠린다. 그래서 본분석에서 뺀다
      (참고: Conference Board HWOL은 Lightcast 자료에서 staffing firm 광고를 뺀다 — 'volatility and
      ineffectiveness in signaling actual hiring trends'). 파견, 채용 대행, 도급 회사의 공고도 유형을 나누어 표시한다.
      분석에서 빼는 범위는 30_통합원자료.py에서 정한다(헤드헌팅과 파견·대행 모두 제외).
  어떻게: 사람인 API에는 헤드헌팅 표시 필드가 없다. 그래서 회사 단위로 판정하고 그 회사 공고 전부에 붙인다.
      공고 업종(industry)은 헤드헌팅 공고에서 고객사 업종이 들어가므로 판정에 쓰지 않는다.

  회사 판정 (위에서부터 먼저 맞는 것)
    0) 손으로 고친 목록: NOT_INTERMEDIARY(일반 기업) · HH_FORCE(헤드헌팅) · STAFF_FORCE(파견·대행)
    1) 파견·대행: 공고 5건↑이고 고용형태 '파견직' 30%↑
    2) 헤드헌팅 — 회사 이름: 헤드헌·헌터·서치(리서치 제외)·써치·Search(Research 제외)·스카우트·Scout
    3) 헤드헌팅 — 헤드헌터를 뽑는 공고를 낸 회사(서치펌이 자기 컨설턴트를 뽑음)
    4) 헤드헌팅 — 다업종·경력직 위주: 공고 5건↑, 공고 업종 4개↑, 경력만 70%↑, 파견직 10% 미만
       4b) 인력업 이름(에이치알·HR·커리어·맨파워·리크루트·휴먼)이고 공고 5건↑, 경력만 80%↑, 파견직 10% 미만
           (공고 업종 칸에 고객사 대신 서치펌 자신의 업종이 들어가 4)에 안 걸리는 곳이 많음)
    5) 헤드헌팅 — 고객사를 가린 제목: 공고 3건↑, 업종 3개↑, 제목 머리의 '[중견기업]·[외국계 화학사]' 50%↑, 경력만 70%↑
       (업종 조건을 풀면 '[코스닥상장]·[다우키움 계열사]'처럼 자기 회사를 소개하는 일반 기업이 대부분 걸림)
  손 판정 범위: 규칙에 걸린 회사 전부 + 공고 5건↑ 회사 중 업종 4개↑이거나 이름에 인력업 표지가 있는 회사를 읽고 정함.
      공고 5건 미만 회사는 규칙만 적용.
  공고 표시
    헤드헌팅 회사의 공고 → '헤드헌팅' (단, 헤드헌터를 뽑는 자기 회사 공고는 실제 일자리라 표시하지 않음)
    파견·대행 회사의 공고, 또는 어느 회사든 고용형태에 '파견직'이 있는 공고 → '파견·대행'
  한계: 공고가 1~2건뿐이고 이름에 표지가 없는 서치펌은 못 잡는다.

  함수: flag(df) — df에 title·company·industry·job_type·experience 열(통합본·v3 공통 이름)이 있어야 함
        → (공고별 중개유형·중개근거 DataFrame, 회사별 판정표 DataFrame)
  실행: py -X utf8 flag_intermediary.py   (전수 v3 표 → 02_원자료\\사람인_중개업체_판정_v3.csv, 손 점검용)
"""
import glob
import html
import os
import re
import sys

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DER = os.path.join(ROOT, "02_원자료")
HH, STAFF = "헤드헌팅", "파견·대행"

HH_NAME = re.compile(r"헤드헌|헌터|(?<!리)서치(?!과)|써치|(?<![Rr]e)(?<![Rr]e )[Ss]earch|스카우트|[Ss]cout", re.I)
NOT_HH_NAME = re.compile(r"걸스카우트|스카우트연맹|리써치|리서치|재가복지")
HR_NAME = re.compile(r"에이치알|에치알|HR|헤드|커리어|맨파워|리쿠르|리크루|recruit|휴먼(?!텍|전자|재가)", re.I)   # 규칙 4b용
HH_RECRUIT = re.compile(r"헤드헌터|서치\s?컨설턴트|써치\s?컨설턴트|search\s?firm\s?consultant|headhunter", re.I)
ANON = re.compile(r"대기업|중견|중소|상장|코스닥|코스피|외국계|유럽계|미국계|일본계|독일계|글로벌\s?\S*사|국내\s?\S*(사|기업)|"
                  r"유명|탑|1위|그룹사|지주사|계열사|제조사|바이오사|업체|선도\S*기업|대표\s?\S*기업|우량")
HEAD = re.compile(r"^\s*[\[\(【<#]+\s*([^\]\)】>]{2,30})[\]\)】>]|^([^\-|/]{4,30}(기업|업체|회사|사))\s?[-–|]")

# 손으로 고친 목록(회사별 판정표를 읽고 정함)
NOT_INTERMEDIARY = {   # 규칙에 걸렸지만 자기 회사 공고 — 제목에 '[코스닥상장]'을 쓰는 제조사, 업종이 여러 개인 일반 기업, 이름만 '써치'
    "(주)파인엠텍", "한국뷰로베리타스(주)", "(주)라메디텍", "(주)파인디지털", "(주)서진시스템", "(주)비상교육", "신일전기(주)",
    "(주)케이엠씨", "(주)대림", "(주)아이엘", "(주)알피오", "(주)지엔티", "부영정밀", "(주)진성이엔지", "(주)디엑스지",
    "(주)26도라인", "노바서치(NOVASEARCH)", "스카우트", "퍼스트써치(주)", "(주)써치앤델브", "(주)엠스카우트", "(주)에브리리서치",
    "서울동작구육아종합지원센터", "(주)엠서치마케팅", "(주)휴먼컨설팅그룹", "(주)서치", "(주)온서치", "헌터호",
}
HH_FORCE = {   # 서치펌인데 경력 필드가 비었거나 이름·업종 표지가 없어 규칙에 안 걸림
    "로버트월터스코리아(주)", "유한회사 노박앤드파트너", "퓨처컨설팅(주)", "(주)베로스컨설팅그룹", "로이컨설팅(주)", "나우팜컨설팅",
    "휴머레인컨설팅", "(주)코리아브레인", "(주)바인컨설팅", "(주)골드윙파트너스", "매치스 컨설팅", "(주)씨엔피파트너스", "유어피플",
    "팜커넥팅", "엑스다임(주)", "(주)에이치알라인", "(주)커리어라이즈", "에버에이치알(주)",
}
HH_WEB = {   # 회사 단위 자동 판정은 일반 기업이지만 헤드헌팅, 서치펌 키워드 공고가 있는 회사 가운데 웹에서 서치펌으로 확인한 곳
    "닥터파인드", "위키에이드", "주식회사 파소나코리아", "굿에이치알", "엘에스지파트너즈(주)", "(주)인바이트넷", "(주)솔찬컴퍼니", "나라에이치알", "리니어스 주식회사", "트리코니", "잡코디골드(주)", "(주)엔지에스글로벌", "콘페리인터내셔날코리아(주)",
}
HH_FORCE = HH_FORCE | HH_WEB
STAFF_FORCE = {   # 파견·채용대행·도급·콜센터 아웃소싱 — 파견직 표시가 적어 규칙 1에 안 걸리거나 이름 때문에 헤드헌팅으로 걸린 곳
    "(주)사람인에이치에스", "(주)아데코코리아", "(주)템피드", "(주)마이나비코리아", "주식회사아이씨엔코리아", "커리어코드", "커리어핏",
    "(주)맨파워코리아", "(주)지에스씨넷", "(주)피앤피커리어", "(주)에프앤비네트웍스", "(주)국제커리어", "(주)제니엘",
    "(주)인코스파트너스", "주식회사 잡스테이션", "옐론서치", "(주)명성종합관리", "주식회사 이룸스탭스", "(주)링크온", "(주)애드민",
    "제인에이치알", "국제커리어센터", "레츠워크", "(주)피플리온", "(주)에이치알엔", "(주)인풍코리아", "(주)한국이엠에스",
    "(주)워크위드", "(주)에이치알스카우트", "(주) 스카우트 천안지사", "(주)대신산업관리", "(주)트랜스코스모스코리아",
    "(주)케이티씨에스", "(주)메타엠", "티엠파크", "(주)삼구아이앤씨", "(주)삼구에프에스",
    "에스엠서치플러스(주)", "(주)커리어넷", "피피에이치알", "퍼펙트커리어 주식회사", "(주)블루에이치알", "유니콘맨파워",
    "에스앤피플주식회사", "주식회사 드림피플파트너스", "주식회사 더다온컨설팅", "휴먼링크", "피플잡(주)", "주식회사 미르마에이치알",
    "주식회사미르마에이치알", "(주)우송에이치알컨설팅", "(주)농협파트너스", "에스지파트너스(주)", "(주)다인맨파워", "케이맨파워",
    "주식회사마루에이치알", "（주）우성에이치알", "에이스휴먼파워 주식회사", "(주) 한국커리어서치", "（주）두잉피플플러스",
    "(주) 맨파워코리아", "(주)잡위드", "(주)휴먼인프라", "（주）한우리종합컨설팅", "(유) 미래에이치알", "(주)휴먼에스엔피",
    "(주)위드잡", "(유)잡링크", "(주)빌드엠파트너스", "(주)브레인센터", "리앤잡", "유엔잡(주)", "(주)테크노스탭", "(주)캠파트너스",
    "유니드휴먼 주식회사", "(주)에스엠컨설팅", "엘엑스파트너스 주식회사", "한국보안컨설팅(주)", "삼정파트너스 주식회사",
    "두레 파트너스 주식회사", "(주)퓨처피플", "(주)코리아파트너즈", "퍼시픽컨설팅(주)",
}

STAFF_WEB = {   # 웹에서 인력 파견, 채용 대행, 아웃소싱 회사로 확인한 곳
    "(주)알에스이알", "엠에스솔루션", "(주)이니스인터내셔널", "지오씨", "아람인테크", "주식회사 탑건이노비즈", "글로벌JMT", "(주)멘토니아", "(주)유진볼텍스", "코스타(주)", "(주)중원컴퍼니", "에이쓰리", "(주)오즈프렌즈", "바스코(주)", "제이엔제이", "(주)리스펙에스씨", "(주)황제솔루션", "(주)잡바이블", "(주)제이앤비컨설팅", "주식회사 탑건 이노비즈", "(주)드림피플", "(주)이글에이스", "(주)일드림파트너스", "인트로맨(주)", "주식회사이음파트너스", "(주)드림피플파트너스", "(주)비앤코리아", "(주)앤케이스테이션", "(주)에드에그", "(주)케이더블유시스템", "(주)한국맨프로", "(주)휴먼위드원", "인싸이트업", "잡코어(Jobcore)",
}
STAFF_FORCE = STAFF_FORCE | STAFF_WEB


def _is_career(v):
    v = (v or "").strip()
    return v.startswith("경력") and "무관" not in v


def firm_table(df):
    d = pd.DataFrame({"company": df["company"], "title": df["title"].map(html.unescape),
                      "industry": df["industry"], "disp": df["job_type"].str.contains("파견", regex=False),
                      "career": df["experience"].map(_is_career)})
    d["anon"] = d["title"].map(lambda t: bool((m := HEAD.search(t)) and ANON.search(m.group(0))))
    d["recruit"] = d["title"].map(lambda t: bool(HH_RECRUIT.search(t)))
    g = d.groupby("company")
    f = pd.DataFrame({"공고": g.size(), "업종 수": g["industry"].nunique(), "파견직(%)": g["disp"].mean() * 100,
                      "경력만(%)": g["career"].mean() * 100, "고객사 가림 제목(%)": g["anon"].mean() * 100,
                      "헤드헌터 모집 공고": g["recruit"].sum(),
                      "예시 제목": g["title"].apply(lambda s: " / ".join(s.head(3).str[:35]))}).reset_index()
    f = f.rename(columns={"company": "회사"})
    typ, why = [], []
    for r in f.itertuples(index=False):
        n, ind, disp, car, anon, rec = r[1], r[2], r[3] / 100, r[4] / 100, r[5] / 100, r[6]
        c = r[0]
        if c in NOT_INTERMEDIARY:
            t, w = "", "손 판정: 일반 기업"
        elif c in HH_FORCE:
            t, w = HH, "손 판정"
        elif c in STAFF_FORCE:
            t, w = STAFF, "손 판정"
        elif n >= 5 and disp >= 0.3:
            t, w = STAFF, "파견직 30% 이상 회사"
        elif HH_NAME.search(c) and not NOT_HH_NAME.search(c):
            t, w = HH, "회사 이름"
        elif rec:
            t, w = HH, "헤드헌터 모집 공고"
        elif n >= 5 and ind >= 4 and car >= 0.7 and disp < 0.1:
            t, w = HH, "다업종·경력직 위주"
        elif n >= 5 and HR_NAME.search(c) and car >= 0.8 and disp < 0.1:
            t, w = HH, "인력업 이름·경력직 위주"
        elif n >= 3 and ind >= 3 and anon >= 0.5 and car >= 0.7:
            t, w = HH, "고객사 가린 제목"
        else:
            t, w = "", ""
        typ.append(t)
        why.append(w)
    f["판정"], f["근거"] = typ, why
    for c in ["파견직(%)", "경력만(%)", "고객사 가림 제목(%)"]:
        f[c] = f[c].round(1)
    return f


def flag(df):
    f = firm_table(df)
    ftype = dict(zip(f["회사"], f["판정"]))
    fwhy = dict(zip(f["회사"], f["근거"]))
    typ, why = [], []
    for c, t, jt in zip(df["company"], df["title"].map(html.unescape), df["job_type"]):
        ft = ftype.get(c, "")
        if ft == HH and not HH_RECRUIT.search(t):
            typ.append(HH)
            why.append(fwhy[c])
        elif ft == STAFF:
            typ.append(STAFF)
            why.append(fwhy[c])
        elif "파견" in (jt or "") and ft != HH:
            typ.append(STAFF)
            why.append("고용형태 파견직")
        else:
            typ.append("")
            why.append("서치펌 자기 직원 모집" if ft == HH else "")
    return pd.DataFrame({"중개유형": typ, "중개근거": why}, index=df.index), f


V3_MAP = {"position.title": "title", "company.detail.name": "company", "position.industry.name": "industry",
          "position.job-type.name": "job_type", "position.experience-level.name": "experience"}


def main():
    src = sorted(glob.glob(os.path.join(DER, "사람인_전수v3_2*.csv")))[-1]
    df = pd.read_csv(src, dtype=str, keep_default_na=False, encoding="utf-8-sig")[list(V3_MAP)].rename(columns=V3_MAP)
    post, firms = flag(df)
    firms = firms.sort_values(["판정", "공고"], ascending=[True, False])
    out = os.path.join(DER, "사람인_중개업체_판정_v3.csv")
    firms[(firms["판정"] != "") | (firms["근거"] != "") | ((firms["공고"] >= 5) & (firms["업종 수"] >= 4))].to_csv(
        out, index=False, encoding="utf-8-sig")
    n = len(df)
    print("입력 %s — 공고 %d건" % (os.path.basename(src), n))
    for t in [HH, STAFF]:
        k = int((post["중개유형"] == t).sum())
        print("  %s: 회사 %d곳, 공고 %d건 (%.2f%%)" % (t, int((firms["판정"] == t).sum()), k, k / n * 100))
    print("  서치펌 자기 직원 모집(남김): %d건" % int((post["중개근거"] == "서치펌 자기 직원 모집").sum()))
    print(post.loc[post["중개유형"] != "", ["중개유형", "중개근거"]].value_counts().to_string())
    print("→", out)


if __name__ == "__main__":
    main()
