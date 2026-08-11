# -*- coding: utf-8 -*-
"""
설정 파일. 이 파일만 수정하면 됩니다.
"""
import os

# API 키는 코드에 직접 쓰지 않고 이 파일에서 읽습니다.
# 1) riot_api_key.txt 파일에 키를 한 줄로 저장해두면 자동으로 읽습니다.
#    (Personal Key는 24시간마다 만료되므로, 새 키를 받으면 이 파일 내용만 교체하면
#     스크립트가 자동으로 새 키를 인식하고 이어서 진행합니다 — 코드 수정 불필요)
# 2) 또는 환경변수 RIOT_API_KEY 로 지정해도 됩니다.
API_KEY_FILE = os.path.join(os.path.dirname(__file__), "riot_api_key.txt")

# 서버 설정 (한국 서버)
PLATFORM = "kr"          # summoner-v4, league-v4 (플랫폼 라우팅)
REGION = "asia"          # match-v5, account-v1 (지역 라우팅 — kr은 asia에 속함)

# 수집 대상
QUEUE_TYPE = "RANKED_SOLO_5x5"   # 솔로랭크만 수집 (기존 LOL RAW DATA의 TIER 개념과 맞추기 위해)
DAYS_BACK = 90                    # 최근 N일
TARGET_MATCHES = 15_000           # 목표 고유 매치 수 (참가자 기준 약 15만 row)

# 티어 다양성 확보를 위한 시드 수집 설정
# (챌린저만 시드로 쓰면 스노우볼링해도 최상위 티어 근처에서만 맴돌게 됨 — 원본
#  LOL RAW DATA처럼 아이언~챌린저 전 구간을 담으려면 티어별로 고르게 시드를 뽑아야 함)
DIVISIONS = ["IV", "III", "II", "I"]
NORMAL_TIERS = ["IRON", "BRONZE", "SILVER", "GOLD", "PLATINUM", "EMERALD", "DIAMOND"]
APEX_TIERS = ["MASTER", "GRANDMASTER", "CHALLENGER"]
SEED_PER_BUCKET = 40   # 티어/디비전 조합 하나당 시드 플레이어 수

# 저장 경로
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
RAW_MATCH_DIR = os.path.join(DATA_DIR, "raw_matches")   # 매치 상세 JSON 개별 저장 (매치당 1파일)
STATE_DIR = os.path.join(DATA_DIR, "state")             # 진행 상태(방문한 puuid, 수집한 matchId 등)
LOG_FILE = os.path.join(DATA_DIR, "collect.log")

# (선택) 유저 프로필 스냅샷 수집용 — riot_collect_profiles.py 전용
# 소환사 레벨/리그포인트 등을 매치 수집과 별개로 유저(puuid) 단위로 추가 수집할 때 씀
PROFILE_DIR = os.path.join(DATA_DIR, "profiles")        # 유저 프로필 JSON 개별 저장 (puuid당 1파일)
PROFILE_LOG_FILE = os.path.join(DATA_DIR, "collect_profiles.log")
PROFILE_CHECKPOINT_EVERY = 100   # 유저 N명 처리할 때마다 진행 로그 출력

# Rate limit (Personal API Key 기준: 20req/1s, 100req/2min)
# 여유를 좀 두고 안전하게 설정 (429를 최대한 피하기 위해)
RATE_LIMIT_SHORT_MAX = 18     # 1초당 최대 요청 수 (한도 20보다 약간 낮게)
RATE_LIMIT_SHORT_WINDOW = 1.0
RATE_LIMIT_LONG_MAX = 95      # 2분당 최대 요청 수 (한도 100보다 약간 낮게)
RATE_LIMIT_LONG_WINDOW = 120.0

CHECKPOINT_EVERY = 25   # 매치 N개 수집할 때마다 진행 상태 저장
