# -*- coding: utf-8 -*-
"""2026-12-02 사용자 화면(주차 매출전표):
1. 주차요금 6,500원 · 할인금액 5,000원 · 합계금액 1,500원인데 금액이 6,500원으로 들어감 → 할인을 뺀 합계금액
2. 영수증 위에 손으로 적은 'WO-숫자 8자리'(서비스 오더 번호)를 Concur Comment에 넣기
(가게 이름·번호는 모두 가짜)"""

import csv
from pathlib import Path

import concur_auto as ca

PARKING = """이용해 주셔서 감사합니다
WO-10203040
매출전표
주차장 명칭 :가나다주차장
사업자주소: 광주광역시 북구 가나로 1
등록번호:123-45-67891
발행일자:2026-11-13
입차일시:2026-11-13 11:53
정산일시:2026-11-13 13:57
주차시간:002:04
지불방법:신용카드
주차요금:6,500원
할인금액:5,000원
합계금액:1,500원
카드번호:1234-****-****-****
합계금액:1,500원"""


def analyze(text):
    return ca.analyze_receipt(Path("IMG_1.HEIC"), Path("IMG_1.HEIC"), text, ca.default_settings(), [], None)


def test_discount_subtracted_total():
    rec = analyze(PARKING)
    assert rec.total == 1500                                      # 예전: 6,500(가장 큰 금액)
    assert 6500 in rec.amounts and 5000 in rec.amounts            # 금액 후보에는 그대로 남음
    assert rec.category == "주차" and rec.main_date == "2026-11-13"


def test_total_rules():
    assert ca.pick_total("합계 6,500원 받은금액 10,000원 거스름돈 3,500원", [6500, 10000, 3500]) == 6500   # 현금 거스름돈
    assert ca.pick_total("주차요금 3,000원 할인금액 0원 합계 3,000원", [3000]) == 3000                   # 할인 0원
    assert ca.pick_total("공급가액 9,091 부가세 909 합계 10,000", [9091, 909, 10000]) == 10000            # 할인 없음
    assert ca.pick_total("다음 방문 10% 할인 합계 8,000원", [8000]) == 8000                              # 광고 글
    # 할인을 뺀 금액이 안 보이면 '결제금액' 글자 뒤 금액
    assert ca.pick_total("판매금액 12,000원 쿠폰할인 2,500원 결제금액 9,000원", [12000, 2500, 9000]) == 9000
    assert ca.pick_total("", []) == 0


def test_find_work_order_variants():
    assert ca.find_work_order(PARKING) == "WO-10203040"
    assert ca.find_work_order("wo- 1020 3040") == "WO-10203040"          # 손글씨: 소문자, 숫자 사이 띄어 읽음
    assert ca.find_work_order("W0-1O2O3O4O 매출전표") == "WO-10203040"   # O와 0을 바꿔 읽음
    assert ca.find_work_order("Wo~l0203040") == "WO-10203040"
    assert ca.find_work_order("WO-1020304 합계") == ""                    # 7자리
    assert ca.find_work_order("WO-102030401") == ""                       # 9자리
    assert ca.find_work_order("TWO 12345678") == ""
    assert ca.find_work_order("") == ""


def test_work_order_in_comment():
    cfg = ca.default_settings()
    rec = analyze(PARKING)
    assert rec.work_order == "WO-10203040"
    comment = ca.texts_for(rec, cfg)["Comment"]
    assert comment.endswith(" WO-10203040") and comment.startswith("Parking fee")
    rec.extra_comment = "WO-99999999 재방문"                              # 영수증 확인 창에서 직접 적으면 그것만
    assert ca.texts_for(rec, cfg)["Comment"].endswith(" WO-99999999 재방문")
    assert "10203040" not in ca.texts_for(rec, cfg)["Comment"]
    rec.extra_comment = "SO 123"
    assert ca.texts_for(rec, cfg)["Comment"].endswith(" WO-10203040 SO 123")
    cfg["Comment_WO_번호_넣기"] = False
    assert "WO-" not in ca.texts_for(rec, cfg)["Comment"]
    blank = analyze("주차요금 3,000원 2026-11-13")                         # 분류가 없어도 WO 번호만은 Comment로
    blank.category, blank.work_order = "", "WO-12345678"
    assert ca.texts_for(blank, ca.default_settings()) == {"Comment": "WO-12345678"}


def test_work_order_found_by_zoomed_read(tmp_path, monkeypatch):
    src = tmp_path / "src"
    src.mkdir()
    no_wo = PARKING.replace("WO-10203040\n", "/쇼60/名\n")              # 처음 읽기에서는 손글씨가 깨짐
    statement = "기간별 사용내역 하이패스 선불 (총 3건 / 총액 9,600원) 2026/11/03 10:14:21"
    texts = {"2026-11-13_135700.jpg": no_wo, "2026-11-14_100000.jpg": PARKING.replace("13", "14"),
             "2026-11-30_100000.jpg": statement}
    for name in texts:
        (src / name).write_bytes(b"x")
    calls = []

    class FakeOcr:
        def __init__(self, temp_dir):
            pass

        def read(self, path):
            return texts[path.name]

        def read_zoomed(self, path):
            calls.append(path.name)
            return no_wo.replace("/쇼60/名", "wo- 10203040") if path.name == "2026-11-13_135700.jpg" else ""

    monkeypatch.setattr(ca, "WindowsOcr", FakeOcr)
    cfg = ca.default_settings()
    cfg.update({"영수증_원본_폴더": str(src), "영수증_보정_사용": False})
    results = tmp_path / "결과"
    results.mkdir()
    lines = []
    recs = ca.build_receipts(cfg, ca.TargetMonth(2026, 11), [], results, tmp_path / "w", lines.append)
    by = {r.original.name: r for r in recs}
    assert by["2026-11-13_135700.jpg"].work_order == "WO-10203040"       # 크게 읽은 글자에서 찾음
    assert by["2026-11-13_135700.jpg"].total == 1500                     # 금액은 처음 읽은 그대로(할인 뺌)
    assert calls == ["2026-11-13_135700.jpg"]       # 이미 WO 번호가 보인 영수증·하이패스 사용내역은 다시 읽지 않음
    assert any("WO 번호를 찾은 이 달 영수증 2장" in l for l in lines)
    path = results / "list.csv"
    ca.save_receipt_list(recs, by, path)
    with open(path, encoding="utf-8-sig") as f:
        rows = {r["파일"]: r for r in csv.DictReader(f)}
    assert rows["2026-11-13_135700.jpg"]["WO 번호"] == "WO-10203040"
    assert not ca.review_row_edited(rows["2026-11-13_135700.jpg"])       # 자동으로 찾은 것은 '고침'이 아님


# ---------- 2026-12-02 두 번째 화면: 새 판에서도 6,500원(할인 줄 글자가 깨졌거나 띄어 읽힘) ----------

def test_discount_label_spaced_or_misread():
    spaced = "주 차 요 금 : 6,500원\n할 인 금 액 : 5,000원\n합 계 금 액 : 1,500원"
    assert ca.pick_total(spaced, [6500, 5000, 1500]) == 1500           # 글자 사이를 띄어 읽음
    assert ca.pick_total("주차요금:6,500원 활인금액:5,000원", [6500, 5000, 1500]) == 1500   # '할인'을 '활인'으로
    # '할인' 줄이 깨져도 합계금액 1,500 + (6,500 - 1,500 = 5,000)이 있으면 1,500
    assert ca.pick_total("주차요금:6,500원\n%#엽금액:5,000원\n합계금액:1,500원", [6500, 5000, 1500]) == 1500
    assert ca.pick_total("공급가액 9,091 부가세 909 합계 10,000", [9091, 909, 10000]) == 10000   # 그대로
    assert ca.pick_total("합계 6,500원 주차요금 6,500원 영수증번호 1,500", [6500, 1500]) == 6500     # 뺀 금액 근거 없음


def test_discount_found_in_zoomed_read(tmp_path, monkeypatch):
    """처음 읽은 글자에는 할인·합계 줄이 깨져 6,500만 보이고, 크게 읽은 글자(WO 번호 찾으며 읽음)에는 다 보임"""
    src = tmp_path / "src"
    src.mkdir()
    name = "2026-11-13_135700.jpg"
    (src / name).write_bytes(b"x")
    first = "\"결.4\"투누~주&수 매출전표\n주차장 명칭 :가나다주차장\n발행일자:2026-11-13\n주차요금:6,500원\n%#$금@:5,0O0원"

    class FakeOcr:
        def __init__(self, temp_dir):
            pass

        def read(self, path):
            return first

        def read_zoomed(self, path):
            return PARKING

    monkeypatch.setattr(ca, "WindowsOcr", FakeOcr)
    cfg = ca.default_settings()
    cfg.update({"영수증_원본_폴더": str(src), "영수증_보정_사용": False})
    results = tmp_path / "결과"
    results.mkdir()
    recs = ca.build_receipts(cfg, ca.TargetMonth(2026, 11), [], results, tmp_path / "w", lambda s="": None)
    rec = recs[0]
    assert rec.total == 1500 and rec.work_order == "WO-10203040"     # 예전: 6,500
    assert rec.main_date == "2026-11-13" and rec.category == "주차"


# ---------- 2026-12-02 세 번째 화면: 손글씨 WO 번호가 하나도 안 들어감(한국어 인식이 영어·숫자 손글씨를 못 읽음) ----------

def test_work_order_loose_forms():
    assert ca.find_work_order("가나의원 W0-l02O3O4O\n카드승인전표 인터넷 재발급용") == "WO-10203040"
    assert ca.find_work_order("써0-10203040\n카드승인전표") == "WO-10203040"          # W를 한글로 읽음
    assert ca.find_work_order("VV0 - 1020 3040\n매출전표") == "WO-10203040"
    assert ca.find_work_order("wo-1020304/\n매출전표") == "WO-10203041"              # 손글씨 1을 /로 읽음
    assert ca.find_work_order("매출전표\n승인번호: 00006728") == ""                   # 승인번호(붙임표 없음)
    assert ca.find_work_order("발행 -20261119\n합계 1,500") == ""                     # 날짜
    lines = "\n".join(["매출전표", "주차장", "a", "b", "c", "d", "번호 X-10203040"])
    assert ca.find_work_order(lines) == ""                                          # 맨 위가 아닌 줄의 느슨한 모양은 안 봄


def _wo_build(tmp_path, monkeypatch, english, has_english=True):
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    name = "2026-11-19_141621.jpg"
    (src / name).write_bytes(b"x")
    no_wo = PARKING.replace("WO-10203040\n", "/쇼60/名\n").replace("13", "19")
    reads = []

    class FakeOcr:
        def __init__(self, temp_dir):
            self.has_english = has_english

        def read(self, path):
            return no_wo

        def read_zoomed(self, path):
            reads.append("zoom")
            return no_wo

        def read_english(self, path, zoom=False):
            reads.append("en-zoom" if zoom else "en")
            return english.get(zoom, "")

    monkeypatch.setattr(ca, "WindowsOcr", FakeOcr)
    cfg = ca.default_settings()
    cfg.update({"영수증_원본_폴더": str(src), "영수증_보정_사용": False})
    results = tmp_path / "결과"
    results.mkdir(exist_ok=True)
    lines = []
    recs = ca.build_receipts(cfg, ca.TargetMonth(2026, 11), [], results, tmp_path / "w", lines.append)
    return recs[0], reads, lines, cfg


def test_work_order_read_by_english_ocr(tmp_path, monkeypatch):
    english = {False: "Ohl*X ^ KI 2 % .. 1,500", True: "Wo - 10203040\nI'll <ÄÄ 1,500"}
    rec, reads, lines, cfg = _wo_build(tmp_path, monkeypatch, english)
    assert rec.work_order == "WO-10203040"                       # 예전: 한국어 인식만 해서 못 찾음
    assert reads == ["zoom", "en", "en-zoom"]                    # 크게 → 영어 → 영어 크게
    assert ca.texts_for(rec, cfg)["Comment"].endswith(" WO-10203040")
    assert any("영어 글자 인식으로 찾은 것 1장" in l for l in lines)
    rec2, reads2, _, _ = _wo_build(tmp_path, monkeypatch, english)   # 두 번째 실행은 기억해 둔 글자를 씀
    assert rec2.work_order == "WO-10203040" and reads2 == []


def test_no_english_ocr_is_reported(tmp_path, monkeypatch):
    rec, reads, lines, _ = _wo_build(tmp_path, monkeypatch, {True: "WO-10203040"}, has_english=False)
    assert rec.work_order == "" and "en" not in reads
    assert any("영어 글자 인식(OCR)이 이 PC에 없어" in l for l in lines)



# ---------- 2026-12-03: 마일리지·톨게이트 Business Purpose·Comment에 그 달 붙이기(Car mileage (Nov), Toll (Nov)) ----------

def test_month_added_to_mileage_and_toll_texts():
    cfg = ca.default_settings()
    mileage = ca.Receipt(original=Path("m.jpg"), ocr_file=Path("m.jpg"), category="마일리지", dates=["2026-11-30"],
                         new_kind="마일리지")
    assert ca.texts_for(mileage, cfg) == {"Comment": "Car mileage (Nov)", "Business Purpose": "Car mileage (Nov)"}
    toll = ca.Receipt(original=Path("t.jpg"), ocr_file=Path("t.jpg"), category="톨게이트", dates=["2026-11-28"],
                      new_kind="톨게이트", work_order="WO-10203040")
    # 톨게이트 Comment 기본값은 'Toll'(2026-12-03 사용자: 다른 내용 필요 없음) — 한 달 모은 경비라 WO 번호도 안 넣음
    assert ca.texts_for(toll, cfg) == {"Comment": "Toll (Nov)", "Business Purpose": "Toll (Nov)"}
    toll.extra_comment = "직접 적은 글"                                       # 영수증 확인 창에서 직접 적은 글은 넣음
    assert ca.texts_for(toll, cfg)["Comment"] == "Toll (Nov) 직접 적은 글"
    parking = analyze(PARKING)                                              # 주차 등 다른 항목은 그대로
    assert "(Nov)" not in ca.texts_for(parking, cfg)["Comment"]
    cfg["입력_문구"]["마일리지"] = {"Comment": "Car mileage (Nov)", "Business Purpose": "Car mileage (Nov)"}
    assert ca.texts_for(mileage, cfg)["Comment"] == "Car mileage (Nov)"     # 이미 달이 있으면 두 번 붙이지 않음
    cfg["달_붙일_항목"] = []                                                 # 끄기
    cfg["입력_문구"]["마일리지"] = {"Comment": "Car mileage", "Business Purpose": "Car mileage"}
    assert ca.texts_for(mileage, cfg)["Business Purpose"] == "Car mileage"



def test_old_toll_comment_upgraded_once(tmp_path):
    """예전 기본 문구('Toll fee for service in hospital') 그대로인 톨게이트 항목만 'Toll'로(판 9). 사용자가 바꾼 문구는 그대로"""
    settings, table = tmp_path / ca.SETTINGS_FILE_NAME, tmp_path / ca.CATEGORY_FILE_NAME
    cfg = ca.default_settings()
    cfg["_기본_찾을_글자_판"] = 8
    ca.save_settings(settings, cfg)
    ca.save_category_rows(table, [["톨게이트", "통행료", "Toll fee for service in hospital", "Toll", "Parking & Toll", ""],
                                  ["주차", "주차", "Parking fee for service in hospital", "Parking", "Parking & Toll", ""]])
    lines = []
    ca.upgrade_category_table(table, settings, lines.append)
    by = {r[ca.C_NAME]: r for r in ca.load_category_rows(table, ca.default_settings())}
    assert by["톨게이트"][ca.C_COMMENT] == "Toll" and by["주차"][ca.C_COMMENT] == "Parking fee for service in hospital"
    assert any("톨게이트 Comment 'Toll'" in l for l in lines)
    rows = ca.load_category_rows(table, ca.default_settings())             # 사용자가 다시 바꾸면 그대로(한 번만)
    rows[0][ca.C_COMMENT] = "Toll fee for service in hospital"
    ca.save_category_rows(table, rows)
    ca.upgrade_category_table(table, settings)
    assert ca.load_category_rows(table, ca.default_settings())[0][ca.C_COMMENT] == "Toll fee for service in hospital"

    cfg["_기본_찾을_글자_판"] = 8                                          # 직접 고친 문구는 바꾸지 않음
    ca.save_settings(settings, cfg)
    ca.save_category_rows(table, [["톨게이트", "통행료", "Highway toll", "Toll", "Parking & Toll", ""]])
    ca.upgrade_category_table(table, settings)
    assert ca.load_category_rows(table, ca.default_settings())[0][ca.C_COMMENT] == "Highway toll"
