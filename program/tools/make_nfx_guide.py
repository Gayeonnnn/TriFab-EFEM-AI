"""Writes assets/docs/NFX_batch_guide.docx: step-by-step procedure for people who run the NFX batch cases by hand.
Run once by the developer (python-docx). The docx is copied into every NFX batch pack."""
import os
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Cm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "docs", "NFX_batch_guide.docx")
NAVY = RGBColor(0x0C, 0x23, 0x40); BLUE = RGBColor(0x15, 0x65, 0xC0); GREY = RGBColor(0x66, 0x66, 0x66); RED = RGBColor(0xB4, 0x23, 0x18)

d = Document()
st = d.styles["Normal"]; st.font.name = "Malgun Gothic"; st.font.size = Pt(10)
st.element.rPr.rFonts.set(qn("w:eastAsia"), "Malgun Gothic")
for s in d.sections:
    s.left_margin = s.right_margin = Cm(2); s.top_margin = s.bottom_margin = Cm(1.8)


def shade(cell, hexcol):
    tcPr = cell._tc.get_or_add_tcPr(); sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), hexcol); tcPr.append(sh)


def H(text, lvl=1):
    if lvl == 1:
        CNT[0] = 0
    p = d.add_heading(level=lvl); r = p.add_run(text); r.font.color.rgb = NAVY; r.font.name = "Malgun Gothic"
    r._element.rPr.rFonts.set(qn("w:eastAsia"), "Malgun Gothic")
    return p


def P(*parts, size=None):
    """parts: str or (str, 'b'|'menu'|'grey'|'red')"""
    p = d.add_paragraph()
    for x in parts:
        t, k = (x, "") if isinstance(x, str) else x
        r = p.add_run(t)
        if k == "b": r.bold = True
        if k == "menu": r.font.color.rgb = BLUE; r.bold = True
        if k == "grey": r.font.color.rgb = GREY
        if k == "red": r.font.color.rgb = RED; r.bold = True
        if size: r.font.size = Pt(size)
    return p


CNT = [0]


def STEP(*parts):
    CNT[0] += 1
    p = P((f"{CNT[0]}. ", "b"), *parts); p.paragraph_format.left_indent = Cm(0.6); p.paragraph_format.first_line_indent = Cm(-0.5)
    return p


def BUL(*parts):
    p = P(*parts); p.style = d.styles["List Bullet"]; return p


def CHECK(text):
    t = d.add_table(rows=1, cols=1); t.style = "Table Grid"
    c = t.rows[0].cells[0]; shade(c, "FFF4E5")
    c.paragraphs[0].add_run("확인 필요  ").bold = True
    c.paragraphs[0].runs[0].font.color.rgb = RED
    c.paragraphs[0].add_run(text)
    d.add_paragraph()


def TABLE(head, rows, widths=None, fs=9):
    t = d.add_table(rows=1, cols=len(head)); t.style = "Table Grid"; t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(head):
        c = t.rows[0].cells[i]; c.text = ""; r = c.paragraphs[0].add_run(h); r.bold = True; r.font.color.rgb = RGBColor(255, 255, 255)
        r.font.size = Pt(fs); shade(c, "0C2340")
    for k, row in enumerate(rows):
        cs = t.add_row().cells
        for i, v in enumerate(row):
            cs[i].text = ""; r = cs[i].paragraphs[0].add_run(str(v)); r.font.size = Pt(fs)
            if k % 2: shade(cs[i], "F3F7FB")
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    d.add_paragraph()
    return t


# ------------------------------------------------------------------ title
t = d.add_paragraph(); r = t.add_run("NFX 배치 해석 절차서"); r.bold = True; r.font.size = Pt(20); r.font.color.rgb = NAVY
P(("EFEM 프레임 빔 모델 · 자동화 프로그램 결과와 MIDAS NFX 결과 대조 · 3조 TriFab", "grey"))
P(("첨단AX 반도체장비 카티아설계·해석 AI 캠프 1회차 1차 프로젝트", "grey"))
P("처음 하는 사람 기준으로 클릭 순서대로 적었습니다. ", ("파란 글씨", "menu"),
  "는 NFX 메뉴 이름입니다. 공식 자료나 팀 이전 작업에서 확인한 이름만 파란 글씨로 썼고, 확인하지 못한 메뉴는 ",
  ("확인 필요", "red"), " 상자로 따로 표시했습니다. 처음 1건을 할 때 실제 메뉴 이름을 이 문서에 고쳐 적어 두면 나머지 사람이 편합니다.")

H("0. 이 작업으로 얻는 것", 1)
P("자동화 프로그램은 EFEM 프레임을 빠른 빔 모델로 풉니다. 같은 모델을 NFX로 풀어 결과가 얼마나 맞는지 확인하면,")
BUL("평가기준 ④ L4 ", ("‘해석 결과 대비 검증’", "b"), " 근거 (오차표, R², MAE 그래프)")
BUL("학습 데이터 ", ("nfx_dataset.csv", "b"), " (프로그램 값과 NFX 값이 같이 들어 있어 보정 모델을 학습할 수 있음)")
P("케이스는 50건 (프로그램에서 바꿀 수 있음)이고, 2명이 25건씩 나눕니다 (엑셀 ‘담당’ 열). "
  "모든 케이스는 ", ("보강 전 초기 프레임", "b"), " 입니다. 프레임 크기 (그룹 A~E), 하중 4가지, 프로파일 (30×30 / 40×40) 이 케이스마다 다릅니다.")

H("1. 묶음 파일 구성", 1)
TABLE(["파일", "내용"], [
    ["NFX_results_<날짜>.xlsx", "결과 기입 엑셀. 노란 칸 5개에 NFX 값을 적음. ‘읽는 위치’ 시트에 요약"],
    ["CASEnn/CASEnn_static.bdf", "선형 정적 해석 모델 (Nastran 형식 텍스트). 절점·바 요소·단면·구속·절점 하중이 모두 들어 있음"],
    ["CASEnn/CASEnn_modal.bdf", "모드 해석 모델. 같은 형상 + 절점 질량 (CONM2)"],
    ["CASEnn/CASEnn_nodes.csv, _elements.csv", "같은 모델을 표로 (불러오기가 안 될 때 직접 만들기용)"],
    ["CASEnn/CASEnn_case_info.csv", "하중·경계조건 설명, FFU·로봇 절점 번호, 프로그램 결과"],
    ["cases.json", "프로그램이 결과를 다시 불러올 때 쓰는 정보 (지우지 마세요)"],
], [5.5, 11])
P(("단위: mm, N, MPa, Hz. 질량은 kg (파일 안 PARAM, WTMASS, 0.001 로 t 환산 — 팀 기존 .mec 와 같은 방식). ", "grey"),
  ("zip 은 영문 경로에 풀어 주세요 (예: D:\\NFX_BATCH). 한글 경로는 프로그램에 따라 파일이 안 열릴 수 있습니다.", "grey"))
P(("자중·패널 무게는 이미 절점 하중 (FORCE) 에 들어 있습니다. NFX 에서 자중 / 중력 (GRAV) 을 추가하면 두 번 들어갑니다.", "red"))

H("2. 방법 A (권장) — Nastran 파일 불러와서 바로 해석", 1)
P("NFX 는 Nastran 파일을 바로 열 수 있습니다 (12/17 팀 PC NFX 화면에서 ‘열기’ 창의 파일 형식 ‘Standard Nastran Files (*.bdf)’ 확인, 소개 자료 [1]). 케이스당 약 5~8분 (가정).")
H("2.1 선형 정적 (변위·응력)", 2)
STEP(("새로 만들기", "menu"), " → 3차원 / 일반 모델 [2]. ", ("도구 > 옵션 > 일반 > 단위계", "menu"), " 를 N-mm 계열로 [2].")
STEP("Nastran 파일 열기 → ", ("열기", "menu"), " 창에서 ", ("파일 형식: Standard Nastran Files (*.bdf)", "menu"),
     " 로 바꾸고 (기본값 Nastran Files (*.nas) 이면 파일이 안 보임) → CASEnn 폴더로 가서 ", ("CASEnn_static.bdf", "b"), " 선택 → ", ("열기(O)", "menu"), ".")
P(("이 ‘열기’ 창을 띄운 메뉴 위치를 처음 한 사람이 여기에 적어 주세요: ____________________", "grey"))
STEP("불러온 뒤 확인: 모델 트리의 절점 수 · 1D 요소 수가 엑셀 ‘절점 수’ · ‘요소 수’ 와 같은지, 프레임 가로가 1350 근처 (mm) 인지.")
STEP("재질: E 69,000 MPa, G 26,000 MPa, 밀도 0 (자중은 하중에 이미 있음). 특성: 1D 바, 30×30 이면 A 330 mm², I 27,000 mm⁴ (두 축 같음), J 8,000 mm⁴, "
     "40×40 이면 A 560, I 90,000, J 25,000. 응력 회복점 C·D·E·F = (±c, ±c), c = 15 (30×30) / 20 (40×40). 파일에 들어 있으니 값만 확인합니다.")
STEP("경계조건: 바닥 캐스터 절점 6개 (보강 전) 가 병진 3방향 (1, 2, 3) 만 구속인지. 회전은 자유입니다.")
STEP("하중: 절점 하중 세트 하나 (Load set 2). 엑셀 ‘하중 합계 Fz’ 와 하중 합이 같아야 합니다 (음수 = 아래).")
STEP(("해석케이스 정의", "menu"), " [2] 에서 선형 정적, 하중 세트·구속 세트가 들어갔는지 확인 → ", ("해석 > 실행", "menu"), " [2].")
P(("CASE26 으로 실제 확인 (12/17): static.bdf 를 열면 해석 케이스 ‘선형 정적해석’ 이 자동으로 만들어져 그대로 실행하면 됩니다.", "grey"))
STEP("결과를 5장 표대로 읽어 엑셀에 적습니다. 결과 트리에는 ", ("전체 변위", "menu"), ", ", ("바요소 축력", "menu"), ", ",
     ("바요소 Y방향 굽힘 모멘트", "menu"), ", ", ("바요소 Z방향 굽힘 모멘트", "menu"), " 4개가 나옵니다 (12/17 팀 PC 화면 확인). 응력 항목은 없으므로 최대 응력은 축력·모멘트로 계산합니다 (5장).")
H("2.2 모드 해석 (1차 고유진동수)", 2)
STEP("새 모델에 ", ("CASEnn_modal.bdf", "b"), " 를 불러옵니다 (정적 모델과 형상 같음, 하중 대신 절점 질량).")
STEP("해석 케이스 창의 ", ("해석 종류", "menu"), " 드롭다운에서 ", ("모드해석", "menu"), " (목록 두 번째) 을 고르고 실행합니다.")
STEP("결과 트리에 ", ("MODE 1 (FREQ=…)", "menu"), " 처럼 진동수가 바로 표시됩니다. MODE 1 의 FREQ 값을 엑셀 ‘1차 고유진동수’ 에 적습니다.")
P(("판정 기준 출처: " + "1차 고유진동수 ≥ 10 Hz: 팀 설정 목표 (공개 규격 출처 없음). 참고: ABB 로봇 제품 매뉴얼의 설치 기초 최소 공진 주파수 22 Hz (IRB 920 3HAC075721-001, IRB 1200 3HAC046983-001). 로봇+기초 기준이라 EFEM 프레임 1차 모드와 직접 비교는 안 됨." + " 링크: manualslib.com/manual/2606209 (IRB 920, p.39), manualslib.com/manual/2532790 (IRB 1200, p.52).", "grey"))
P(("다른 이름으로 저장", "menu"), " [2] 은 영문 이름으로: CASEnn_static.nfx, CASEnn_modal.nfx.")

H("3. 결과를 엑셀에 적기", 1)
STEP("NFX_results_<날짜>.xlsx 를 2명이 하나씩 복사해 가져갑니다 (파일 이름 끝에 _담당1, _담당2).")
STEP("자기 ‘담당’ 행의 노란 칸 5개 + 해석자 · 해석 일자를 적습니다. 숫자만, 단위 없이, 변위는 절대값.")
STEP("다 적으면 자동화 프로그램 ② 구조해석 > NFX 대조 > ", ("NFX 결과 엑셀 불러오기", "b"),
     " 로 파일 두 개를 차례로 불러옵니다. 같은 케이스를 다시 불러오면 새 값으로 바뀝니다. 일부만 적어도 됩니다 (빈 행은 건너뜀).")
P("불러오면 정확도 그래프 (R², MAE, 오차 %) 와 output/nfx_compare.csv, output/nfx_dataset.csv 가 갱신됩니다. "
  "‘_program’ 숨김 시트는 프로그램 값이라 지우지 마세요. 적을 때는 일부러 보이지 않게 해 두었습니다 (NFX 값을 프로그램 값에 맞춰 적지 않도록).")

H("4. 방법 B — 불러오기가 안 될 때 (그룹별 직접 만들기)", 1)
P("같은 그룹 (A~E) 은 프레임 크기가 같습니다. 그룹마다 모델을 한 번만 만들고, 케이스마다 하중 값 4개와 단면만 바꿔 저장합니다.")
STEP("그룹의 첫 케이스 CSV (CASEnn_nodes.csv) 좌표로 절점을 만들고, _elements.csv 의 node_i–node_j 로 1D 바 요소를 만듭니다 (절점 20~30개, 요소 40개 안팎).")
STEP(("요소망 > 재료 > 생성", "menu"), " [2] 등방성 E 69000, G 26000 (또는 ν 0.327), 밀도 0. ",
     ("요소망 > 특성 > 생성", "menu"), " [2] 1D 바, 위 2.1 의 단면값 + 응력 회복점.")
STEP("구속: nodes.csv 의 support = pin 절점에 병진 1·2·3 구속. 하중: nodes.csv 의 Fx, Fy, Fz 를 절점 하중으로.")
STEP("모드 해석용 질량: 하중이 아래 (Fz < 0) 인 절점마다 질량 = −Fz / 9.81 kg (구속 절점 제외) 을 절점 질량으로. "
     "회전 관성은 질량 × 2500 kg·mm² (프로그램과 같은 가정, 1차 진동수에 영향 거의 없음).")
CHECK("1D 바 요소 생성, 절점 하중, 절점 질량, 구속 메뉴 이름. 이 문서에는 확인된 이름이 없습니다. 첫 케이스를 하며 적어 주세요.")
STEP("같은 그룹 다음 케이스: 엑셀의 FFU · 로봇 · 반력 · LPM 값이 바뀐 절점 하중만 그 케이스 nodes.csv 값으로 고치고, 프로파일이 40×40 이면 특성만 바꿔 ‘다른 이름으로 저장’.")

H("5. 결과 읽는 위치", 1)
P("값은 표로 읽습니다 (12/17 CASE26 으로 확인한 순서):")
STEP("왼쪽 ", ("해석 및 결과", "menu"), " 트리에서 결과 항목 (", ("전체 변위", "menu"), " / ", ("바요소 축력", "menu"), " / ",
     ("바요소 Y방향 굽힘 모멘트", "menu"), " / ", ("바요소 Z방향 굽힘 모멘트", "menu"), ") 을 우클릭 → ", ("테이블 보이기", "menu"), ".")
STEP(("레코드 활성화", "menu"), " 창이 뜨면 ID ‘전부’ (예: 1to18) 그대로 확인.")
STEP("전체 변위 표에는 절점별 전체 / X / Y / Z 변위 열이 모두 나옵니다. 성분을 따로 바꿀 필요가 없습니다. 바요소 표는 요소 번호별로 양 끝 값 2열이 나옵니다.")
P(("주의: 컨투어 범례를 우클릭하면 나오는 메뉴 (최소/최대 값, 배치, 색 종류 …) 는 성분 선택이 아닙니다. 표 (테이블 보이기) 로 읽으세요.", "red"))
TABLE(["엑셀 칸", "표", "읽는 법"], [
    ["최대 변위 (mm)", "전체 변위", "‘전체’ 열의 최대값"],
    ["FFU 장착부 변위 (mm)", "전체 변위", "엑셀 ‘FFU 절점’ 번호 행의 Z 열. 절대값"],
    ["로봇 장착부 변위 (mm)", "전체 변위", "엑셀 ‘로봇 절점’ 번호 행의 ‘전체’ 열"],
    ["축력 N / 굽힘 My / 굽힘 Mz", "바요소 축력, 바요소 Y·Z방향 굽힘 모멘트", "엑셀 ‘응력 볼 요소’ 번호 행, 양 끝 2열 중 절대값이 큰 쪽. N, N·mm. 최대 응력 칸은 비워 두면 불러올 때 프로그램이 계산"],
    ["1차 고유진동수 (Hz)", "모드 해석 결과 트리", "MODE 1 (FREQ=…) 의 값"],
], [3.6, 5, 7.8])
P(("축력이 0 으로 나와도 정상입니다. ", "b"), "‘응력 볼 요소’ 는 대부분 로봇 아래 바닥 가로재인데, 양 끝이 캐스터 (구속) 라서 축 방향 힘이 바로 바닥으로 빠집니다. 축력 칸에 0 을 적으면 됩니다.")
TABLE(["CASE26 실측 예 (12/17)", "최대 변위", "FFU (절점 6, Z)", "로봇 (절점 3, 전체)", "요소 25: N / My / Mz", "1차 (Hz)"], [
    ["NFX", "3.5966", "2.5170", "3.5970", "0 / 21,970 / 140,500", "2.3400"],
    ["프로그램 (빔 FEM)", "3.6892", "2.5171", "3.6892", "응력 91.57 MPa", "2.34"],
], [3.4, 2, 2.4, 2.6, 3.4, 1.6], fs=8.5)
P("최대 응력 계산식 (프로그램과 같음): σ = |N| / A + (|My| + |Mz|) × c / I. 30×30: A 330 mm², I 27,000 mm⁴, c 15 mm. 40×40: A 560, I 90,000, c 20. "
  "‘응력 볼 요소’ 는 프로그램 계산에서 응력이 가장 큰 바 요소입니다 (대부분 로봇 아래 바닥 가로재). 같은 모델이라 NFX 에서도 같은 요소가 최대가 됩니다. "
  "NFX 에서 바 응력 출력을 켤 수 있으면 (응력 회복점은 파일에 들어 있음) 그 최대값을 ‘최대 응력’ 칸에 바로 적어도 됩니다.")
P("프로그램 값과 대략 비교하고 싶으면 CASEnn_case_info.csv 아래쪽 ‘프로그램(빔 FEM) 결과’ 를 보세요. 같은 모델이라 보통 몇 % 안에 들어와야 합니다. "
  "이 파일을 독립 계산으로 다시 풀어 프로그램 결과와 0.03 % 이내 (진동수 0.5 % 이내, 반올림 차이) 로 맞는 것을 확인했습니다.")

H("6. 케이스 체크리스트 (케이스마다)", 1)
TABLE(["☐", "확인", "기준"], [
    ["☐", "단위", "프레임 가로 1350 근처 (mm). 1.35 면 m 로 들어온 것"],
    ["☐", "절점 · 요소 수", "엑셀 ‘절점 수’ · ‘요소 수’ 와 같음"],
    ["☐", "단면", "케이스 프로파일 (30×30 / 40×40) 값, 응력 회복점 4개"],
    ["☐", "구속", "캐스터 절점 병진 123, 회전 자유"],
    ["☐", "자중", "추가하지 않음 (GRAV 없음, 재질 밀도 0)"],
    ["☐", "하중 합계", "반력 Z 합 = − 엑셀 ‘하중 합계 Fz’"],
    ["☐", "응력", "‘응력 볼 요소’ 의 축력 · My · Mz 3개 (양 끝 중 큰 쪽)"],
    ["☐", "모드", "해석 종류 ‘모드해석’, MODE 1 FREQ 가 0 Hz 아님"],
    ["☐", "엑셀", "자기 행 (케이스 번호) 에 5개 + 해석자 · 날짜"],
    ["☐", "저장", "CASEnn_static.nfx / CASEnn_modal.nfx (영문)"],
], [1, 4, 11.4])

H("7. 흔한 실수", 1)
for a, b in [("자중을 한 번 더 넣음", "변위·응력이 프레임 자중만큼 커짐. 하중 합계 Fz 와 반력 합으로 바로 잡힘."),
             ("단위 m", "변위가 1000 배 다르거나 진동수가 크게 다름. 불러올 때 단위계 확인."),
             ("축력만 읽음", "축력만으로 응력을 내면 1~3 MPa 수준만 나옴 (팀 12/15 검토에서 실제로 있었던 문제). 굽힘 모멘트 2개도 같이 적기."),
             ("FFU 변위를 합성 변위로 읽음", "FFU 는 Z 방향만. 로봇은 합성."),
             ("절점 번호 혼동", "NFX 가 불러오며 번호를 바꾸면 좌표로 찾기 (CASEnn_nodes.csv)."),
             ("다른 케이스 행에 적음", "엑셀 1열 케이스 번호와 폴더 이름 확인."),
             ("변위 부호", "음수는 절대값으로 적기 (엑셀이 음수를 막음)."),
             ("한글 파일 이름", "압축 풀 때 빠질 수 있음. 영문만.")]:
    BUL((a + ": ", "b"), b)

H("8. 시간 예상과 나누기", 1)
P("방법 A 케이스당 5~8분 (가정) → 25건 약 2~3.5시간 / 인. 방법 B 는 그룹 첫 모델 30~40분 + 케이스당 5분 (가정). "
  "실제 걸린 시간을 비고에 적어 주면 수작업 대비 시간 단축표 (프로그램 ③ 시간 단축 탭) 의 근거가 됩니다.")

H("참고 자료", 1)
for s in ["[1] midas NFX 소개 자료 (Data Exchange: Nastran (MSC, NX, NEi), FEMAP, Ansys, ABAQUS) https://pdf.archiexpo.com/ja/pdf-en/midasit/nfx-description/60379-137847.html",
          "[2] midas MTS 체험판 기술자료 07 「NFX CFD 일반유동해석」 — 새로 만들기, 단위계, 재료·특성 생성, 해석케이스, 해석 > 실행, 다른 이름으로 저장 (팀 NFX_해석순서_가이드.docx 에서 확인한 이름) https://www.midasmts.com/trial/tech-guide/article-7",
          "[3] midas MTS 체험판 「NFX STR 모드해석 (스틸프레임)」 1D Bar + 2D Shell 모드해석 영상 https://www.midasmts.com/trial/tech-guide/video-8",
          "[4] EFEM_Frame_MIDAS_Fix_Request.docx (12/15) — 팀 .mec 형식 (PARAM UNITS MM-N-J-SEC, WTMASS 0.001, PBAR 응력 회복점)"]:
    P((s, "grey"), size=8.5)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
d.save(OUT)
print(OUT)
