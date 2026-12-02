# -*- coding: utf-8 -*-
"""2026-12-02 사용자 화면(영수증 확인 창 두 장):
1. 하이패스 영수증 인쇄물 사진이 옆으로 누워 있어 아무것도 못 읽음(휴대폰을 책상 위에 눕혀 찍으면 휴대폰이 방향을 잘못 알아
   사진이 옆으로 저장됨, Windows OCR은 누운 글자를 못 읽음) → 돌려서 읽어 보고, Concur에도 미리보기에도 바로 세워 보여 줌
2. 멀리서 찍은 하이패스 '기간별 사용내역'은 글자가 작아 깨져 영수증 글자도 못 찾아 크게 다시 읽지 않았음
   → 글자를 꽤 읽은 사진은 영수증 글자가 없어도 크게 다시 읽음
(글자는 모두 가짜)"""

import csv
from pathlib import Path

import pytest

import concur_auto as ca

GARBAGE_SHORT = "I l |"                            # 누운 글자를 읽은 것(짧은 엉터리 글자)
PARKING = """주차영수증
주 차 장 명 : 가나주차장
입 차 시 간 : 2026-11-05 16:36:31
주 차 요 금 : 3,000원"""
# 멀리서 찍은 사용내역: 표 글자를 읽긴 했지만 다 깨짐(영수증 글자 없음, 30자 넘음)
GARBLED_TABLE = "기깐벌 사뵹내역 l1 2O2b/11/0З 1Ч:5З 선볼 12З4-5б**** 우깡 3,2OO 끄 l2 ㄱㅣ 깐 벌"
STATEMENT = """기간별 사용내역
카드구분 선불 하이패스
조회 기간 2026년 11월 01일 ~ 2026년 11월 30일
(총 17건 / 총액 65,600원)
2026/11/03 10:14:21 광주 목포 3,200
2026/11/28 06:36:02 광주 순천 1,200"""


def _photo(path, color="white", size=(40, 20)):
    from PIL import Image
    Image.new("RGB", size, color).save(path)


def run(tmp_path, monkeypatch, files, reads, zoomed=None, colors=None):
    """files: 파일 이름 목록, reads: 읽을 사진 이름 → 글자('turn90_…' 같은 돌린 사본 이름도), zoomed: 크게 읽기"""
    pytest.importorskip("cv2")
    pytest.importorskip("PIL")
    src = tmp_path / "src"
    src.mkdir()
    for name in files:
        _photo(src / name, (colors or {}).get(name, "white"))
    seen, zoom_seen = [], []

    class FakeOcr:
        def __init__(self, temp_dir):
            pass

        def read(self, path):
            seen.append(path.name)
            return reads.get(path.name, "")

        def read_zoomed(self, path):
            zoom_seen.append(path.name)
            return (zoomed or {}).get(path.name, "")

    monkeypatch.setattr(ca, "WindowsOcr", FakeOcr)
    cfg = ca.default_settings()
    cfg.update({"영수증_원본_폴더": str(src), "보정본_폴더": str(src / "p"), "영수증_보정_사용": False})
    results = tmp_path / "결과"
    results.mkdir(exist_ok=True)
    lines = []
    log = ca.Log(tmp_path / "log", sink=lines.append)
    tm = ca.TargetMonth(2026, 11)
    recs = ca.build_receipts(cfg, tm, ca.DEFAULT_HOSPITALS, results, tmp_path / "w", log)
    auto = {r.original.name: r for r in recs}
    ca.save_receipt_list(recs, auto, results / "list.csv")
    return auto, seen, zoom_seen, lines, results / "list.csv"


def test_sideways_photo_is_turned_and_read(tmp_path, monkeypatch):
    name = "2026-11-30_100000.jpg"
    reads = {name: GARBAGE_SHORT, f"turn90_{Path(name).stem}.jpg": PARKING,
             f"turn270_{Path(name).stem}.jpg": "ㅣ ㅣ 0ㅇ"}
    by, seen, zoom_seen, lines, list_csv = run(tmp_path, monkeypatch, [name], reads)
    rec = by[name]
    assert rec.turn == 90                                         # 예전: 돌려 읽지 않아 '영수증 글자를 못 읽음'
    assert rec.category == "주차" and rec.total == 3000 and rec.main_date == "2026-11-05" and rec.use
    assert f"turn180_{Path(name).stem}.jpg" not in seen            # 옆으로 돌려 읽혔으면 거꾸로는 안 봄
    assert ca.PHOTO_TURNS[str(rec.original)] == 90                 # Concur에 올릴 때 바로 세움
    assert any("옆으로(거꾸로) 찍힌 사진 1장을 돌려서 읽었습니다" in l for l in lines)
    assert not list((tmp_path / "w").glob("turn*"))               # 돌린 사본은 지움
    with open(list_csv, encoding="utf-8-sig") as f:
        row = next(csv.DictReader(f))
    assert row["사진 회전"] == "90"                                # 영수증 확인 창 미리보기도 바로 세움

    # 두 번째 실행은 기억해 둔 결과를 씀(다시 돌려 읽지 않음)
    seen.clear()
    cfg = ca.default_settings()
    cfg.update({"영수증_원본_폴더": str(tmp_path / "src"), "보정본_폴더": str(tmp_path / "p"), "영수증_보정_사용": False})
    again = ca.build_receipts(cfg, ca.TargetMonth(2026, 11), ca.DEFAULT_HOSPITALS, tmp_path / "결과", tmp_path / "w",
                              ca.Log(tmp_path / "log2", sink=lambda s: None))
    assert seen == [] and again[0].turn == 90


def test_upright_tiny_table_is_read_bigger(tmp_path, monkeypatch):
    name = "2026-12-02_090000.jpg"
    by, seen, zoom_seen, lines, _ = run(tmp_path, monkeypatch, [name], {name: GARBLED_TABLE}, {name: STATEMENT})
    rec = by[name]
    assert zoom_seen == [name]                                     # 예전: 영수증 글자가 없어 크게 읽지 않았음
    assert rec.turn == 0                                           # 돌려 읽어도 나아지지 않으면 그대로
    assert rec.category == "톨게이트" and rec.total == 65600 and rec.main_date.startswith("2026-11")


def test_turned_photo_read_bigger_from_turned_copy(tmp_path, monkeypatch):
    """옆으로 누운 하이패스 영수증 인쇄물: 돌려 읽어도 날짜를 못 읽으면 바로 세운 사본을 크게 읽음"""
    name = "2026-12-02_090100.jpg"
    stem = Path(name).stem
    sheet = "영수증 하이패스 통행료 3,200원(카드) 영수증 하이패스 통행료 1,200원(카드)"
    reads = {name: "", f"turn90_{stem}.jpg": "", f"turn270_{stem}.jpg": sheet}
    zoomed = {f"turn270_{stem}.jpg": sheet + " 2026/11/03 10:14:21 총 2건/4400원"}
    by, seen, zoom_seen, lines, _ = run(tmp_path, monkeypatch, [name], reads, zoomed)
    rec = by[name]
    assert rec.turn == 270 and zoom_seen == [f"turn270_{stem}.jpg"]
    assert rec.category == "톨게이트" and rec.main_date == "2026-11-03"


def test_scenery_photo_is_not_turned(tmp_path, monkeypatch):
    name = "2026-11-10_120000.jpg"
    by, seen, zoom_seen, lines, _ = run(tmp_path, monkeypatch, [name], {name: "풍경"},
                                        colors={name: (40, 120, 40)})
    assert seen == [name] and zoom_seen == []                      # 흰 종이도 글자도 없으면 돌려 읽지 않음
    assert by[name].turn == 0 and str(by[name].original) not in ca.PHOTO_TURNS


def test_turn_helpers(tmp_path):
    pytest.importorskip("cv2")
    pytest.importorskip("PIL")
    from PIL import Image
    path = tmp_path / "wide.jpg"
    img = Image.new("RGB", (40, 20), "white")
    img.paste((0, 0, 0), (0, 0, 10, 20))                           # 왼쪽 끝이 검정
    img.save(path)
    copy = ca.rotated_copy(path, 90, tmp_path / "w")
    with Image.open(copy) as turned:
        assert turned.size == (20, 40)                             # 시계 방향으로 90도
        assert turned.getpixel((10, 2))[0] < 80 and turned.getpixel((10, 37))[0] > 180   # 왼쪽이 위로
    assert ca.looks_like_paper(path) is True
    green = tmp_path / "green.jpg"
    Image.new("RGB", (40, 20), (40, 120, 40)).save(green)
    assert ca.looks_like_paper(green) is False
    assert ca.load_preview_image(path, 100, 100, 90).size == (20, 40)
    assert ca.load_preview_image(path, 100, 100).size == (40, 20)
    assert ca.row_turn({"사진 회전": "90"}) == 90 and ca.row_turn({"사진 회전": ""}) == 0 and ca.row_turn({}) == 0


def test_upload_copy_is_turned_upright(tmp_path):
    pytest.importorskip("cv2")
    pytest.importorskip("PIL")
    from PIL import Image
    path = tmp_path / "IMG_1.jpg"
    Image.new("RGB", (40, 20), "white").save(path)
    cfg = ca.default_settings()
    assert ca.prepare_upload_path(path, cfg, tmp_path / "w") == path   # 돌릴 필요 없으면 원본 그대로
    ca.PHOTO_TURNS[str(path)] = 90
    try:
        out = ca.prepare_upload_path(path, cfg, tmp_path / "w", "12021000")
        assert out.name == "IMG_1_12021000_업로드용.jpg"
        with Image.open(out) as im:
            assert im.size == (20, 40)
    finally:
        ca.PHOTO_TURNS.pop(str(path), None)
