"""실습일지 생성기 — A4 2쪽, ReportLab + 맑은 고딕. 1~7호와 같은 틀(색 막대 제목·숫자 칸·표·글머리표).

사용(저장소 루트에서)
  1) 아래 「이번 호」 상수(호수·주차·날짜·지난 일지 날짜)와 `story`(본문)를 고친다 — 본문은 9호 내용이 들어 있어 그대로 틀로 쓴다(앞 호는 git 기록에)
  2) PYTHONUTF8=1 python tools/journal/make_journal.py            → docs/실습일지<호수>_노선_타당성_분석_시뮬레이터.pdf
  3) 만든 PDF 를 **눈으로 연다**(쪽 경계에서 블록이 쪼개지는지, 2쪽에 들어가는지) — 내장 브라우저로 `file:///…pdf` 를 열면 설치 없이 보인다

**숫자는 기록에서 뽑는다** — 커밋 수는 `git rev-list --count <지난 일지 커밋>..HEAD`, 테스트 수는 CLAUDE.md 「테스트」 절, 측정값은 docs/engineering-notes.md·research-log.md.
지어내지 말 것(7호도 그렇게 대조했다). 「이번에 한 일」 숫자 칸의 「전 → 후」 의 전은 **지난 일지의 후**다.

**알아 둘 것**
- 7호는 「지금 화면」 대신 **측정값 막대 차트**(`time_chart`)를 넣었다 — 그 주 일이 서버 성능이라서. 지도 화면이 주제면 스크린샷(PIL 로 자른 JPG)을 `RLImage` 로 넣는다(6호 방식).
  이 PC 의 내장 브라우저는 지도 타일이 비어 나오니 실제 화면은 Chrome 으로 찍을 것.
- matplotlib 가 없어 차트는 ReportLab 그래픽(`Drawing`)으로 그린다 — 새 패키지가 필요 없다.
- **윈도우 전용**: 글꼴 경로(`C:/Windows/Fonts/malgun*.ttf`). 다른 OS 면 맑은 고딕 파일 경로를 바꾼다.
"""
from pathlib import Path

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT = Path(__file__).resolve().parents[2]

# ── 이번 호 ── 다음 호에는 여기만 고친다
ISSUE = 9                      # 호수
WEEK = 14                      # 심화응용프로젝트 주차
DATE = '2026년 11월 30일'
PREV_DATE = '11월 26일'        # 지난 일지 날짜
OUT = ROOT / 'docs' / f'실습일지{ISSUE}_노선_타당성_분석_시뮬레이터.pdf'

pdfmetrics.registerFont(TTFont('Malgun', r'C:\Windows\Fonts\malgun.ttf'))
pdfmetrics.registerFont(TTFont('MalgunBold', r'C:\Windows\Fonts\malgunbd.ttf'))
pdfmetrics.registerFontFamily('Malgun', normal='Malgun', bold='MalgunBold')

INK = colors.HexColor('#1f2937')
MUTED = colors.HexColor('#6b7280')
LINE = colors.HexColor('#d9dde3')
HEAD = colors.HexColor('#eef2f7')
ACCENT = colors.HexColor('#1a56db')
SOFT = colors.HexColor('#f5f8fd')
BAR_OLD = colors.HexColor('#b8c0cc')
CONTENT_W = 174 * mm

title = ParagraphStyle('t', fontName='MalgunBold', fontSize=16, leading=21, textColor=INK)
sub = ParagraphStyle('s', fontName='Malgun', fontSize=9, leading=13, textColor=MUTED)
h_text = ParagraphStyle('h', fontName='MalgunBold', fontSize=12, leading=15, textColor=INK)
h3 = ParagraphStyle('h3', fontName='MalgunBold', fontSize=10.2, leading=14, textColor=ACCENT, spaceBefore=5, spaceAfter=1)
body = ParagraphStyle('b', fontName='Malgun', fontSize=9.6, leading=14.6, textColor=INK, spaceAfter=2)
bullet = ParagraphStyle('bl', parent=body, leftIndent=11, bulletIndent=2, spaceAfter=1.5)
cap = ParagraphStyle('c', parent=body, fontSize=8.5, leading=12, textColor=MUTED)
cell = ParagraphStyle('cell', parent=body, fontSize=9, leading=12.8, spaceAfter=0)
cellb = ParagraphStyle('cellb', parent=cell, fontName='MalgunBold')
stat_num = ParagraphStyle('sn', fontName='MalgunBold', fontSize=14, leading=17, textColor=ACCENT, alignment=1)
stat_lbl = ParagraphStyle('sl', fontName='Malgun', fontSize=8.5, leading=11, textColor=MUTED, alignment=1)


def P(text, style=body):
    return Paragraph(text, style)


def B(*items):
    return [Paragraph(t, bullet, bulletText='•') for t in items]


def heading(text):
    """제목 왼쪽에 색 막대 — 절이 바뀌는 곳이 눈에 띄게"""
    t = Table([[None, Paragraph(text, h_text)]], colWidths=[2.2 * mm, CONTENT_W - 2.2 * mm])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, 0), ACCENT),
        ('LEFTPADDING', (0, 0), (0, 0), 0), ('RIGHTPADDING', (0, 0), (0, 0), 0),
        ('LEFTPADDING', (1, 0), (1, 0), 7),
        ('TOPPADDING', (0, 0), (-1, -1), 1), ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))
    return [Spacer(1, 7), t, Spacer(1, 4)]


def table(rows, widths, first_bold=True):
    data = []
    for i, r in enumerate(rows):
        data.append([P(c, cellb if i == 0 or (j == 0 and first_bold) else cell) for j, c in enumerate(r)])
    t = Table(data, colWidths=widths)
    t.setStyle(TableStyle([
        ('GRID', (0, 0), (-1, -1), 0.5, LINE),
        ('BACKGROUND', (0, 0), (-1, 0), HEAD),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 6), ('RIGHTPADDING', (0, 0), (-1, -1), 6),
        ('TOPPADDING', (0, 0), (-1, -1), 3.5), ('BOTTOMPADDING', (0, 0), (-1, -1), 3.5),
    ]))
    return t


def stats(items):
    """숫자 칸 — 큰 숫자 + 작은 이름"""
    w = CONTENT_W / len(items)
    t = Table([[P(n, stat_num) for n, _ in items], [P(l, stat_lbl) for _, l in items]], colWidths=[w] * len(items))
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), SOFT),
        ('LINEAFTER', (0, 0), (-2, -1), 0.5, LINE),
        ('TOPPADDING', (0, 0), (-1, 0), 5), ('BOTTOMPADDING', (0, -1), (-1, -1), 5),
        ('TOPPADDING', (0, 1), (-1, 1), 0),
    ]))
    return t


def time_chart():
    """최악 노선(서울 지그재그 981km, 점 50개, 역 7,475행) 계산 한 건의 걸린 시간 — 이번 주에 잰 값만"""
    rows = [('처음', 19.3), ('① 역 저장을 JDBC 배치로', 6.7), ('② 거리 계산의 삼각함수 제거', 2.3), ('③ 경로 탐색을 이분 탐색으로', 1.7)]
    label_w, bar_max_w, bar_h, gap = 52 * mm, 96 * mm, 9 * mm, 4.5 * mm
    height = len(rows) * (bar_h + gap) + 4 * mm
    d = Drawing(CONTENT_W, height)
    vmax = rows[0][1]
    y = height - bar_h - 2 * mm
    for i, (name, sec) in enumerate(rows):
        last = i == len(rows) - 1
        w = max(bar_max_w * sec / vmax, 1.2 * mm)
        d.add(String(label_w - 3 * mm, y + 2.6 * mm, name, fontName='MalgunBold' if last else 'Malgun', fontSize=9, fillColor=INK, textAnchor='end'))
        d.add(Rect(label_w, y, w, bar_h, fillColor=ACCENT if last else BAR_OLD, strokeColor=None))
        d.add(String(label_w + w + 2.5 * mm, y + 2.6 * mm, f'{sec:.1f}초', fontName='MalgunBold', fontSize=9.5, fillColor=ACCENT if last else INK))
        y -= bar_h + gap
    d.add(Line(label_w, 0, label_w, height - 1 * mm, strokeColor=LINE, strokeWidth=0.8))
    return d


story = [
    P('실습일지 — 지도 기반 노선 타당성 분석 시뮬레이터', title),
    P('컴퓨터시스템공학과 3학년 2학기 · 202245079 신선호', sub),
    P(f'심화응용프로젝트 {WEEK}주차 · {DATE} (지난 일지 {PREV_DATE} 이후)', sub),

    *heading('1. 이번 주 핵심 — 서버에 올리고, 지금 있는 대중교통과 견주기'),
    P('지난 일지에 남겨 둔 <b>EC2 업로드</b>를 마쳐, 실제 서버에서 <b>회원가입부터 노선 계산까지</b> 확인했습니다. 이어서 지도 아래에 '
      '<b>그린 노선의 양 끝을 지금 있는 대중교통으로 가면 어떻게 되는지</b>를 보여 주는 비교 기능(TMAP 대중교통 API)을 만들었습니다. '
      '카드를 누르면 그 경로가 지도에 그려집니다. 이 기능은 <b>이 PC 에서 확인했고 서버에는 아직 올리지 않았습니다.</b>'),

    *heading('2. 이번에 한 일'),
    stats([('7개', '커밋'), ('322 → 322', 'ETL 테스트'), ('358 → 382', '백엔드 테스트'), ('123 → 146', '프론트엔드 테스트')]),
    Spacer(1, 5),
    table([
        ['과제', '결말'],
        ['EC2 배포', '2GB 서버 + 스왑 2GB 에 올림. 밖에서 열린 포트는 <b>22·80 뿐</b>(DB·Redis 는 닫힘), 가입·계산 확인. 내리고 올리는 방법을 문서화'],
        ['지도 위의 어긋남', '철도 행에서 산·물 표시가 <b>선 밖 허공에 뜨던 것</b>을 고침, 너무 크던 상세 창·그래프를 줄임'],
        ['대중교통 비교', '실제 경로 <b>최대 3개</b>(버스 번호·노선 색·도보·요금)를 신설안과 나란한 상자로 표시'],
        ['지도에 경로 그리기', '상자를 누르면 탑승 구간은 <b>노선 색 실선</b>, 걷는 구간은 <b>회색 점선</b>. 다시 누르면 지움'],
        ['고정 도메인', '켤 때마다 바뀌는 IP 를 DuckDNS 에 알리는 스크립트를 준비 — <b>서버에서는 시험하지 않음</b>'],
        ['남은 것', 'HTTPS, 서버에 비교 기능 반영, 복선전철 수요 하한(KRIC 키), 운영비 근거'],
    ], [32 * mm, CONTENT_W - 32 * mm]),

    *heading('3. 주요 작업'),
    P('① 서버에 올리며 막힌 곳', h3),
    table([
        ['증상', '원인', '해결'],
        ['서울 리전을 고를 수 없음', '계정이 시드니 리전에 배정돼 있음', '시드니에서 진행'],
        ['서버 안에서는 열리는데 밖에서 안 열림', '방화벽에서 HTTP(80) 대신 <b>HTTPS(443)</b> 를 허용', '80 허용 — 80 은 시간 초과, 443 은 연결 거부였던 것이 단서'],
        ['빌드 명령이 시작되지 않고 멈춤', '명령 끝의 <b>&amp;</b> 가 앞 명령까지 뒤로 보내, 기록 보기 화면에서 정지', '코드 받기와 빌드를 따로 실행'],
        ['껐다 켜니 보조 메모리 0, 주소 바뀜', '스왑 자동 연결 설정이 없었고, 퍼블릭 IP 는 고정이 아님', '자동 연결 설정과 주소 갱신 절차를 문서화'],
    ], [46 * mm, 66 * mm, CONTENT_W - 112 * mm], first_bold=False),
    KeepTogether([P('② 실제로 불러 봐야 알 수 있었던 것', h3),
    *B('출발 시각을 평일 08:00 과 03:00 으로 불러 비교하니, 시각은 <b>운행 여부 표시만</b> 바꾸고 경로 목록과 소요시간은 거의 같았습니다 → 화면에도 「운행 여부는 평일 08:00 기준」 이라고 씁니다',
       '대표 노선이 「운행 안 함」 인데 <b>같은 구간의 급행은 운행 중</b>인 경우가 있었습니다 → 다니는 대체 노선을 보여 줍니다. 운행하지 않는 심야버스도 목록에 섞여 와 따로 표시합니다')]),
    KeepTogether([P('③ 선 따로, 표시 따로', h3),
    *B('철도 행은 정차역을 큰길로 옮겨 <b>지도의 선은 역을 잇는데</b>, 터널비·구역 경고와 산·물 안내는 <b>처음 찍은 직선</b>으로 재고 있었습니다 → 서버와 화면이 같은 선을 쓰게 함',
       '고친 전후를 노선 24개로 견주니 <b>철도 행의 경고 8칸만</b> 바뀌고 터널비·B/C 는 그대로였습니다')]),

    KeepTogether([
        *heading('4. 정한 규칙과 이유'),
        table([
            ['항목', '기준'],
            ['호출 아끼기', '무료가 하루 10건 → <b>버튼을 누를 때만</b> 부르고 서버가 상한을 셈. 셀 수 없으면(Redis 중단) <b>부르지 않음</b>'],
            ['저장', '같은 요청은 <b>12시간만</b> 담아 다시 씀(약관: 24시간 이상 쓸 수 없음). DB 에는 저장하지 않음'],
            ['비교 표기', '<b>「몇 분 빠름」 을 쓰지 않음</b> — 신설안은 역에서 역까지, 실제 경로는 걷기가 든 시간이라 빼면 틀린 숫자'],
            ['지도의 선', 'API 가 준 좌표만 그림. 좌표가 없는 구간은 <b>직선으로 지어내지 않음</b>'],
        ], [32 * mm, CONTENT_W - 32 * mm]),
        P('확인: 서울시청~잠실에서 신설 광역급행은 역~역 <b>9분</b>, 실제 경로 셋은 문앞까지 <b>48~81분</b>(기준이 달라 차이는 적지 않음). '
          '하루 상한 검사를 일부러 끄면 해당 테스트가 깨지는 것도 확인했습니다.', cap),
    ]),
    P('한계', h3),
    *B('<b>HTTPS 가 없어</b> 서버의 로그인 정보가 암호화 없이 오갑니다. 12월 7일 발표는 <b>이 PC 에서 시연</b>하기로 했습니다',
       '실제 경로의 시간에 <b>대기 시간이 드는지</b>는 응답만으로 알 수 없습니다',
       '대중교통 API 의 <b>하루 10건</b> 제한 때문에 발표 전에 시연 노선을 미리 한 번씩 조회해 둬야 합니다'),

    *heading('5. 느낀 점'),
    *B('<b>배포는 코드 밖에서 막힙니다.</b> 앱은 정상인데 리전·방화벽·메모리·주소 같은 설정에서 멈췄고, 어디까지 되는지를 안과 밖에서 나눠 확인하니 원인이 좁혀졌습니다',
       '<b>문서만 믿으면 안 됩니다.</b> 출발 시각과 운행 여부는 실제 응답을 두 번 받아 비교해 보고서야 뜻을 알았습니다',
       '<b>숫자를 나란히 놓기 전에 기준부터 맞춰야 합니다.</b> 9분과 48분은 재는 구간이 달라, 빼서 보여 주면 새 노선에 유리한 말이 됩니다'),
]


def page_number(canvas, doc):
    canvas.setFont('Malgun', 9)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, A4[1] - 11 * mm, str(doc.page))


doc = SimpleDocTemplate(str(OUT), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=13 * mm,
                        title=f'실습일지 {ISSUE} — 노선 타당성 분석 시뮬레이터', author='신선호')
doc.build(story, onFirstPage=page_number, onLaterPages=page_number)
print(OUT)
