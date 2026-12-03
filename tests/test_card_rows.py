# -*- coding: utf-8 -*-
"""2026-12-02 사용자 화면(11월 리포트 Expenses (12)):
1. Payment Type이 IBIP(법인카드)인 카드 경비가 리포트에 있는데, 들어가서 입력·사진을 넣지 않고 같은 날짜·금액의 새 경비
   (Out of Pocket)를 만들어 겹쳤음 → 새로 만들기 전에 리포트의 카드 경비 줄(영수증이 아직 없는 줄)을 열어 채우고 사진을 붙임
2. 영수증이 없는 'Other USD 22.00'(ONLINE PAYMENTS BY STRIPE) 카드 경비 → Business Purpose 'Other', 아래로 내려
   Personal Expense 체크 후 저장(사용자 설명)
3. 저장이 안 되는 경비에 머물면 뒤 경비를 하나도 못 넣음 → '4 of 12' 오른쪽 화살표로 저장하지 않고 다음 경비로
(가게 이름·금액은 화면 모양만 따른 가짜)"""

import json
import os
from pathlib import Path

import pytest

import concur_auto as ca

PAGE = """<!doctype html><meta charset="utf-8">
<div id="report"><h1>Monthly Expense for Nov</h1>
  <div class="sapcnqr-toolbar__toolbar"><button id="addbtn">Add Expense</button>
    <button onclick="editSel()">Edit</button></div>
  <div class="entries-list" id="list"></div></div>
<div id="form" style="display:none">
  <div><span id="prog"></span> <button aria-label="Next" onclick="nextArrow()">&gt;</button></div>
  <button onclick="save()">Save Expense</button> <button onclick="nextExpense()">Next Expense</button>
  <p>Expense Type *</p><span name="expenseType" id="type" onclick="openList('type', this)"></span>
  <label for="transactionDate-date-input-field-input">Transaction Date</label>
  <input id="transactionDate-date-input-field-input">
  <label for="businessPurpose">Business Purpose</label><input id="businessPurpose" oninput="dirty = true">
  <p>City *</p><span id="location" onclick="openList('city', this)"></span>
  <label for="transactionAmount">Amount</label><input id="transactionAmount">
  <p>LCRT *</p><div id="custom32"><span class="sapcnqr-select-field__input" onclick="openList('lcrt', this)">NA</span></div>
  <p>Receipt Status *</p><span name="receiptType" onclick="openList('receipt', this)">No Receipt</span>
  <label><input type="checkbox" id="personal"> Personal Expense (do not reimburse)</label>
  <label for="comment">Comment</label><textarea id="comment"></textarea>
  <div id="pane"><p id="drop">Upload or drag-and-drop your receipts here.</p>
    <button id="upload-receipt-button" onclick="document.getElementById('f').click()">Upload New Receipt</button></div>
  <div id="viewer" style="display:none"><span id="vname"></span> <button>Remove</button></div>
  <input type="file" id="f" style="display:none" onchange="attached(this)">
</div>
<div id="verr" role="dialog" style="display:none"><h3>Error</h3>
  <p>Before you can continue, you must provide valid information for:</p><ul><li>Attendees</li></ul>
  <button onclick="show('verr', 0)">Close</button></div>
<div id="leave" role="dialog" style="display:none"><p>You have unsaved changes.</p>
  <button onclick="show('leave', 0); load(editing + 1)">Leave</button> <button onclick="show('leave', 0)">Stay</button></div>
<div id="pop" style="display:none"><div id="items"></div></div>
<script>
window.expenses = EXPENSES; window.steps = []; let editing = null, dirty = false, pending = [];
const NEED_ATTENDEES = ATTENDEES;
const PIX = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7';
const lists = {city: ['Gwangju (ex Kwangju), KOREA, REPUBLIC OF', 'Seoul, KOREA, REPUBLIC OF', 'Sunnyvale, California'],
               lcrt: ['NA'], receipt: ['No Receipt', 'Receipt'], type: ['Other', 'Parking & Toll']};
let target = null;
const $ = id => document.getElementById(id);
const show = (id, on) => { $(id).style.display = on ? 'block' : 'none'; };
function openList(w, el) { target = el; show('pop', 1); $('items').innerHTML =
  lists[w].map(t => '<div class="sapcnqr-listbox-item__wrapper" onclick="pick(this)">' + t + '</div>').join(''); }
function pick(el) { target.textContent = el.textContent; show('pop', 0); }
function drawRows() { $('list').innerHTML = expenses.map((e, i) => '<div role="row"><input type="checkbox" data-i="' + i +
  '"><span>' + e.date + '</span><span>' + e.type + '</span><span>' + e.vendor + '</span><span>' + e.pay + '</span>' +
  (e.uploads.length ? '<img src="' + PIX + '" width="40" height="40">' : '') +
  '<span>' + e.cur + ' ' + e.amountText + '</span></div>').join(''); }
function load(i) { editing = i; dirty = false; pending = []; const e = expenses[i];
  $('prog').textContent = (i + 1) + ' of ' + expenses.length; $('type').textContent = e.type;
  $('transactionDate-date-input-field-input').value = e.date; $('transactionAmount').value = e.amountField;
  $('businessPurpose').value = e.purpose || ''; $('location').textContent = e.city || 'Sunnyvale, California';
  $('personal').checked = !!e.personal; $('comment').value = e.comment || '';
  document.querySelector('[name=receiptType]').textContent = e.receipt || 'No Receipt';
  show('pane', !e.uploads.length); show('viewer', !!e.uploads.length); }
function editSel() { const cb = document.querySelector('#list input:checked'); if (!cb) return;
  steps.push('edit ' + cb.dataset.i); show('report', 0); show('form', 1); load(+cb.dataset.i); }
function attached(inp) { if (window.flaky) { window.flaky--; inp.value = ''; return; }   // 인터넷이 버벅여 사진이 안 올라감
  Array.from(inp.files).forEach(f => pending.push(f.name)); inp.value = '';
  show('pane', 0); show('viewer', 1); $('vname').textContent = pending[0]; }
function store() { const e = expenses[editing]; e.purpose = $('businessPurpose').value; e.comment = $('comment').value;
  e.type = $('type').textContent;
  e.personal = $('personal').checked; e.city = $('location').textContent;
  e.receipt = document.querySelector('[name=receiptType]').textContent; e.uploads = e.uploads.concat(pending); }
function save() { store(); steps.push('save ' + editing); show('form', 0); show('report', 1); drawRows(); }
function nextExpense() { if (NEED_ATTENDEES) { steps.push('invalid ' + editing); show('verr', 1); return; }
  store(); steps.push('next ' + editing); load(editing + 1); }
function nextArrow() { if (dirty) { show('leave', 1); return; } steps.push('arrow ' + editing); load(editing + 1); }
drawRows();
</script>
<style>span[name], #location, .sapcnqr-select-field__input { display:inline-block; min-width:220px; min-height:18px; border:1px solid #999 }</style>"""


def card(date, amount, vendor, pay="IBIP", type_="Parking & Toll", cur="KRW", uploads=(), field=None):
    return {"date": date, "type": type_, "vendor": vendor, "pay": pay, "cur": cur, "amountText": amount,
            "amountField": field or amount, "uploads": list(uploads)}


EXPENSES = [
    card("11/04/2026", "3,100", "WON GWANG DAE HAK GYO BYUNG WON"),
    card("11/03/2026", "6,000", "Mokpo, KOREA, REPUBLIC OF", pay="Out of Pocket", uploads=["IMG_9001_업로드용.jpg"]),
    card("11/03/2026", "6,000", "K C P - GA NA PA KING"),
    card("11/16/2026", "22.00", "ONLINE PAYMENTS BY STRIPE", type_="Other", cur="USD"),
    card("11/19/2026", "1,500", "GA NA DA PARKING"),
]


@pytest.fixture
def browser():
    sync_api = pytest.importorskip("playwright.sync_api")
    exe = os.environ.get("PW_CHROMIUM") or "/opt/pw-browsers/chromium"
    with sync_api.sync_playwright() as p:
        b = p.chromium.launch(executable_path=exe if Path(exe).exists() else None)
        yield b
        b.close()


def open_page(browser, expenses=EXPENSES, attendees=False):
    pg = browser.new_page()
    pg.set_default_timeout(3000)
    html = PAGE.replace("EXPENSES", json.dumps(expenses, ensure_ascii=False)).replace(
        "ATTENDEES", "true" if attendees else "false")
    pg.set_content(html)
    return pg


def make_bot(page, cfg=None):
    bot = ca.ConcurBot(cfg or ca.default_settings(), lambda s="": None)
    bot.page, bot.timeout_ms, bot.upload_wait_s, bot.upload_done_s = page, 3000, 3, 3
    bot.report_url, bot.report_name = "", ""
    bot.screenshot = lambda name: None
    return bot


def photo(tmp_path, name):
    from PIL import Image
    f = tmp_path / name
    Image.new("RGB", (300, 400), (240, 240, 240)).save(f, quality=90)
    return f


def test_receipts_go_into_card_rows_not_new_expenses(browser, tmp_path):
    pytest.importorskip("cv2")
    page = open_page(browser)
    a, b = photo(tmp_path, "IMG_5701.jpg"), photo(tmp_path, "IMG_5702.jpg")
    ra = ca.Receipt(original=a, ocr_file=a, total=3100, dates=["2026-11-04"], category="주차",
                    hospital_en="Wonkwang University Hospital")
    rb = ca.Receipt(original=b, ocr_file=b, total=6000, dates=["2026-11-03"], category="주차")
    bot = make_bot(page)
    rows = bot.fill_card_rows([ra, rb], set(), tmp_path / "w", start_no=8)
    exp = page.evaluate("expenses")
    assert exp[0]["uploads"] == ["IMG_5701.jpg"] and exp[0]["purpose"] == "Parking"        # 카드 경비에 들어가 채움
    assert exp[0]["comment"] == "Parking fee for service in Wonkwang University Hospital"
    assert exp[0]["receipt"] == "Receipt" and exp[0]["city"].startswith("Gwangju")
    assert exp[2]["uploads"] == ["IMG_5702.jpg"] and exp[2]["purpose"] == "Parking"        # 같은 날짜·금액이면 카드 줄
    assert exp[1]["uploads"] == ["IMG_9001_업로드용.jpg"] and "purpose" not in exp[1]      # 직접 만든 줄은 열지 않음
    assert exp[3]["personal"] is True and exp[3]["purpose"] == "Other"                    # 영수증 없는 Other → 개인 경비
    assert not exp[4]["uploads"] and not exp[4].get("purpose")                            # 맞는 영수증 없는 카드 경비는 그대로
    assert ra.used_for and rb.used_for
    assert [r["영수증"] for r in rows] == ["IMG_5701.jpg", "IMG_5702.jpg", ""]
    assert rows[0]["순번"] == 8 and any("개인 경비로 표시" in r["확인 필요"] for r in rows)
    assert page.evaluate("steps") == ["edit 0", "save 0", "edit 2", "save 2", "edit 3", "save 3"]


def test_already_visited_rows_are_skipped(browser, tmp_path):
    page = open_page(browser)
    bot = make_bot(page)
    rows = bot.fill_card_rows([], {("2026-11-16", 22)}, tmp_path / "w")   # ②에서 이미 연 Other 경비
    assert rows == [] and page.evaluate("steps") == []


def test_personal_rule_in_fill_expense_and_off_switch(browser, tmp_path):
    page = open_page(browser)
    page.evaluate("show('report', 0); show('form', 1); load(3)")             # Other USD 22.00
    bot = make_bot(page)
    checks = []
    bot.fill_expense(None, None, checks)
    assert page.evaluate("document.getElementById('businessPurpose').value") == "Other"
    assert page.evaluate("document.getElementById('personal').checked") is True
    assert any("개인 경비로 표시(영수증 없는 Other 카드 경비" in c for c in checks)

    page.evaluate("load(4)")                                                 # Parking & Toll은 개인 경비가 아님
    checks = []
    bot.fill_expense(None, None, checks)
    assert page.evaluate("document.getElementById('personal').checked") is False
    assert page.evaluate("document.getElementById('businessPurpose').value") == ""

    cfg = ca.default_settings()
    cfg["개인_경비_유형"] = []                                               # 끄기
    page.evaluate("load(3)")
    make_bot(page, cfg).fill_expense(None, None, [])
    assert page.evaluate("document.getElementById('personal').checked") is False


def test_unsavable_expense_skipped_to_next(browser):
    page = open_page(browser, attendees=True)
    page.evaluate("show('report', 0); show('form', 1); load(0); dirty = true")
    bot = make_bot(page)
    checks = []
    bot.go_next(1, 5, checks)                         # 저장하려니 'Attendees'를 넣으라는 창 → 고칠 수 없는 칸
    assert page.evaluate("document.getElementById('prog').textContent") == "2 of 5"   # 예전: 1번 경비에 머묾
    assert any("필수 칸 직접 넣기(Attendees)" in c for c in checks) and any("저장 못 함" in c for c in checks)


def test_run_job_fills_card_rows_before_making_new(tmp_path, monkeypatch):
    """run_job: 카드 경비 줄에 넣은 영수증은 새 경비로 만들지 않음"""
    made = {}

    class Bot:
        def __init__(self, cfg, log, ui, stop_flag):
            self.page = None

        def start(self):
            pass

        def wait_login(self, need_home=True):
            pass

        def find_report(self, tm):
            return "R1"

        def open_report(self, item):
            pass

        def report_is_empty(self):
            return False

        def open_first_expense(self):
            pass

        def process_expenses(self, receipts, work_dir, stop_flag):
            return [{"순번": 1, "Concur 날짜": "11/16/2026", "Concur 금액": "22", "영수증": "", "확인 필요": "", "오류": ""}]

        def fill_card_rows(self, recs, visited, work_dir, start_no):
            made["visited"] = visited
            for r in recs:
                if r.total == 6000:
                    r.used_for = "카드 경비"
            return [{"순번": start_no, "Concur 날짜": "11/03/2026", "Concur 금액": "6,000", "영수증": "B", "확인 필요": "", "오류": ""}]

        def create_manual_expenses(self, recs, work_dir, start_no):
            made["manual"] = [r.total for r in recs]
            return []

        def wait_until_closed(self, stop_flag=None):
            pass

        def stop(self):
            pass

    class UI:
        def log(self, line):
            pass

        def info(self, title, msg):
            pass

        def confirm(self, title, msg):
            return True

        def yes_no_cancel(self, title, msg):
            return True if title == "이미 만든 리포트" else False

        def open(self, path):
            pass

    recs = [ca.Receipt(original=Path("A.jpg"), ocr_file=Path("A.jpg"), total=6000, dates=["2026-11-03"], category="주차"),
            ca.Receipt(original=Path("C.jpg"), ocr_file=Path("C.jpg"), total=9000, dates=["2026-11-05"], category="숙박")]
    base = tmp_path / "app"
    base.mkdir()
    ca.save_settings(base / ca.SETTINGS_FILE_NAME, {"영수증_원본_폴더": str(tmp_path), "결과_자동_열기": False})
    monkeypatch.setattr(ca, "ConcurBot", Bot)
    monkeypatch.setattr(ca, "build_receipts", lambda *a, **k: recs)
    ca.run_job("full", "2026-11", UI(), base)
    assert ("2026-11-16", 22) in made["visited"]                 # ②에서 이미 연 경비는 건너뜀
    assert made["manual"] == [9000]                              # 카드 경비에 넣은 6,000원은 새로 만들지 않음


def test_stripe_payment_is_personal_even_when_undefined(browser, tmp_path):
    """사용자(2026-12-02): 'ONLINE PAYMENTS BY STRIPE'(법인카드로 냈지만 내 돈으로 낼 AI 서비스 구독)는 앞으로도
    Business Purpose 'Other' + Personal Expense 체크 후 저장. Expense Type이 Undefined로 와도 Other를 고름."""
    exps = [card("11/16/2026", "22.00", "ONLINE PAYMENTS BY STRIPE", type_="Undefined", cur="USD"),
            card("11/19/2026", "1,500", "GA NA DA PARKING", type_="Undefined")]
    page = open_page(browser, expenses=exps)
    rows = make_bot(page).fill_card_rows([], set(), tmp_path / "w")
    exp = page.evaluate("expenses")
    assert exp[0]["type"] == "Other" and exp[0]["purpose"] == "Other" and exp[0]["personal"] is True
    assert "purpose" not in exp[1]                                  # 다른 가맹점은 그대로(열지 않음)
    assert len(rows) == 1 and "개인 경비로 표시" in rows[0]["확인 필요"]

    page = open_page(browser, expenses=exps)                        # ②에서 차례로 열 때(process_expenses 길)
    page.evaluate("show('report', 0); show('form', 1); load(0)")
    bot = make_bot(page)
    bot.current_vendor = "ONLINE PAYMENTS BY STRIPE Sunnyvale, California"
    checks = []
    done = bot.fill_expense(None, None, checks)
    assert "Expense Type=Other" in done
    assert page.evaluate("document.getElementById('personal').checked") is True
    assert page.evaluate("document.getElementById('businessPurpose').value") == "Other"
    assert not any("Expense Type 직접 고르기" in c for c in checks)


def test_personal_vendor_words():
    cfg = ca.default_settings()
    assert ca.personal_vendor("ONLINE PAYMENTS BY STRIPE", cfg) and ca.personal_vendor("anthropic, pbc", cfg)
    assert not ca.personal_vendor("K C P - GA NA PA KING", cfg) and not ca.personal_vendor("", cfg)
    cfg["개인_경비_가맹점"] = []
    assert not ca.personal_vendor("ONLINE PAYMENTS BY STRIPE", cfg)


# ---------- 2026-12-03 사용자: 인터넷이 버벅여 사진·입력이 실패하면 다음으로 넘어가 계속하고, 나머지가 다 끝난 뒤
# 실패한 것만 한 번 더, 그래도 안 되면 '다시 해도 안 됨'으로 남기고 끝냄 ----------

def two_cards(tmp_path):
    a, b = photo(tmp_path, "IMG_5701.jpg"), photo(tmp_path, "IMG_5702.jpg")
    ra = ca.Receipt(original=a, ocr_file=a, total=3100, dates=["2026-11-04"], category="주차")
    rb = ca.Receipt(original=b, ocr_file=b, total=1500, dates=["2026-11-19"], category="주차")
    exps = [card("11/04/2026", "3,100", "WON GWANG DAE HAK GYO BYUNG WON"), card("11/19/2026", "1,500", "GA NA DA PARKING")]
    return ra, rb, exps


def test_failed_photo_is_retried_after_the_rest(browser, tmp_path):
    pytest.importorskip("cv2")
    ra, rb, exps = two_cards(tmp_path)
    page = open_page(browser, expenses=exps)
    page.evaluate("window.flaky = 1")                       # 첫 사진 올리기만 실패
    bot = make_bot(page)
    bot.retry_pause_s = 0
    rows = bot.fill_card_rows([ra, rb], set(), tmp_path / "w")
    exp = page.evaluate("expenses")
    assert exp[0]["uploads"] == [] and exp[1]["uploads"] == ["IMG_5702.jpg"]   # 실패해도 다음 경비는 계속
    assert len(bot.failures) == 1 and ca.retryable(rows[0])
    assert ra.used_for                                       # 실패한 영수증으로 새 경비를 만들지 않음(끝에 다시 해 봄)
    assert bot.retry_failures(tmp_path / "w") == (1, 1)
    exp = page.evaluate("expenses")
    assert exp[0]["uploads"] == ["IMG_5701.jpg"]             # 다시 해 보니 붙음
    assert not ca.retryable(rows[0]) and "다시 해도 안 됨" not in rows[0]["확인 필요"]
    assert rows[0]["처리"].startswith("다시:") and rows[0]["영수증"] == "IMG_5701.jpg"
    assert page.evaluate("steps") == ["edit 0", "save 0", "edit 1", "save 1", "edit 0", "save 0"]


def test_still_failing_is_left_for_the_user(browser, tmp_path):
    pytest.importorskip("cv2")
    ra, rb, exps = two_cards(tmp_path)
    page = open_page(browser, expenses=exps[:1])
    page.evaluate("window.flaky = 99")                      # 끝까지 안 올라감
    bot = make_bot(page)
    bot.retry_pause_s = 0
    rows = bot.fill_card_rows([ra], set(), tmp_path / "w")
    assert bot.retry_failures(tmp_path / "w") == (0, 1)
    assert "다시 해도 안 됨" in rows[0]["확인 필요"] and len(rows) == 1
    assert bot.failures == [] and bot.retry_failures(tmp_path / "w") == (0, 0)   # 한 번만 다시 해 봄


def test_unsaved_expense_skipped_then_retried(browser, tmp_path):
    """process_expenses: 저장하다 오류가 나면(인터넷 끊김) 화살표로 다음 경비로 넘어가 계속하고, 끝에 그 경비를 다시 엶"""
    pytest.importorskip("cv2")
    ra, rb, exps = two_cards(tmp_path)
    page = open_page(browser, expenses=exps)
    page.evaluate("show('report', 0); show('form', 1); load(0)")
    bot = make_bot(page)
    bot.retry_pause_s = 0
    real = bot.go_next
    calls = []

    def go_next(i, total, checks, amount=None):
        calls.append(i)
        if len(calls) == 1:
            raise RuntimeError("Locator.click: Timeout 60000ms exceeded.")
        return real(i, total, checks, amount)

    bot.go_next = go_next
    rows = bot.process_expenses([ra, rb], tmp_path / "w")
    exp = page.evaluate("expenses")
    assert len(rows) == 2 and exp[1]["uploads"] == ["IMG_5702.jpg"]     # 예전: 1번에서 멈춰 2번을 못 넣음
    assert "저장 못 함" in rows[0]["확인 필요"] and exp[0]["uploads"] == []
    assert bot.retry_failures(tmp_path / "w") == (1, 1)
    exp = page.evaluate("expenses")
    assert exp[0]["uploads"] == ["IMG_5701.jpg"] and exp[0]["purpose"] == "Parking"
    assert "저장 못 함" not in rows[0]["확인 필요"]


def test_retry_checks_and_split():
    assert ca.retryable({"오류": "Timeout"}) and ca.retryable({"확인 필요": "영수증이 올라갔는지 확인"})
    assert ca.retryable({"확인 필요": "분류 없음(영수증만 첨부), 오류"})
    assert ca.retryable({"확인 필요": "City(Gwangju) 확인(시간 초과)"})
    assert not ca.retryable({"확인 필요": "분류 없음(영수증만 첨부), 같은 날짜·금액 영수증 여러 장"})
    assert not ca.retryable({"확인 필요": "개인 경비로 표시(영수증 없는 Other 카드 경비, 오류 아님)"})
    assert ca.split_checks("분류 없음(영수증만 첨부), 영수증 2장 직접 붙이기(a.jpg, b.jpg), 오류") == [
        "분류 없음(영수증만 첨부)", "영수증 2장 직접 붙이기(a.jpg, b.jpg)", "오류"]


def test_manual_retry_does_not_make_a_second_expense(browser, tmp_path):
    """새 경비 만들기가 실패로 보였지만 실제로는 저장됐으면(화면이 늦게 바뀜) 다시 만들지 않고 그 경비를 열어 마무리"""
    pytest.importorskip("cv2")
    ra, rb, exps = two_cards(tmp_path)
    page = open_page(browser, expenses=exps[1:])            # 1,500원 경비는 이미 리포트에 있음
    bot = make_bot(page)
    bot.retry_pause_s = 0
    made = []
    bot.create_manual_expenses = lambda recs, wd, no=1: made.append(recs) or [{}]
    row = {"순번": 3, "Concur 날짜": "", "Concur 금액": "1,500", "영수증": rb.original.name, "처리": "",
           "확인 필요": "오류", "오류": "새 경비를 저장하지 못했습니다"}
    bot.note_failure(row, "", None, rb, kind="manual")
    assert bot.retry_failures(tmp_path / "w") == (1, 1)
    assert made == [] and page.evaluate("expenses")[0]["uploads"] == ["IMG_5702.jpg"]
    assert row["순번"] == 3 and not row["오류"]


def test_run_job_retries_at_the_end(tmp_path, monkeypatch):
    order = []

    class Bot:
        failures = []

        def __init__(self, cfg, log, ui, stop_flag):
            self.page = None

        def start(self):
            pass

        def wait_login(self, need_home=True):
            pass

        def find_report(self, tm):
            return "R1"

        def open_report(self, item):
            pass

        def report_is_empty(self):
            return False

        def open_first_expense(self):
            pass

        def process_expenses(self, receipts, work_dir, stop_flag):
            order.append("process")
            row = {"순번": 1, "Concur 날짜": "11/04/2026", "Concur 금액": "3,100", "영수증": "A.jpg",
                   "확인 필요": "오류", "오류": "Timeout"}
            self.failures = [{"row": row}]
            return [row]

        def fill_card_rows(self, recs, visited, work_dir, start_no):
            order.append(("cards", sorted(visited)))
            return []

        def create_manual_expenses(self, recs, work_dir, start_no):
            order.append("manual")
            return []

        def retry_failures(self, work_dir):
            order.append("retry")
            self.failures[0]["row"].update({"오류": "", "확인 필요": ""})
            return 1, 1

        def wait_until_closed(self, stop_flag=None):
            pass

        def stop(self):
            pass

    class UI:
        def log(self, line):
            order.append(line) if "다시 해 본" in line else None

        def info(self, title, msg):
            pass

        def confirm(self, title, msg):
            return True

        def yes_no_cancel(self, title, msg):
            return True if title == "이미 만든 리포트" else False

        def open(self, path):
            pass

    first = ca.Receipt(original=Path("A.jpg"), ocr_file=Path("A.jpg"), total=3100, dates=["2026-11-04"], category="주차",
                       used_for="1번")
    base = tmp_path / "app"
    base.mkdir()
    ca.save_settings(base / ca.SETTINGS_FILE_NAME, {"영수증_원본_폴더": str(tmp_path), "결과_자동_열기": False})
    monkeypatch.setattr(ca, "ConcurBot", Bot)
    monkeypatch.setattr(ca, "build_receipts", lambda *args, **k: [first])
    ca.run_job("full", "2026-11", UI(), base)
    assert order[0] == "process" and order[1] == ("cards", [("2026-11-04", 3100)])   # 실패한 경비는 카드 줄 채우기에서 건너뜀
    assert order[2] == "retry" and "다시 해 본 경비 1건 중 1건이 됐습니다." in order[3]
    saved = ca.read_csv_dicts(base / "결과" / "경비처리_2026-11.csv")
    assert saved[0]["오류"] == ""                                                     # 다시 한 결과가 파일에
