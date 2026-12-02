# -*- coding: utf-8 -*-
"""2026-12-02 사용자 화면: 하이패스 영수증 인쇄물(IMG_5725)이 '⚠ 2026-11-11 톨게이트, 금액 못 읽음'으로 뜸.
'영수증' 글자를 못 읽어 인쇄물로 알아보지 못하고 보통 영수증으로 봤음. 사용자: "금액을 못 읽어도 괜찮아,
확인으로 뜨지 않게, 나중에 Toll 쪽에 영수증 첨부만 할 거야".
→ 영수증마다 찍힌 '하이패스는 빠르고 편리합니다'·'한국도로공사'가 여러 번 보이면 인쇄물, 금액은 확인하지 않고
같은 달 사용내역에 함께 첨부만(사용내역을 못 찾으면 경비로 만들지 않음). (영업소 이름·번호는 가짜)"""

import concur_auto as ca

SHEET = """하이패스는 빠르고 편리합니다
하이패스는 빠르고 편리합니다
한국도로공사 가나영업소
한국도로공사 다라영업소
TEL:000-000-0000
사업자번호:1자또-包1%
2026년11월11일 14시05분
입구영업소: 마바
4,2OO원(카드"""

ONE_RECEIPT = """하이패스는 빠르고 편리합니다
영수증
한국도로공사 가나영업소
2026년11월11일 14시05분
입구영업소: 마바
통행료 3,200원"""

STATEMENT = """기간별 사용내역
카드구분 선불 하이패스
조회 기간 2026년 11월 01일 ~ 2026년 11월 30일
(총 17건 / 총액 65,400원)
2026/11/03 10:14:21 가나 다라 3,200
2026/11/28 06:36:02 가나 마바 1,200"""


def build(tmp_path, monkeypatch, texts):
    src = tmp_path / "src"
    src.mkdir()
    for name in texts:
        (src / name).write_bytes(b"x")

    class FakeOcr:
        def __init__(self, temp_dir):
            pass

        def read(self, path):
            return texts[path.name]

    monkeypatch.setattr(ca, "WindowsOcr", FakeOcr)
    cfg = ca.default_settings()
    cfg.update({"영수증_원본_폴더": str(src), "영수증_보정_사용": False})
    results = tmp_path / "결과"
    results.mkdir()
    recs = ca.build_receipts(cfg, ca.TargetMonth(2026, 11), [], results, tmp_path / "w", lambda s="": None)
    by = {r.original.name: r for r in recs}
    path = results / "list.csv"
    ca.save_receipt_list(recs, by, path)
    rows = {r["파일"]: r for r in ca.read_csv_dicts(path)}
    return by, rows


def test_sheet_without_receipt_word_is_recognized():
    assert ca.is_hipass_sheet(SHEET)                       # 예전: '영수증' 글자가 없어 인쇄물이 아님
    assert not ca.is_hipass_sheet(ONE_RECEIPT)             # 톨게이트에서 받은 영수증 한 장은 인쇄물이 아님
    assert not ca.is_hipass_sheet(STATEMENT)


def test_sheet_attached_to_statement_without_amount_check(tmp_path, monkeypatch):
    by, rows = build(tmp_path, monkeypatch, {"2026-12-02_090000.jpg": STATEMENT, "2026-12-02_090200.jpg": SHEET})
    sheet, stmt = by["2026-12-02_090200.jpg"], by["2026-12-02_090000.jpg"]
    assert sheet.bundled_into == stmt.original.name and not sheet.use and sheet.total == 0
    assert [p.name for p in stmt.bundle] == ["2026-12-02_090200.jpg"] and stmt.total == 65400
    assert ca.review_status(rows["2026-12-02_090200.jpg"]) == "✓"            # 예전: ⚠ 금액 못 읽음
    assert rows["2026-12-02_090200.jpg"]["확인 필요"] == "" or "금액" not in rows["2026-12-02_090200.jpg"]["확인 필요"]


def test_lone_sheet_is_not_an_expense_and_not_asked(tmp_path, monkeypatch):
    by, rows = build(tmp_path, monkeypatch, {"2026-12-02_090200.jpg": SHEET})
    sheet = by["2026-12-02_090200.jpg"]
    assert not sheet.use and sheet.total == 0 and sheet.skip_reason == ca.HIPASS_SHEET_ALONE_NOTE
    assert ca.receipt_issues(sheet, [sheet]) == []
    assert ca.review_status(rows["2026-12-02_090200.jpg"]) == "✕ 뺌"         # 금액 0원 경비를 만들지 않음
    sheet.use = True                                                         # 사용자가 넣기로 해도 금액은 묻지 않음
    assert "금액 못 읽음" not in ca.receipt_issues(sheet, [sheet])


def test_single_toll_receipt_still_counts(tmp_path, monkeypatch):
    by, rows = build(tmp_path, monkeypatch, {"2026-11-11_140600.jpg": ONE_RECEIPT})
    rec = by["2026-11-11_140600.jpg"]
    assert rec.use and rec.total == 3200 and rec.category == "톨게이트"


# ---------- 2026-12-02 두 번째 화면: 멀리서 찍은 사용내역(IMG_5723)을 거의 못 읽어 인쇄물 두 장이 붙을 곳이 없었음 ----------

def test_paper_photo_with_tiny_table_is_read_bigger(tmp_path, monkeypatch):
    import pytest
    pytest.importorskip("cv2")
    pytest.importorskip("PIL")
    from PIL import Image
    src = tmp_path / "src"
    src.mkdir()
    texts = {"2026-12-02_090000.jpg": "1/1",                             # 표 글자가 작아 거의 못 읽음
             "2026-12-02_090100.jpg": SHEET.replace("11월11일", "11월03일"),
             "2026-12-02_090200.jpg": SHEET}
    for name in texts:
        Image.new("RGB", (40, 60), "white").save(src / name)            # 흰 종이 사진
    zoom_calls = []

    class FakeOcr:
        def __init__(self, temp_dir):
            pass

        def read(self, path):
            return texts.get(path.name, "")

        def read_zoomed(self, path):
            zoom_calls.append(path.name)
            return STATEMENT if path.name == "2026-12-02_090000.jpg" else ""

    monkeypatch.setattr(ca, "WindowsOcr", FakeOcr)
    cfg = ca.default_settings()
    cfg.update({"영수증_원본_폴더": str(src), "영수증_보정_사용": False})
    results = tmp_path / "결과"
    results.mkdir()
    recs = ca.build_receipts(cfg, ca.TargetMonth(2026, 11), [], results, tmp_path / "w", lambda s="": None)
    by = {r.original.name: r for r in recs}
    stmt = by["2026-12-02_090000.jpg"]
    assert "2026-12-02_090000.jpg" in zoom_calls                         # 예전: 영수증 글자가 없어 크게 읽지 않았음
    assert stmt.use and stmt.total == 65400 and stmt.main_date.startswith("2026-11") and stmt.category == "톨게이트"
    assert sorted(p.name for p in stmt.bundle) == ["2026-12-02_090100.jpg", "2026-12-02_090200.jpg"]
    assert all(by[n].bundled_into == stmt.original.name for n in ("2026-12-02_090100.jpg", "2026-12-02_090200.jpg"))
