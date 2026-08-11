# 라이엇 API 데이터 수집기 (KR 서버, 솔로랭크, 최근 90일, 목표 1.5만 매치 ≈ 참가자 15만 row)

## ⚠️ 먼저 확인할 것 — 이 스크립트는 반드시 "본인 컴퓨터"에서 실행해야 합니다

지금 이 코드를 만든 클라우드 환경(샌드박스)은 보안상 `api.riotgames.com` 같은 일반
외부 서버에 접속할 수 없게 막혀 있습니다(패키지 저장소만 허용됨 — 실제로
`curl`로 테스트해봤더니 라이엇 API는 물론 google.com도 막혀 있었습니다). 그래서
이 수집 스크립트는 제가 대신 실행해드릴 수 없고, **본인 PC(또는 서버)에서 직접
실행**하셔야 합니다.

## 기존 LOL RAW DATA.xlsx와는 연결이 안 됩니다 (확인 완료)

기존 데이터의 `CASE` 컬럼을 직접 까봤더니 그냥 **1부터 295,486까지의 순차 정수**였고,
소환사명·PUUID·계정ID 등 실제 유저를 가리키는 값은 28개 컬럼 어디에도 없었습니다.
즉 완전히 익명화(사실상 그냥 행 번호 부여)된 데이터라서, 지금 새로 라이엇 API로
받는 유저들이 기존 29만5천행 중 누구와 같은 사람인지 알아낼 방법이 원천적으로
없습니다. **이번 수집은 기존 데이터와 별개인 새 데이터셋**이고, 목표는 "진짜
타임스탬프가 있으면 이탈예측 F1/R2가 실제로 좋아지는지"를 이 새 데이터셋 자체로
검증하는 것입니다.

## 현실적인 소요 시간 (꼭 읽어주세요)

Personal API Key 기준 rate limit은 초당 20건, 2분당 100건입니다. 안전 마진을 둔
실제 처리 속도는 시간당 약 2,500~2,800건 수준이라, **목표를 고유 매치 1.5만
건(참가자 기준 약 15만 row)으로 설정**해두었습니다(`config.py`의
`TARGET_MATCHES = 15_000`) — 매치 상세 조회 1.5만 번 + 매치 목록 조회 등 부가
호출을 합치면 **대략 5.5~7.5시간이면 끝납니다.** Personal Key가 24시간마다
만료되니, 키 재발급 없이 하루 안에 완료될 가능성이 높습니다.

**중간에 멈춰도 괜찮습니다.** `Ctrl+C`로 끄거나 컴퓨터를 재부팅해도, 다시
`python riot_collect_matches.py`를 실행하면 이미 받은 매치는 건너뛰고 자동으로
이어서 진행합니다(진행 상태를 `data/state/`와 `data/raw_matches/`에 그대로
저장해두기 때문).

나중에 더 큰 규모(예: 20만 매치)로 늘리고 싶으면 `config.py`의
`TARGET_MATCHES` 값만 바꾸면 되는데, 그 경우 대략 3.5~4일 정도 걸리고 키를
하루 한 번씩 재발급해줘야 한다는 점만 참고해주세요.

## 설치 및 실행

```bash
pip install requests

# 1) 라이엇 개발자 포털에서 발급받은 키를 저장
echo "여기에_발급받은_API_키_붙여넣기" > riot_api_key.txt

# 2) 매치 수집 시작 (오래 걸림 — nohup으로 백그라운드 실행 추천)
python riot_collect_matches.py
# 또는: nohup python riot_collect_matches.py > collect_stdout.log 2>&1 &

# 3) (수집 중간에도, 다 끝난 후에도) CSV로 변환
python riot_build_dataset.py
```

- 진행 로그는 화면과 `data/collect.log`에 동시에 남습니다.
- 키가 만료되면 스크립트가 멈추지 않고 "새 키를 기다리는 중" 상태로 30초마다
  재확인합니다 — `riot_api_key.txt`만 새 키로 덮어쓰면 자동으로 이어집니다.
- 최종 결과물: `data/riot_matches_participants.csv` (참가자 단위 1행, 컬럼:
  `match_id, puuid, game_date, game_start_ts, game_duration_sec, queue_id,
  platform_id, champion_name, team_position, win, kills, deaths, assists,
  champ_level, total_minions_killed, neutral_minions_killed, gold_earned,
  vision_score, total_damage_dealt_to_champions, team_id`)

## 수집 방법론 (스노우볼 샘플링)

원본 LOL RAW DATA처럼 아이언~챌린저 전 티어를 고르게 담기 위해, 챌린저 시드만
쓰지 않고 **아이언부터 챌린저까지 전 티어·전 디비전에서 골고루 시드 플레이어를
뽑은 뒤**, 그 사람들의 최근 90일 솔로랭크 매치를 수집하고, 매치에 같이 나온
다른 플레이어들을 새로운 시드로 계속 추가하는 방식(BFS 스노우볼링)으로
확장합니다. 이는 공개된 LoL 승부예측/이탈예측 논문들이 흔히 쓰는 수집 방식과
동일합니다.

## (선택) 소환사 레벨 / 리그포인트도 추가로 모으고 싶다면

기본 수집(`riot_collect_matches.py`)은 "매치 단위" 데이터만 모읍니다. 소환사
레벨(`summonerLevel`)이나 리그포인트(`leaguePoints`), 승/패 누적 같은 값은
매치 상세 응답에는 없고, **유저(puuid) 단위로 별도 호출**해야 나옵니다. 이걸
추가하고 싶으면 `riot_collect_profiles.py`를 하나 더 준비해뒀습니다.

```bash
# 매치 수집이 끝난 뒤(추천) 또는 지금까지 모은 매치만으로도 바로 실행 가능
python riot_collect_profiles.py
python riot_build_profiles_dataset.py
```

- `data/raw_matches/*.json`에 이미 등장한 모든 참가자 puuid를 자동으로 모아서,
  puuid마다 Summoner-V4(소환사 레벨) + League-V4 by-puuid(티어/랭크/리그포인트/
  승패)를 호출합니다.
- 결과: `data/riot_user_profiles.csv` (컬럼: `puuid, summoner_level,
  profile_icon_id, tier, rank, league_points, wins, losses, hot_streak,
  veteran, fresh_blood, inactive`) — `riot_matches_participants.csv`와
  `puuid`로 조인해서 쓰면 됩니다.
- **매치 수집(`riot_collect_matches.py`)과 동시에 돌리면 같은 API 키의 rate
  limit을 나눠 쓰게 돼서 둘 다 느려집니다.** 매치 수집이 끝난 뒤에 실행하는
  걸 추천합니다. 매치당 호출이 아니라 **고유 유저당 1~2회 호출**이라, 소요
  시간은 매치 수가 아니라 스노우볼링으로 모인 고유 유저 수에 비례합니다
  (참고: 15,000매치를 스노우볼 샘플링하면 대개 유저 수가 매치 수보다는
  적게 나옵니다 — 같은 유저가 여러 매치에 중복으로 등장하기 때문. 정확한
  숫자는 수집이 끝나야 알 수 있습니다).
- 이것도 `Ctrl+C`로 중단 후 다시 실행하면 이미 받은 유저는 건너뛰고
  이어서 진행합니다(`data/profiles/{puuid}.json` 개별 저장 방식).

## 이탈(churn) 타겟 컬럼은 없습니다 — build_features.py로 따로 만듭니다

`riot_matches_participants.csv`와 `riot_user_profiles.csv`는 둘 다 원본/스냅샷
데이터일 뿐이라 **이탈 여부(churn) 타겟 컬럼이 들어있지 않습니다.** 매치 수집이
끝나면 `build_features.py`를 실행해서 유저 단위 피처와 `churn_7/14/30` 타겟을
직접 계산해야 합니다.

```bash
# 매치 수집(+ 선택적으로 프로필 수집)이 끝난 뒤 실행
python build_features.py
```

- 로직은 `기획안.md` 4절 설계 그대로입니다: 데이터 전체에서 관측된 마지막
  날짜를 기준으로 **마지막 30일을 Outcome Window**, **그 앞 60일을 Feature
  Window**로 나눕니다. Feature Window의 매치만으로 신규 시계열 피처 7종
  (`active_days_7d`, `matches_7d/14d/30d`, `week_over_week_trend`,
  `days_since_last_match`, `longest_gap_days`, `play_dow_pattern`)과 기존
  스타일 경기 내 지표(승률, KDA, 챔피언 다양성 등)를 계산하고, Outcome
  Window에 실제로 복귀했는지로 `churn_7`/`churn_14`/`churn_30`을 라벨링합니다.
- `data/riot_user_profiles.csv`가 있으면 자동으로 `profile_` 접두사를 붙여서
  같이 합쳐줍니다(없어도 정상 동작). 단, 이 값들은 "수집 시점의 최신 스냅샷"이라
  참고용으로만 쓰는 걸 추천합니다(지난 대화에서 설명한 시점 불일치 문제 때문).
- 결과: `data/riot_features.csv` — 유저(puuid) 단위 1행, 신규/기존 피처 +
  `churn_7`, `churn_14`, `churn_30`(분류용) + `days_to_return`, `censored`
  (회귀·생존분석용, `censored=1`이면 30일 안에 복귀 안 한 우측 절단 케이스).
  T=45는 이번 90일 수집으로는 라벨링 불가라 포함되지 않습니다.
- 합성 데이터로 미리 동작 테스트 완료(정상 동작 확인됨) — 실제 CSV만 있으면
  바로 실행 가능합니다.

## 다 모으고 나면

`riot_matches_participants.csv`(또는 `data/raw_matches/` 폴더 전체)를 저에게
다시 올려주시면, 이걸로:

1. 유저(`puuid`)별 **진짜 일별 접속 로그**(그날 매치를 했는지, 며칠 만에 다시
   접속했는지, 최근 7일/14일 이동평균 매치 수 등)를 만들고,
2. 이 진짜 시계열 피처를 넣었을 때 F1/R2가 지난번 근사 피처(최근 20게임 비중
   등) 대비 실제로 좋아지는지 비교
3. "실제 시계열 로그인 데이터가 있어야 한다"는 가설이 맞는지 최종 검증

까지 이어서 해드리겠습니다.
