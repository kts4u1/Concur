# -*- coding: utf-8 -*-
"""다른 달 영수증 목록에서 이미 쓴 사진은 이 달에 다시 넣지 않음(2026-12-18 사용자: '12월을 고르면 11월 영수증만 골라와서').
11월 영수증을 12월 초에 찍으면 날짜를 못 읽은 사진은 찍은 달(12월)로 들어가, 11월 목록에서 날짜를 고쳐 쓴 사진이
12월 목록에도 나왔음. 12월에는 그해 정산 때문에 12월 영수증을 12월에 넣음."""

from datetime import date
from pathlib import Path

import concur_auto as ca

DEC = ca.TargetMonth(2026, 12)

MAIL = """Re: 가나다병원 장비 설치 관련 숙박 승인요청
보낸 사람: Engineer <engineer@example.com>
받는 사람: Manager <manager@example.com>
제목: 가나다병원 장비 설치 관련 숙박 승인요청
12 월 6 일 7 일 숙박 승인을 요청 드립니다. Approved"""
STATEMENT = "기간별 사용내역 선불Hi-pass 카드구분 전체 (총 13건 / 총액 61,500원)"
SHEET = ("하이패스는 빠르고 편리합니다 영수증 한국도로공사 가나영업소 입구영업소 : 파하 1 종 4,700 원(카드)\n"
         "하이패스는 빠르고 편리합니다 영수증 한국도로공사 다라영업소 입구영업소 : 파하 1 종 4,300 원(카드)\n")


def write_list(path: Path, rows: list):
    """영수증 목록 CSV를 씁니다(rows는 칸 이름 → 값)"""
    ca.write_csv(path, ca.LIST_HEADER, [[r.get(h, "") for h in ca.LIST_HEADER] for r in rows])


def row(name, use, day, taken="", note="", host="", auto_use=None, auto_day=None):
    return {"파일": name, "촬영 시각": taken, "사용(O/X)": use, "날짜": day, "확인 필요": note, "붙는 영수증": host,
            "[자동] 사용": use if auto_use is None else auto_use, "[자동] 날짜": day if auto_day is None else auto_day}


def run(tmp_path, monkeypatch, texts):
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    for name in texts:
        (src / name).write_bytes(b"x")

    class FakeOcr:
        def __init__(self, work_dir):
            pass

        def read(self, path):
            return texts[Path(path).name]

        def read_zoomed(self, path):
            return ""

    monkeypatch.setattr(ca, "WindowsOcr", FakeOcr)
    cfg = ca.default_settings()
    cfg.update({"영수증_원본_폴더": str(src), "영수증_보정_사용": False})
    results = tmp_path / "결과"
    results.mkdir(exist_ok=True)
    lines = []
    recs = ca.build_receipts(cfg, DEC, [], results, tmp_path / "w", lines.append)
    rows = {r["파일"]: r for r in ca.read_csv_dicts(ca.list_csv_path(results, DEC))}
    return {r.original.name: r for r in recs}, rows, lines


def test_used_in_other_months(tmp_path):
    write_list(tmp_path / "영수증목록_2026-11.csv", [
        row("A.jpg", "O", "2026-11-20", "2026-12-02 09:00"),                 # 11월에 쓴 영수증
        row("B.jpg", "O", "2026-12-02"),                                      # 날짜가 그 달이 아님
        row("C.jpg", "O", "2026-11-15", note="날짜 못 읽음(촬영 날짜 사용)"),  # 촬영 날짜로 넣은 것은 서로 가져가지 않게
        row("D.jpg", "X", "2026-11-20", host="A.jpg"),                        # 쓴 영수증에 함께 붙는 사진
        row("E.jpg", "X", "2026-11-15", host="C.jpg"),
        row("F.jpg", "X", "2026-11-10"),
    ])
    write_list(tmp_path / "영수증목록_2026-12.csv", [row("G.jpg", "O", "2026-12-01")])       # 처리할 달 목록은 안 봄
    write_list(tmp_path / "영수증목록_2026-10.csv", [row("H.jpg", "O", "2026-10-05", "2026-11-01 08:00")])
    write_list(tmp_path / "영수증목록_2026-11 (1).csv", [row("I.jpg", "O", "2026-11-03")])    # 엑셀 사본은 안 봄
    assert ca.used_in_other_months(tmp_path, DEC) == {
        "A.jpg": ("2026-11", "2026-12-02 09:00"), "D.jpg": ("2026-11", ""), "H.jpg": ("2026-10", "2026-11-01 08:00")}
    assert ca.used_in_other_months(tmp_path / "없음", DEC) == {}


def test_kept_in_both_months():
    rows = [row("A.jpg", "O", "2026-12-02", note="2026-11 영수증으로 이미 씀(자동 제외)", auto_use="X"),
            row("B.jpg", "X", "2026-12-02", note="2026-11 영수증으로 이미 씀(자동 제외)"),
            row("C.jpg", "O", "2026-12-02", note="2026-11 목록에서도 쓰는 사진: 같은 영수증을 두 번 넣지 않는지 확인"),
            row("D.jpg", "O", "2026-12-02", note=ca.NOT_RECEIPT_ASK_NOTE, auto_use="X")]
    assert ca.kept_in_both_months(rows) == {"A.jpg", "C.jpg"}


def test_november_receipts_taken_in_december_left_out(tmp_path, monkeypatch):
    results = tmp_path / "결과"
    results.mkdir()
    nov = results / "영수증목록_2026-11.csv"
    write_list(nov, [
        row("2026-12-02_090000.jpg", "O", "2026-11-20", "2026-12-02 09:00", auto_use="X", auto_day="2026-12-02"),
        row("2026-12-02_091000.jpg", "X", "2026-11-20", "2026-12-02 09:10", host="2026-12-02_090000.jpg"),
        row("2026-12-02_092000.jpg", "O", "2026-11-02", "2026-11-02 09:20"),   # 이름만 같은 다른 사진(찍은 시각이 다름)
        row("2026-12-03_090000.jpg", "O", "2026-11-28", "2026-12-03 09:00"),
    ])
    before = nov.read_bytes()
    texts = {"2026-12-02_090000.jpg": "합계 4,500 카드",          # 날짜 못 읽음 → 예전에는 찍은 달(12월) 영수증
             "2026-12-02_091000.jpg": "합계 3,000 카드",
             "2026-12-02_092000.jpg": "합계 6,000 카드",
             "2026-12-03_090000.jpg": "2026.11.28 합계 2,000",
             "2026-12-05_090000.jpg": "2026.12.05 주차 합계 5,000",
             "2026-12-06_090000.jpg": "합계 7,000 카드"}
    got, rows, lines = run(tmp_path, monkeypatch, texts)
    assert {n for n, r in got.items() if r.use} == {"2026-12-02_092000.jpg", "2026-12-05_090000.jpg", "2026-12-06_090000.jpg"}
    for name in ("2026-12-02_090000.jpg", "2026-12-02_091000.jpg", "2026-12-03_090000.jpg"):
        assert got[name].skip_reason == "2026-11 영수증으로 이미 씀(자동 제외)"
        assert rows[name]["[자동] 사용"] == "X" and ca.review_status(rows[name]) == "✕ 뺌"
        assert rows[name]["확인 필요"] == "2026-11 영수증으로 이미 씀(자동 제외)"
    assert list(rows)[:3] == ["2026-12-02_092000.jpg", "2026-12-05_090000.jpg", "2026-12-06_090000.jpg"]   # 12월 영수증이 위
    assert ca.find_receipt(list(got.values()), "2026-12-02", 4500) is None
    assert any("다른 달 목록에서 이미 쓴 사진 3장" in l for l in lines)
    assert any("2026-11 영수증 목록에서 이미 쓴 사진은 이 달에 다시 넣지 않습니다" in l for l in lines)
    assert nov.read_bytes() == before                             # 11월 목록은 건드리지 않음


def test_old_december_list_and_user_choice(tmp_path, monkeypatch):
    """12월 2일에 12월 목록에서 O로 바꿔 둔 11월 영수증도 빼고, '이미 씀'을 보고 다시 O로 바꾸면 그대로 씀"""
    results = tmp_path / "결과"
    results.mkdir()
    write_list(results / "영수증목록_2026-11.csv", [
        row("2026-12-02_090000.jpg", "O", "2026-11-20", "2026-12-02 09:00"),
        row("2026-12-03_090000.jpg", "O", "2026-11-21", "2026-12-03 09:00")])
    write_list(results / "영수증목록_2026-12.csv", [               # 예전 판으로 12월을 골랐을 때 남은 목록
        row("2026-12-02_090000.jpg", "O", "2026-12-02", "2026-12-02 09:00", note=ca.NOT_RECEIPT_ASK_NOTE, auto_use="X"),
        row("2026-12-03_090000.jpg", "O", "2026-12-03", "2026-12-03 09:00")])
    texts = {"2026-12-02_090000.jpg": "합계 4,500 카드", "2026-12-03_090000.jpg": "합계 8,800 카드",
             "2026-12-05_090000.jpg": "2026.12.05 주차 합계 5,000"}
    got, rows, _ = run(tmp_path, monkeypatch, texts)
    assert {n for n, r in got.items() if r.use} == {"2026-12-05_090000.jpg"}
    assert "사용" not in got["2026-12-02_090000.jpg"].edited
    assert [ca.review_status(rows[n]) for n in ("2026-12-02_090000.jpg", "2026-12-03_090000.jpg")] == ["✕ 뺌", "✕ 뺌"]

    # 영수증 확인 창에서 '이미 씀'을 보고 사용을 체크
    saved = ca.read_csv_dicts(ca.list_csv_path(results, DEC))
    for r in saved:
        if r["파일"] == "2026-12-02_090000.jpg":
            r["사용(O/X)"] = "O"
    ca.save_review_rows(ca.list_csv_path(results, DEC), saved)
    for _ in range(2):                                             # 다음 실행에도 그대로
        got, rows, _ = run(tmp_path, monkeypatch, texts)
        assert {n for n, r in got.items() if r.use} == {"2026-12-02_090000.jpg", "2026-12-05_090000.jpg"}
        assert "2026-11 목록에서도 쓰는 사진" in rows["2026-12-02_090000.jpg"]["확인 필요"]
        assert ca.review_status(rows["2026-12-02_090000.jpg"]) == "✎ 고침"
        assert not got["2026-12-03_090000.jpg"].use


def test_claimed_statement_does_not_take_sheets(tmp_path, monkeypatch):
    """11월에 쓴 하이패스 사용내역(날짜 못 읽음)이 12월에 찍은 인쇄물을 끌어가지 않음"""
    assert ca.toll_statement_info(STATEMENT) and ca.hipass_sheet_info(SHEET)
    results = tmp_path / "결과"
    results.mkdir()
    write_list(results / "영수증목록_2026-11.csv", [row("2026-12-02_100000.jpg", "O", "2026-11-22", "2026-12-02 10:00")])
    got, rows, _ = run(tmp_path, monkeypatch, {"2026-12-02_100000.jpg": STATEMENT, "2026-12-02_100100.jpg": SHEET})
    stmt, sheet = got["2026-12-02_100000.jpg"], got["2026-12-02_100100.jpg"]
    assert stmt.claimed == "2026-11" and not stmt.use and not stmt.bundle
    assert not sheet.use and not sheet.bundled_into
    assert ca.review_status(rows["2026-12-02_100100.jpg"]) == "✕ 뺌"


def test_approval_mail_not_claimed(tmp_path, monkeypatch):
    """숙박 승인 메일은 두 달 숙박에 함께 붙을 수 있어 다른 달에서 썼어도 빼지 않음"""
    results = tmp_path / "결과"
    results.mkdir()
    write_list(results / "영수증목록_2026-11.csv", [
        row("2026-12-01_080000.jpg", "X", "2026-12-01", "2026-12-01 08:00", host="2026-11-30_090000.jpg"),
        row("2026-11-30_090000.jpg", "O", "2026-11-30", "2026-11-30 09:00")])
    got, _, _ = run(tmp_path, monkeypatch, {"2026-12-01_080000.jpg": MAIL})
    assert ca.stay_approval_dates(MAIL, None) is not None
    assert got["2026-12-01_080000.jpg"].claimed == ""


def test_default_month_in_december(tmp_path):
    assert ca.default_target_month(tmp_path, date(2026, 12, 2)).prefix == "2026-11"      # 11월을 아직 안 넣음
    (tmp_path / "경비처리_2026-11.csv").write_text("x", encoding="utf-8")
    assert ca.default_target_month(tmp_path, date(2026, 12, 18)).prefix == "2026-12"     # 11월을 넣었으면 12월
    assert ca.default_target_month(None, date(2026, 12, 18)).prefix == "2026-11"
    (tmp_path / "경비처리_2026-10.csv").write_text("x", encoding="utf-8")
    assert ca.default_target_month(tmp_path, date(2026, 11, 12)).prefix == "2026-10"     # 12월이 아니면 늘 지난달
    assert ca.default_target_month(tmp_path, date(2027, 1, 5)).prefix == "2026-12"


def test_folder_log_shows_counts_and_newest(tmp_path):
    """폴더마다 찾은 사진 수와 가장 최근에 받은 사진을 실행 기록에(2026-12-18: 12월 사진을 못 찾음)"""
    import os
    from datetime import datetime
    src = tmp_path / "Concur_Expense"
    (src / "sub").mkdir(parents=True)
    for rel, when in [("IMG_5600.HEIC", datetime(2026, 11, 5, 9)), ("IMG_5721.HEIC", datetime(2026, 12, 2, 9)),
                      ("sub/IMG_5741.JPG", datetime(2026, 12, 15, 9))]:
        p = src / rel
        p.write_bytes(b"x")
        os.utime(p, (when.timestamp(), when.timestamp()))
    cfg = ca.default_settings()
    cfg["영수증_원본_폴더"] = str(src)
    lines = []
    found = ca.list_originals(cfg, DEC, {}, lines.append, early_days=20)
    assert [p.name for p, _ in found] == ["IMG_5721.HEIC", "IMG_5741.JPG"]
    assert any(f"영수증 폴더 {src}: 사진 파일 3장, 그중 2026-12-01부터 찍은 사진 2장" in l for l in lines)
    assert any("가장 최근에 받은 사진: IMG_5741.JPG(2026-12-15 09:00), IMG_5721.HEIC(2026-12-02 09:00)" in l for l in lines)
    assert ca.list_originals(cfg, DEC, {}) == found                 # 기록 없이도 그대로


def test_no_receipt_hint():
    from datetime import datetime
    old = ca.Receipt(original=Path("IMG_5723.HEIC"), ocr_file=Path("IMG_5723.HEIC"), taken=datetime(2026, 12, 3, 10, 5))
    text = ca.no_receipt_hint(DEC, [old])
    assert text.startswith("2026-12 영수증으로 쓸 사진을 찾지 못했습니다.")
    assert "2026-12-01부터 찍은 사진은 1장이고, 모두 다른 달 영수증이거나" in text
    assert "IMG_5723.HEIC (2026-12-03 10:05)" in text and "iCloud" in text
    assert "찍은 사진은 0장입니다." in ca.no_receipt_hint(DEC, [])


def test_run_job_tells_when_month_has_no_receipt(tmp_path, monkeypatch):
    src = tmp_path / "src"
    src.mkdir()
    (src / "2026-12-02_090000.jpg").write_bytes(b"x")              # 11월 영수증을 12월에 찍은 사진만 있음

    class FakeOcr:
        def __init__(self, work_dir):
            pass

        def read(self, path):
            return "2026.11.28 합계 2,000"

        def read_zoomed(self, path):
            return ""

    monkeypatch.setattr(ca, "WindowsOcr", FakeOcr)
    base = tmp_path / "app"
    base.mkdir()
    ca.save_settings(base / ca.SETTINGS_FILE_NAME, {"영수증_원본_폴더": str(src), "결과_자동_열기": False,
                                                    "영수증_보정_사용": False})

    class UI:
        def __init__(self):
            self.lines, self.events = [], []

        def log(self, line):
            self.lines.append(line)

        def info(self, title, msg):
            self.events.append(("info", title, msg))

        def review(self, path, wait=False):
            self.events.append(("review", Path(path).name, ""))

        def open(self, path):
            pass

    ui = UI()
    ca.run_job("ocr", "2026-12", ui, base)
    assert [e[:2] for e in ui.events] == [("info", "이 달 영수증 없음"), ("review", "영수증목록_2026-12.csv")]
    assert "2026-12-02_090000.jpg (2026-12-02 09:00)" in ui.events[0][2]
    assert any("2026-12 영수증으로 쓸 사진을 찾지 못했습니다." in l for l in ui.lines)
    assert any("사진 파일 1장, 그중 2026-12-01부터 찍은 사진 1장" in l for l in ui.lines)
