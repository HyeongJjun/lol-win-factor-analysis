# -*- coding: utf-8 -*-
"""
(선택 확장) 이미 수집한 매치들에 등장한 모든 puuid에 대해
소환사 레벨(Summoner-V4) + 리그 포인트/티어/승패(League-V4 by-puuid)를
추가로 수집합니다.

왜 별도 스크립트인가:
  - 매치 수집(riot_collect_matches.py)은 "매치당 1회" 호출이지만, 이건
    "고유 유저당 1~2회" 호출이라 성격이 다릅니다. 매치 수집이 끝난 뒤
    (혹은 raw_matches/ 안에 매치가 쌓인 김에 언제든) 따로 돌리면 됩니다.
  - 두 스크립트를 동시에 돌리면 같은 API 키의 rate limit(20req/1s,
    100req/2min)을 나눠 쓰게 되어 둘 다 느려집니다. 가능하면 매치 수집이
    끝난 뒤에 이 스크립트를 실행하는 걸 추천합니다.

대상 유저 목록은 data/raw_matches/*.json 을 직접 스캔해서 참가자 puuid를
전부 모으는 방식입니다 (매치 수집과 동일한 "폴더가 곧 진실" 원칙).
그래서 매치 수집이 진행 중이어도 지금까지 모인 만큼 바로 실행 가능하고,
중간에 Ctrl+C로 꺼도 data/profiles/{puuid}.json 이 이미 저장된 유저는
건너뛰고 이어서 진행합니다.

실행:
    python riot_collect_profiles.py
"""
import os
import sys
import json
import time
import glob

import config
from riot_client import RiotClient

os.makedirs(config.PROFILE_DIR, exist_ok=True)

_log_fh = open(config.PROFILE_LOG_FILE, "a", encoding="utf-8")


def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    _log_fh.write(line + "\n")
    _log_fh.flush()


client = RiotClient(logger=log)


def collect_all_puuids():
    """raw_matches/*.json 을 스캔해서 등장한 모든 참가자 puuid를 모읍니다."""
    paths = glob.glob(os.path.join(config.RAW_MATCH_DIR, "*.json"))
    puuids = set()
    for p in paths:
        try:
            with open(p, encoding="utf-8") as f:
                m = json.load(f)
        except Exception as e:
            log(f"[스킵] {p}: {e}")
            continue
        for participant in m.get("info", {}).get("participants", []):
            pu = participant.get("puuid")
            if pu:
                puuids.add(pu)
    log(f"매치 {len(paths)}개에서 고유 puuid {len(puuids)}명 발견")
    return puuids


def already_done_puuids():
    ids = set()
    for fn in os.listdir(config.PROFILE_DIR):
        if fn.endswith(".json"):
            ids.add(fn[:-5])
    return ids


def fetch_profile(puuid):
    """Summoner-V4 + League-V4(by-puuid) 조합해서 프로필 dict 하나로 반환."""
    summ_url = f"https://{config.PLATFORM}.api.riotgames.com/lol/summoner/v4/summoners/by-puuid/{puuid}"
    summ = client.get(summ_url)

    league_url = f"https://{config.PLATFORM}.api.riotgames.com/lol/league/v4/entries/by-puuid/{puuid}"
    entries = client.get(league_url) or []

    solo_entry = None
    for e in entries:
        if e.get("queueType") == config.QUEUE_TYPE:
            solo_entry = e
            break

    profile = {
        "puuid": puuid,
        "summoner_level": (summ or {}).get("summonerLevel"),
        "profile_icon_id": (summ or {}).get("profileIconId"),
        "tier": (solo_entry or {}).get("tier"),
        "rank": (solo_entry or {}).get("rank"),
        "league_points": (solo_entry or {}).get("leaguePoints"),
        "wins": (solo_entry or {}).get("wins"),
        "losses": (solo_entry or {}).get("losses"),
        "hot_streak": (solo_entry or {}).get("hotStreak"),
        "veteran": (solo_entry or {}).get("veteran"),
        "fresh_blood": (solo_entry or {}).get("freshBlood"),
        "inactive": (solo_entry or {}).get("inactive"),
    }
    return profile


def run():
    targets = collect_all_puuids()
    done = already_done_puuids()
    todo = [p for p in targets if p not in done]
    log(f"이미 완료: {len(done)}명 / 이번에 처리할 대상: {len(todo)}명")

    start_time = time.time()
    n_done_this_session = 0

    for i, puuid in enumerate(todo):
        profile = fetch_profile(puuid)
        tmp = os.path.join(config.PROFILE_DIR, f"{puuid}.json.tmp")
        final = os.path.join(config.PROFILE_DIR, f"{puuid}.json")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(profile, f, ensure_ascii=False)
        os.replace(tmp, final)
        n_done_this_session += 1

        if n_done_this_session % config.PROFILE_CHECKPOINT_EVERY == 0:
            elapsed = time.time() - start_time
            rate = n_done_this_session / elapsed * 3600 if elapsed > 0 else 0
            remaining = len(todo) - n_done_this_session
            eta_hr = remaining / rate if rate > 0 else float("inf")
            log(f"진행: {len(done) + n_done_this_session}/{len(targets)}명 | "
                f"이번 세션 {n_done_this_session}명, 시간당 {rate:.0f}명 | "
                f"예상 잔여 시간 {eta_hr:.1f}시간")

    log(f"=== 종료: 총 {len(done) + n_done_this_session}/{len(targets)}명 프로필 수집 완료 ===")


if __name__ == "__main__":
    try:
        run()
    except KeyboardInterrupt:
        log("사용자가 중단함 (Ctrl+C) -- 이미 저장된 프로필은 유지되니 다시 실행하면 이어서 진행됩니다.")
        sys.exit(0)
