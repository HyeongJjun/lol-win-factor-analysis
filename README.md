# LoL 솔로랭크 승패요인분석 (lol-win-factor-analysis)

Riot API로 KR 서버 솔로랭크 매치를 직접 수집해서, **경기 종료 시점 지표 중 무엇이 승패를 가장 크게 가르는지** 분석하는 프로젝트입니다. 기존 공개 데이터(`LOL RAW DATA.xlsx`)는 완전히 익명화되어 있어 유저·시점 정보가 없었기 때문에, puuid·티어·타임스탬프가 살아있는 데이터가 필요해 API로 직접 새로 모았습니다.

## 진행 상태

- [x] Riot API 데이터 수집 (매치 15,000개 / 참가자 149,900행 / 유저 35,197명, 2026-04-28 ~ 2026-07-27)
- [x] 유저 프로필(티어/레벨) 수집 및 병합
- [x] EDA — 승/패 요인 분석 (`notebooks/01_eda_win_factors.ipynb`, `reports/EDA_summary.md`)
- [ ] 피처 엔지니어링 · 모델링 (로지스틱회귀 / 트리모델 + SHAP)
- [ ] 배포 (Streamlit/FastAPI 데모)

보조 트랙(선택): 이탈예측, 레벨 대비 이상계정(부계정) 탐지 — 자세한 내용은 `reports/EDA_summary.md` 참고.

## 폴더 구조

```
lol_project/
├── data/                     원본 매치·프로필·전처리된 CSV (용량 커서 git 제외)
├── notebooks/                EDA·실험용 노트북
├── src/                      전처리/EDA/모델링용 재사용 모듈
├── reports/
│   └── figures/               EDA·모델링 시각화 이미지
├── models/                   학습된 모델 파일
├── app/                       배포용 코드
├── config.py, riot_*.py       Riot API 수집 스크립트 (아래 참고)
└── build_features.py          이탈예측용 피처/타겟 생성 스크립트
```

## EDA 핵심 발견 (다이아몬드 이상 스코프, 92.2%)

- KDA(Cohen's d=1.15)·데스(d=-0.82)가 승패를 가장 크게 가르고, 통념과 달리 **시야점수의 격차는 작다**(d=0.08).
- "고티어일수록 시야싸움이 중요해진다"는 가설은 **기각** — 티어가 올라갈수록 시야점수 격차는 오히려 줄어든다.
- 포지션별로 승패 기여 지표가 다르다 — 정글은 시야, 서포터는 어시스트(d=0.97) 비중이 압도적.
- 골드·딜량·레벨·CS·킬은 서로 강하게 상관돼있어(0.7~0.87) 모델링 시 다중공선성 고려 필요.
- **방법론적 한계**: 매치 최종 스탯 기반이라 인과관계가 아닌 "승/패 경기의 구조적 차이"로 해석해야 함(스노우볼링으로 인한 역인과 가능성).

자세한 내용은 `notebooks/01_eda_win_factors.ipynb` 또는 `reports/EDA_summary.md`에서 확인하세요.

---

## 부록: Riot API 데이터 수집 방법 (재현용)

### ⚠️ 수집 스크립트는 본인 컴퓨터에서 실행해야 합니다

클라우드 샌드박스는 보안상 `api.riotgames.com` 같은 일반 외부 서버에 접속할 수 없어서(패키지 저장소만 허용됨), 아래 수집 스크립트는 **본인 PC(또는 서버)에서 직접 실행**해야 합니다.

### 현실적인 소요 시간

Personal API Key 기준 rate limit은 초당 20건, 2분당 100건입니다. 안전 마진을 둔 실제 처리 속도는 시간당 약 2,500~2,800건 수준이라, 목표 고유 매치 1.5만 건(참가자 기준 약 15만 row) 수집에 대략 5.5~7.5시간이 걸립니다. Personal Key가 24시간마다 만료되니, 키 재발급 없이 하루 안에 완료될 가능성이 높습니다.

**중간에 멈춰도 괜찮습니다.** `Ctrl+C`로 끄거나 컴퓨터를 재부팅해도, 다시 `python riot_collect_matches.py`를 실행하면 이미 받은 매치는 건너뛰고 자동으로 이어서 진행합니다.

### 설치 및 실행

```bash
pip install requests

# 1) 라이엇 개발자 포털에서 발급받은 키를 저장
echo "여기에_발급받은_API_키_붙여넣기" > riot_api_key.txt

# 2) 매치 수집 시작 (오래 걸림 — nohup으로 백그라운드 실행 추천)
python riot_collect_matches.py

# 3) CSV로 변환
python riot_build_dataset.py

# 4) (선택) 유저 프로필(레벨/리그포인트)도 수집
python riot_collect_profiles.py
python riot_build_profiles_dataset.py

# 5) (선택) 이탈예측용 피처/타겟 생성
python build_features.py
```

- 진행 로그는 화면과 `data/collect.log`에 동시에 남습니다.
- 키가 만료되면 스크립트가 멈추지 않고 "새 키를 기다리는 중" 상태로 30초마다 재확인합니다 — `riot_api_key.txt`만 새 키로 덮어쓰면 자동으로 이어집니다.
- 최종 결과물: `data/riot_matches_participants.csv` (참가자 단위 1행, 컬럼: `match_id, puuid, game_date, game_start_ts, game_duration_sec, queue_id, platform_id, champion_name, team_position, win, kills, deaths, assists, champ_level, total_minions_killed, neutral_minions_killed, gold_earned, vision_score, total_damage_dealt_to_champions, team_id`)

### 수집 방법론 (스노우볼 샘플링)

아이언부터 챌린저까지 전 티어·전 디비전에서 시드 플레이어를 균등하게(버킷당 40명) 뽑은 뒤, 그 사람들의 최근 90일 솔로랭크 매치를 수집하고 매치에 같이 나온 다른 플레이어들을 새로운 시드로 계속 추가하는 방식(BFS 스노우볼링)으로 확장합니다.

**주의**: 시드는 균등했지만, 실제 결과물은 다이아몬드 이상에 크게 쏠려 있습니다(92.2%). 고티어 계정이 저티어보다 랭크 게임을 압도적으로 많이 플레이해서, BFS가 활동량이 많은 고티어 클러스터 안에서 눈덩이처럼 불어난 결과입니다. 아이언 티어는 최종 데이터에 한 명도 남지 않았습니다. 이 때문에 이 프로젝트의 모든 분석은 **다이아몬드 이상**으로 스코프를 한정합니다.

### 이탈(churn) 타겟 컬럼은 build_features.py로 따로 만듭니다

`riot_matches_participants.csv`와 `riot_user_profiles.csv`는 원본/스냅샷 데이터일 뿐이라 이탈 여부(churn) 타겟 컬럼이 들어있지 않습니다. `build_features.py`를 실행하면 데이터 전체에서 관측된 마지막 30일을 Outcome Window, 그 앞 60일을 Feature Window로 나눠 신규 시계열 피처와 `churn_7/14/30` 타겟을 계산합니다. 결과: `data/riot_features.csv`.
