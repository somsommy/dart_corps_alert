# DART 공시 → 텔레그램 알림

지정한 종목에 새 DART 공시가 올라오면 텔레그램으로 보내 줍니다.
GitHub Actions에서 무료로 자동 실행됩니다 (평일 낮 10분마다, 그 외 1시간마다).

## 1. OpenDART 인증키 받기
1. https://opendart.fss.or.kr 회원가입
2. 인증키 신청 → 관리에서 40자 인증키 확인

## 2. 텔레그램 봇 만들기
1. 텔레그램에서 **@BotFather** 검색 → `/newbot` → 이름 정하기 → **봇 토큰** 받기
2. 새로 만든 봇과 대화창을 열고 아무 메시지나 보내기
3. 브라우저에서 `https://api.telegram.org/bot<봇토큰>/getUpdates` 열기
4. 결과의 `"chat":{"id": 123456789 ...}` 숫자가 **채팅 ID**

## 3. GitHub에 올리기
1. GitHub에서 새 저장소 만들기 (**Public** 권장 — Actions 사용 시간이 무제한 무료. 토큰은 Secrets에 들어가므로 공개되지 않습니다.)
2. 이 폴더의 파일을 그대로 올리기 (`.github/workflows/dart.yml` 경로 유지)
3. 저장소 **Settings → Secrets and variables → Actions**
   - **Secrets** 탭에 추가: `DART_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
   - 감시 종목은 `dart.yml`에 기본값으로 들어 있습니다:
     한화솔루션(009830), HD현대에너지솔루션(322000), OCI홀딩스(010060), 씨에스윈드(112610), SK오션플랜트(100090), LS마린솔루션(060370)
   - 종목을 바꾸고 싶으면 **Variables** 탭에 `STOCK_CODES`를 추가하세요 (예: `009830,322000`). 이 값이 기본값보다 우선합니다.
4. **Actions** 탭 → "DART 공시 알림" → **Run workflow**

처음 실행하면 "알림 시작" 메시지가 오고, 그 뒤 올라오는 공시가 하나씩 전송됩니다.


## 참고
- GitHub 예약 실행은 몇 분씩 늦게 시작될 수 있습니다. 공시가 실시간보다 5~20분 늦게 올 수 있어요.
- 공개 저장소는 60일간 활동이 없으면 예약 실행이 멈출 수 있습니다. 메일로 알림이 오면 Actions 탭에서 다시 켜 주세요.
- 비공개 저장소는 월 2,000분 무료 한도가 있어, 이 주기면 한도에 가깝습니다. 비공개로 쓰려면 `dart.yml`의 `*/10`을 `*/20`으로 늘리세요.

## 내 컴퓨터에서 직접 돌리기 (선택)
```bash
export DART_API_KEY=... TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=... STOCK_CODES=009830,322000,010060,112610,100090,060370
python3 dart_telegram.py --test   # 텔레그램 연결 확인
python3 dart_telegram.py          # 새 공시 확인
```
cron(macOS/Linux)이나 작업 스케줄러(Windows)로 10분마다 실행하면 됩니다.
