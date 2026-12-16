#!/usr/bin/env python3
"""DART 공시 → 텔레그램 알림.

지정한 종목의 새 DART 공시를 확인해서 텔레그램으로 보냅니다.
표준 라이브러리만 사용하므로 별도 설치가 필요 없습니다.

환경변수
  DART_API_KEY        OpenDART 인증키 (40자)
  TELEGRAM_BOT_TOKEN  BotFather에서 받은 봇 토큰
  TELEGRAM_CHAT_ID    메시지를 받을 채팅 ID
  STOCK_CODES         종목코드, 쉼표로 여러 개 가능 (예: 005930,000660)
  STATE_FILE          (선택) 상태 파일 경로, 기본 dart_state.json
  LOOKBACK_DAYS       (선택) 며칠 전 공시까지 확인할지, 기본 3

사용법
  python dart_telegram.py          # 새 공시 확인 후 전송
  python dart_telegram.py --test   # 텔레그램 연결 테스트 메시지만 전송
"""
import html
import io
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))
API = "https://opendart.fss.or.kr/api"
VIEWER = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo="
STATE_FILE = os.environ.get("STATE_FILE", "dart_state.json")
LOOKBACK_DAYS = int(os.environ.get("LOOKBACK_DAYS", "3"))
MAX_SEEN = 3000

# 공시 목록의 비고(rm) 코드
RM_LABELS = {
    "유": "유가증권", "코": "코스닥", "채": "채권상장", "넥": "코넥스",
    "공": "공정위", "연": "연결", "정": "정정 있음", "철": "철회",
}


def env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"환경변수 {name} 가 비어 있습니다.")
    return value


def http_get(url, params, timeout=30):
    full = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(full, headers={"User-Agent": "dart-telegram/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"corps": {}, "watching": [], "seen": []}


def save_state(state):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    os.replace(tmp, STATE_FILE)


def resolve_corp_codes(key, stock_codes, cache):
    """종목코드(6자리) → DART 고유번호(8자리). 한 번 찾으면 상태 파일에 저장."""
    missing = [s for s in stock_codes if s not in cache]
    if not missing:
        return cache
    raw = http_get(f"{API}/corpCode.xml", {"crtfc_key": key}, timeout=120)
    try:
        zf = zipfile.ZipFile(io.BytesIO(raw))
    except zipfile.BadZipFile:
        sys.exit("고유번호 파일을 받지 못했습니다. 인증키를 확인하세요: "
                 + raw[:300].decode("utf-8", "replace"))
    root = ET.fromstring(zf.read(zf.namelist()[0]))
    for item in root.iter("list"):
        sc = (item.findtext("stock_code") or "").strip()
        if sc in missing:
            cache[sc] = {
                "corp_code": (item.findtext("corp_code") or "").strip(),
                "corp_name": (item.findtext("corp_name") or "").strip(),
            }
    not_found = [s for s in missing if s not in cache]
    if not_found:
        sys.exit(f"DART에서 종목코드를 찾지 못했습니다: {', '.join(not_found)}")
    return cache


def fetch_filings(key, corp_code):
    today = datetime.now(KST).date()
    begin = today - timedelta(days=LOOKBACK_DAYS)
    filings, page = [], 1
    while True:
        data = json.loads(http_get(f"{API}/list.json", {
            "crtfc_key": key,
            "corp_code": corp_code,
            "bgn_de": begin.strftime("%Y%m%d"),
            "end_de": today.strftime("%Y%m%d"),
            "page_no": page,
            "page_count": 100,
        }))
        status = data.get("status")
        if status == "013":  # 조회된 데이터 없음
            break
        if status != "000":
            raise RuntimeError(f"DART 오류 {status}: {data.get('message')}")
        filings.extend(data.get("list", []))
        if page >= int(data.get("total_page", 1)):
            break
        page += 1
    return filings


def send_telegram(token, chat_id, text):
    body = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }).encode()
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for _ in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=body), timeout=30):
                return
        except urllib.error.HTTPError as e:
            detail = e.read()
            if e.code == 429:  # 전송 속도 제한
                retry = json.loads(detail).get("parameters", {}).get("retry_after", 5)
                time.sleep(int(retry) + 1)
                continue
            raise RuntimeError(f"텔레그램 전송 실패 {e.code}: {detail.decode('utf-8', 'replace')}")
    raise RuntimeError("텔레그램 전송 실패: 재시도 초과")


def format_filing(f):
    d = f.get("rcept_dt", "")
    date = f"{d[:4]}-{d[4:6]}-{d[6:]}" if len(d) == 8 else d
    tags = [RM_LABELS.get(ch, ch) for ch in (f.get("rm") or "").strip()]
    lines = [
        f"📢 <b>{html.escape(f.get('corp_name', ''))}</b>",
        f"<b>{html.escape(f.get('report_nm', '').strip())}</b>",
        f"제출인: {html.escape(f.get('flr_nm', ''))} · {date}",
    ]
    if tags:
        lines.append("비고: " + html.escape(", ".join(tags)))
    lines.append(f'<a href="{VIEWER}{f["rcept_no"]}">공시 원문 보기</a>')
    return "\n".join(lines)


def main():
    token = env("TELEGRAM_BOT_TOKEN")
    chat_id = env("TELEGRAM_CHAT_ID")
    if "--test" in sys.argv:
        send_telegram(token, chat_id, "✅ DART 공시 알림 봇 연결 테스트입니다.")
        print("테스트 메시지를 보냈습니다.")
        return

    key = env("DART_API_KEY")
    codes = [c.strip().zfill(6) for c in env("STOCK_CODES").split(",") if c.strip()]

    state = load_state()
    state["corps"] = resolve_corp_codes(key, codes, state.get("corps", {}))
    seen = set(state.get("seen", []))
    previously_watching = set(state.get("watching", []))
    newly_added = [c for c in codes if c not in previously_watching]

    def persist():
        state["seen"] = sorted(seen)[-MAX_SEEN:]
        state["watching"] = codes
        save_state(state)

    to_send = []
    for sc in codes:
        filings = fetch_filings(key, state["corps"][sc]["corp_code"])
        for f in filings:
            if f["rcept_no"] in seen:
                continue
            if sc in newly_added:
                # 처음 등록한 종목은 지난 공시를 한꺼번에 보내지 않고 기록만 해 둠
                seen.add(f["rcept_no"])
            else:
                to_send.append(f)

    if newly_added:
        names = ", ".join(state["corps"][c]["corp_name"] for c in newly_added)
        send_telegram(token, chat_id,
                      f"✅ DART 공시 알림 시작: <b>{html.escape(names)}</b>\n"
                      "지금부터 올라오는 공시를 보내드릴게요.")

    to_send.sort(key=lambda f: f["rcept_no"])
    for f in to_send:
        send_telegram(token, chat_id, format_filing(f))
        seen.add(f["rcept_no"])
        persist()  # 중간에 실패해도 이미 보낸 건 다시 보내지 않도록
        time.sleep(1)

    persist()
    print(f"새 공시 {len(to_send)}건 전송, 신규 등록 종목 {len(newly_added)}개")


if __name__ == "__main__":
    main()
