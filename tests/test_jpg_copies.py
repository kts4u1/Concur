# -*- coding: utf-8 -*-
"""2026-12-03 사용자: 인터넷이 느려 사진이 안 붙었을 때 직접 첨부하려 해도 영수증 폴더의 사진이 HEIC라 Concur가 못 불러옴
→ ①·② 때 그 달에 쓰는 HEIC 사진의 JPG 사본을 '문서\\Concur 경비 자동 입력\\JPG 사본\\YYYY-MM'에 만들어 둠(원본은 그대로)."""

import os
from pathlib import Path

import pytest

import concur_auto as ca


def heic(path, size=(60, 40), color=(200, 200, 200)):
    from PIL import Image
    pillow_heif = pytest.importorskip("pillow_heif")
    pillow_heif.from_pillow(Image.new("RGB", size, color)).save(str(path))
    os.utime(path, (1_790_000_000, 1_790_000_000))
    return path


def rec(path, use=True, bundled=""):
    return ca.Receipt(original=path, ocr_file=path, use=use, bundled_into=bundled)


def test_heic_photos_get_jpg_copies(tmp_path):
    pytest.importorskip("cv2")
    from PIL import Image
    src = tmp_path / "src"
    src.mkdir()
    used = heic(src / "IMG_5701.HEIC")
    sheet = heic(src / "IMG_5702.HEIC")                     # 사용내역에 함께 붙는 사진
    skipped = heic(src / "IMG_5703.HEIC")                   # 다른 달 영수증(안 씀)
    jpg = src / "IMG_5704.jpg"
    Image.new("RGB", (60, 40), "white").save(jpg)           # JPG는 그대로 고를 수 있어 사본을 안 만듦
    out = tmp_path / "JPG 사본" / "2026-11"
    recs = [rec(used), rec(sheet, use=False, bundled="IMG_5701.HEIC"), rec(skipped, use=False), rec(jpg)]
    lines = []
    assert ca.export_jpg_copies(recs, ca.default_settings(), out, lines.append) == 2
    assert sorted(p.name for p in out.iterdir()) == ["IMG_5701.jpg", "IMG_5702.jpg"]
    with Image.open(out / "IMG_5701.jpg") as im:
        assert im.format == "JPEG" and im.size == (60, 40)
    assert int((out / "IMG_5701.jpg").stat().st_mtime) == 1_790_000_000      # 원본 날짜 그대로(파일 창에서 날짜순)
    assert used.exists() and used.suffix == ".HEIC"                           # 원본은 그대로
    assert any("JPG 사본 2장" in l for l in lines)
    assert ca.export_jpg_copies(recs, ca.default_settings(), out) == 0        # 다음 실행은 다시 안 만듦


def test_turned_photo_copy_is_upright_and_switch_off(tmp_path):
    pytest.importorskip("cv2")
    from PIL import Image
    path = tmp_path / "IMG_5705.jpg"
    Image.new("RGB", (60, 40), "white").save(path)
    out = tmp_path / "out"
    ca.PHOTO_TURNS[str(path)] = 90                                            # 옆으로 찍힌 사진은 바로 세운 사본
    try:
        assert ca.export_jpg_copies([rec(path)], ca.default_settings(), out) == 1
        with Image.open(out / "IMG_5705.jpg") as im:
            assert im.size == (40, 60)
    finally:
        ca.PHOTO_TURNS.pop(str(path), None)
    cfg = ca.default_settings()
    cfg["JPG_사본_만들기"] = False
    assert ca.export_jpg_copies([rec(heic(tmp_path / "IMG_5706.HEIC"))], cfg, tmp_path / "off") == 0
    assert not (tmp_path / "off").exists()


def test_jpg_copy_folder_name():
    assert ca.jpg_copy_dir(Path("/data"), ca.TargetMonth(2026, 11)) == Path("/data/JPG 사본/2026-11")


# ---------- 영수증 확인 창 [사진 크게 보기]: HEIC는 Windows 사진 앱이 못 여는 PC가 많아 JPG로 엶 ----------

def _review(tmp_path, photo, turn=""):
    from types import SimpleNamespace
    fake = SimpleNamespace(rows=[{"파일": photo.name, "사진 회전": turn}], current=0)
    fake.photo_path = lambda row: photo
    fake.jpg_folder = lambda: tmp_path / "JPG 사본" / "2026-11"
    return fake


def test_view_large_opens_jpg_copy(tmp_path, monkeypatch):
    pytest.importorskip("cv2")
    opened = []
    monkeypatch.setattr(ca, "open_path", lambda p: opened.append(Path(p)))
    photo = heic(tmp_path / "IMG_5701.HEIC")
    copy_dir = tmp_path / "JPG 사본" / "2026-11"
    ca.export_jpg_copies([rec(photo)], ca.default_settings(), copy_dir)
    ca.ReceiptReview.open_photo(_review(tmp_path, photo))
    assert opened == [copy_dir / "IMG_5701.jpg"]                              # 예전: HEIC 원본을 열어 안 보였음

    other = heic(tmp_path / "IMG_5702.HEIC")                                  # 사본이 없는 사진(안 쓰는 사진 등)
    ca.ReceiptReview.open_photo(_review(tmp_path, other))
    assert opened[-1].suffix == ".jpg" and opened[-1].name == "IMG_5702.jpg" and opened[-1].exists()

    from PIL import Image
    jpg = tmp_path / "IMG_5703.jpg"
    Image.new("RGB", (60, 40), "white").save(jpg)
    ca.ReceiptReview.open_photo(_review(tmp_path, jpg))                       # JPG는 그대로
    assert opened[-1] == jpg
    ca.ReceiptReview.open_photo(_review(tmp_path, jpg, turn="90"))            # 옆으로 찍힌 JPG는 바로 세운 사본
    with Image.open(opened[-1]) as im:
        assert opened[-1] != jpg and im.size == (40, 60)
