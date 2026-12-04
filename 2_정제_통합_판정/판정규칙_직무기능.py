# -*- coding: utf-8 -*-
r"""판정표(제목 괄호 속에만 AI가 있는 공고)의 제안 규칙.

판정 기준:
  - 포함: AI 모델·알고리즘·데이터·AI 반도체를 개발·검증하는 직무(AI 제품·회사의 개발 직무 포함).
  - 포함: 비개발 직무 중 개발 과정 안에 들어가는 것(제품 기획, PM·PO, QA, 기술지원, 운영).
  - 마케팅·사업개발·전략기획·디자인·영업 등은 AI 활용, AI 콘텐츠, AI 기반 자동화 같은 표현이 있을 때만 포함.
  - 제외: 지원 직무(인사·회계·총무 등), 회사·브랜드·기관 이름에서만 온 AI.
두 축으로 판정한다.
  ① 괄호 속 AI가 무엇을 가리키나: Illustrator 등 인공지능 아님 / 회사·브랜드·기관명 / 근무환경 홍보 문구 / AI 활용 표현 / 그 밖(회사·제품·기술)
  ② 직무 기능(제목에서 괄호를 뺀 부분): 지원 / 개발 / 개발 과정 비개발 / 비즈니스
유형과 처리:
  A 개발                     → 유지
  B 개발 과정 비개발          → 유지
  E AI 활용 표현              → 유지(직무 기능과 관계없이, 지원 직무도 AI 활용을 요구하면 포함)
  D 업무 대상만(비즈니스 직무) → 제외
  C 지원 직무                 → 제외
  회사·브랜드·기관명          → 제외
  근무환경 문구               → 제외(「AI로 쉬운 상담」처럼 AI가 근무 여건 홍보로 쓰임)
  인공지능 아님               → 제외
  확인 필요                   → 잠정 제외(연구자 판정을 기다림)
"""
import re

AI_RE = re.compile(r"인공지능|(?<![A-Za-z])AI(?![A-Za-z])|(?<![A-Za-z])A\.I\.?(?![A-Za-z])")
BR = re.compile(r"\[[^\]]*\]|\([^)]*\)|【[^】]*】")

NOT_AI = re.compile(r"Photoshop|포토샵|PDF|인디자인|InDesign|일러스트레이터 파일|편집,\s*AI,\s*브랜딩|CU\+AI|TIG", re.I)
INSTITUTION = re.compile(r"대학교|대학|학과|고등학교|교학팀|아카데미|교육협력센터|정보전략센터|지식산업센터|KAIST", re.I)
WORKPLACE = re.compile(r"AI\s*(로|도입|적용|/)?\s*(간편|쉬운|손쉬운|편한|편리한|단순|쉬운업무|손쉬운업무)|AI\s*(도입|적용)\s*편")
E_RE = re.compile(
    r"AI\s*활용|활용\s*\(?AI|AI\s*툴|AI툴|AI\s*사용|AI\s*영상(?!\s*플랫폼)|AI\s*콘텐츠|AI로\s*(콘텐츠|코텐츠)|AI\s*이미지|"
    r"생성형\s*AI|업무\s*자동화|데이터\s*자동화|AI\s*디렉터|AI\s*크리에이티브|AI\s*Brand\s*Creative|AI\s*마케팅|"
    r"AI\s*필수|AI\s*최적화|AI\s*검색\s*최적화|AI\s*추천|AI\s*시각화|디지털휴먼|AI\s*숏폼|AI\s*포함|AI\s*평가\s*콘텐츠|"
    r"AI[\s-]*Native|AI\s*네이티브|AI\s*경험자|실사\s*및\s*AI|숏폼\s*·\s*SNS\s*·\s*AI|AI\s*전문가,\s*블로그", re.I)

SUP = re.compile(
    r"인사(?!이드)|(?<![A-Za-z])HR(?![A-Za-z])|리크루터|회계|재무|자금|CFO|총무|(?<![A-Za-z])GA(?![A-Za-z])|(?<![A-Za-z])IR(?![A-Za-z])|공시|"
    r"법무|비서|Executive Assistant|사무|행정|SCM|구매|PR Specialist|간호|영양|웰니스|소노그래퍼|(?<![A-Za-z])CRA(?![A-Za-z])|"
    r"(?<![A-Za-z])RA(?![A-Za-z])|Medical Director|전문의|Chief Medical|CMO|상담사|상담원|상담직|상담 매니저|인바운드|조리원|공무|"
    r"경리|세무|노무|전문경영인|사업총괄|사업비처리|단순노무", re.I)
DEV = re.compile(
    r"(?<!사업\s)(?<!사업)(?<!상품)개발|연구직|엔지니어(?!링\s*분야)|Engineer|Engineering|(?<![A-Za-z])FDE(?![A-Za-z])|연구원|연구개발|R&D|Research|"
    r"Scientist|데이터\s*(분석|엔지니어|애널리틱스)|Data Analyst|분석가|아키텍트|Architect|Verification|SoC|BSP|펌웨어|Driver|"
    r"(?<![A-Za-z])CTO(?![A-Za-z])|Chief Technology|(?<![A-Za-z])CIO(?![A-Za-z])|백엔드|Back-end|프론트|풀스택|Full-Stack|서버|"
    r"인프라|임베디드|알고리즘|머신비전|딥러닝|(?<![A-Za-z])ML(?![A-Za-z])|인지모델|회로|전장설계|제어시스템 설계|AI전문가|"
    r"AI Engineer|AI Vision|기술\s*·?\s*프로젝트 총괄|도메인 전문가|보안\s*\(AI\)", re.I)
PROC = re.compile(
    r"(?<![A-Za-z])PM(?![A-Za-z])|(?<![A-Za-z])PO(?![A-Za-z])|Product\s*(Manager|Owner)|프로덕트\s*매니저|Project Manager|"
    r"서비스\s*·?\s*(프로덕트\s*)?기획|서비스\s*기획|프로덕트\s*기획|Product\s*기획|(?<![A-Za-z])QA(?![A-Za-z])|(?<![A-Za-z])QM(?![A-Za-z])|"
    r"테스트|기술\s*지원|(?<![A-Za-z])FAE(?![A-Za-z])|필드\s*서비스|운영\s*엔지니어|솔루션\s*운영|전산시스템|운영자|CS\s*운영\s*기획", re.I)
DEV_CORE = re.compile(r"개발자|엔지니어|Engineer|연구원|연구직|R&D|(?<![A-Za-z])FDE(?![A-Za-z])|(?<![A-Za-z])CTO(?![A-Za-z])|(?<![A-Za-z])CIO(?![A-Za-z])", re.I)
BIZ_STRONG = re.compile(r"마케팅|마케터|Marketing|영업|세일즈|Sales|사업\s*기획|사업개발|(?<![A-Za-z])BD(?![A-Za-z])|Business Development|전략", re.I)
BIZ = re.compile(
    r"마케팅|마케터|Marketing|그로스|Growth|콘텐츠|컨텐츠|크리에이터|에디터|브랜드|Brand|디자이너|디자인|Designer|영업|세일즈|"
    r"Sales|프리세일즈|PreSales|사업개발|(?<![A-Za-z])BD(?![A-Za-z])|Business Development|전략|기획|파트너십|Partner|"
    r"(?<![A-Za-z])CX(?![A-Za-z])|고객경험|온보딩|업세일링|(?<![A-Za-z])AE(?![A-Za-z])|(?<![A-Za-z])PD(?![A-Za-z])|감독|편집|영상|"
    r"모션|아티스트|강사|교육|컨설턴트|명세사|특허|크리에이티브|Creative|CIS Manager|서비스 운영|광고", re.I)

# 규칙으로 가르기 어려워 연구자 확인으로 돌리는 공고(제목 일부)
CHECK = [
    "[AI 개발자] 이어드림스쿨",            # 교육생 모집일 수 있음
    "(AI & Collection)",                   # AI가 Illustrator인지 불분명
    "웹디자이너(AI)",                      # 같음
    "(AI) Product Designer",               # 같음
    "경영기획(AI)",                        # 직무 내용 불분명
    "DT(AI)",                              # AI 플랫폼 관리·운영인지 불분명
    "부트캠프사업(AI) 연구원",              # 사업 행정 연구원
    "AID(AI+Digital)",                     # 지원사업 행정
    "(AI 운영 매니저)",                    # 직무는 사업비 처리
    "[AI사업본부] 국토 교통",               # 연구·사업 관리
    "특허전문연구원", "특허조사분석",        # AI 분야 특허 업무
    "AI 정보보안 담당자", "정보보호 담당자 (의료 AI)", "[AI Work Agent 플로우] 정보보안", "[AI 헬스케어 휴톰] 정보보안",
    "[AI통합보안센터]", "[중소/AI/클라우드/중구]",
    "(AI 안전장비",                        # 설치·유지보수
    "(ISP, 인공지능전환(AX)",               # AI 전환 컨설팅
    "(AI/AX기반 플랫폼전략기획)",
    "(구조해석/유동해석/전자기해석/AI)",
    "(기획/디자인/개발/AI)",
    "(AI, 코딩, 로봇", "(자바/AI/빅데이터", "(디지털 드로잉, AI교육)", "(AI 부트캠프)", "(AI·로봇) 프로젝트 교육",  # AI를 가르치는 직무
    "[쿠팡] CS Specialist",
    "(디자인+숏폼편집 필수, AI)", "(Google·Meta·AI·브랜딩)",
    "(AI-Native)",
    "(신입/경력 AI기반성장)",
    "(BIM·AI·Digital Construction) 분야 PM",
    "(스마트팩토리, 제조 AI)", "[판교/AI 스타트업]", "[디지털 헬스케어 · AI] 정부 R&D 과제 PM",
    "[유망AI솔루션]SaMD RA/QA",
    "[실리콘밸리 AI 헬스테크] Need 서비스 운영", "[실리콘밸리 AI 헬스테크] 서비스 운영", "[실리콘밸리 AI 헬스테크] 환자 서비스 운영",
    "[AI기반 솔루션 기업] SCM(AX Manager)",
    "[AI에 대체되지 않을 신사업부]",
    "[Leading the AI] 유라클 Desktop Agent",
    "(AI/신입/경력) 클라우드 보안",
    "(박사 DB + AI시스템 활용)",
    "CIO실 인원",                          # 직무 내용 불분명
]

RANK = {"AI 교육 강사(묶음 결정)": "유지", "AI 도입 컨설팅(묶음 결정)": "유지",  # 묶음으로 판정: 둘 다 유지
        "A 개발": "유지", "B 개발 과정 비개발": "유지", "E AI 활용 표현": "유지", "E AI 활용 표현(지원 직무)": "유지", "D 업무 대상만": "제외",
        "C 지원 직무": "제외", "회사·브랜드·기관명": "제외", "근무환경 문구": "제외", "인공지능 아님": "제외", "확인 필요": "제외"}


def classify(bracket, title, brand):
    """bracket: 회사명을 지운 제목의 괄호 가운데 AI가 있는 것들. brand: 기존 규칙의 회사·브랜드명 판정 여부."""
    if any(k in title for k in CHECK):
        return "확인 필요"
    if NOT_AI.search(bracket) and not E_RE.search(title):  # 생성형 AI·AI 활용이 함께 있으면 Illustrator로 보지 않음
        return "인공지능 아님"
    if brand:
        return "회사·브랜드·기관명"
    if INSTITUTION.search(bracket):
        return "회사·브랜드·기관명"
    if WORKPLACE.search(bracket):
        return "근무환경 문구"
    job = BR.sub(" ", title).strip() or bracket
    e = bool(E_RE.search(bracket))
    if e:
        return "E AI 활용 표현(지원 직무)" if SUP.search(job) else "E AI 활용 표현"
    if SUP.search(job):
        return "C 지원 직무"
    if BIZ_STRONG.search(job) and not DEV_CORE.search(job):
        return "D 업무 대상만"
    if DEV.search(job) or DEV.search(bracket):
        return "A 개발"
    if PROC.search(job):
        return "B 개발 과정 비개발"
    if BIZ.search(job):
        return "D 업무 대상만"
    return "확인 필요"


# ── 괄호 밖 제목에 AI가 있는 공고(AI 태그 없음)용. 괄호 안 AI와 같은 판정 기준을 적용
# AI가 직무명에 붙어 있으므로, AI가 파는 대상(제품·솔루션)인지 일하는 방식인지를 따로 본다.
E_TITLE = re.compile(
    E_RE.pattern + r"|AI\s*기반\s*(업무|사무)|AI\s*업무\s*기반|AI업무기반|AI\s*오퍼레이터|AI\s*아트워크\s*생성|AI\s*생성|"
    r"AI\s*(콘텐츠|컨텐츠|영상|이미지)\s*(제작|기획|편집|크리에이터|PD|디자이너|에디터)|AI\s*크리에이터|AI\s*디자이너|AI\s*아티스트", re.I)
OBJECT = re.compile(
    r"AI\s*[\w·&/\- ]{0,12}?(솔루션|플랫폼|SaaS|서비스|제품|기업|회사|사업부|사업본부|본부|의료기기|로봇|Robotics|안경|인프라|반도체|"
    r"채팅|통역|Tech|무역|라이브러리|카메라|스피커|교구|키트|센서|장비|시스템|매장|앱)|"
    r"(솔루션|플랫폼|SaaS|의료|인프라|NVIDIA|Cloud|클라우드|보안|ICT|자동화)\s*[\w·&/\- ]{0,8}?(AI|인공지능)", re.I)
TEACH = re.compile(r"강사|교사|튜터|트레이너|교육\s*운영|교수", re.I)


E_TITLE2 = re.compile(
    r"AI\s*(Creative|크리에이티브|Artist|아티스트|그래픽|웹툰|제작|캐릭터|시네마틱|프로듀서|인플루언서|숏폼|모션)|"
    r"AI\s*기반\s*[\w·/]{0,8}\s*(디자이너|편집|잡지|이미지|영상|콘텐츠|컨텐츠|마케터)|AI\s*잘\s*쓰는|AI로\s*(마케팅|일하는|문서|콘텐츠|컨텐츠)|"
    r"AI\s*(블로그|드라마|애니메이션|광고|홍보|시각|숏드라마|프로그램)|미드저니|나노바나나|쳇GPT|챗GPT|인공지능\s*능숙|AI\s*능숙|AI와\s*함께|"
    r"AI를\s*활용|AI\s*기술을\s*활용|Agent\s*활용|ChatGPT|GPT\s*활용|AI\s*도구|자동화\s*툴", re.I)
DATA = re.compile(r"라벨러|라벨링|데이터셋|데이터\s*(구축|검수|수집|가공|분류|평가)|응답\s*평가|품질\s*평가|학습용|번역\s*검수|TTS\s*생성", re.I)
FIELD = re.compile(r"생산|제조\s*(신입|공채|팀|사원|ㅣ|\|)|ㅣ\s*제조|오퍼레이터|금형|프레스|시공|공사|현장|설비|기술자\s*양성|안전보건|안전관리|시설|품질팀|품질관리|운전원|공채", re.I)
INST_T = re.compile(r"대학교|대학\s|대학원|산학협력단|사업단|조교|학과|AI정보원|교육센터|연구센터|인재양성팀", re.I)
DEV2 = re.compile(r"DevOps|프로그래머|Builder|모델러|연구요원|소프트웨어|S/W|(?<![A-Za-z])SW(?![A-Za-z])|Technical Lead|시스템\s*구축|장비\s*설계|기구\s*설계|설계\s*부문|AI\s*전문가|AI기술\s*인재|AI\s*개발", re.I)
PROC2 = re.compile(r"프로덕트\s*오너|(?<![A-Za-z])TPM(?![A-Za-z])|프로젝트\s*매니저|Project\s*Manager|유지보수|Operations|도입\s*운영|Project Leader|(?<![A-Za-z])PL(?![A-Za-z])", re.I)
SELL_AI = re.compile(r"(AI|인공지능|LLM)\s*[\w·&/\- ]{0,14}?(영업|세일즈|Sales|사업개발|사업\s*개발|BD|Pre-Sales|PreSales|사업\s*기획|사업관리|사업\s*운영|투자|심사역|MD)", re.I)
CONSULT = re.compile(r"컨설턴트|컨설팅|PI\s*전문가|AI\s*전략|AX\s*전략|AI\s*업무\s*혁신|혁신컨설팅", re.I)
SELL = re.compile(r"영업|세일즈|Sales|사업개발|사업\s*개발|(?<![A-Za-z])BD(?![A-Za-z])|수주|(?<![A-Za-z])AE(?![A-Za-z])|Business Development", re.I)
SUP2 = re.compile(r"상담\s*(사원|모집)|CS\s*상담|투자\s*심사역|심사역", re.I)


def classify_title(t, orig=""):
    """t: 회사명을 지운 제목(괄호 포함). orig: 원래 제목(기관명 판정용). AI가 괄호 밖에 있는 공고(AI 태그 없음)."""
    if NOT_AI.search(t) and not (E_RE.search(t) or E_TITLE2.search(t)):  # 생성형 AI 등이 함께 있으면 Illustrator로 보지 않음
        return "인공지능 아님"
    job = BR.sub(" ", t)
    if WORKPLACE.search(t):
        return "근무환경 문구"
    if DATA.search(t):
        return "A 개발"                                   # 데이터 구축·검수(판정 기준: 데이터 개발·검증)
    e = bool(E_TITLE.search(t) or E_TITLE2.search(t))
    if INST_T.search(orig or t) and not DEV_CORE.search(job):
        return "회사·브랜드·기관명"
    if FIELD.search(job) and not (DEV.search(job) or DEV2.search(job)):
        return "C 지원 직무"
    if SUP.search(job) or SUP2.search(job):
        return "E AI 활용 표현(지원 직무)" if e else "C 지원 직무"
    if TEACH.search(job):
        return "AI 교육 강사(묶음 결정)"
    if (SELL_AI.search(t) or SELL.search(job)) and not (DEV_CORE.search(job) or e):
        return "D 업무 대상만"
    if DEV.search(job) or DEV2.search(job):
        return "A 개발"
    if (PROC.search(job) or PROC2.search(job)) and not BIZ_STRONG.search(job):
        return "B 개발 과정 비개발"
    if e:
        return "E AI 활용 표현"
    if CONSULT.search(job):
        return "AI 도입 컨설팅(묶음 결정)"
    if BIZ_STRONG.search(job) or BIZ.search(job) or re.search(r"(?<![A-Za-z])MD(?![A-Za-z])", job):
        return "D 업무 대상만" if OBJECT.search(t) else "확인 필요"
    return "확인 필요"
