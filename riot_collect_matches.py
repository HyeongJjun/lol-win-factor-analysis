# -*- coding: utf-8 -*-
"""
한국 서버(KR) 솔로랭크 매치를 스노우볼 샘플링으로 수집합니다.

절차:
  1) 아이언~챌린저 전 티어에서 시드 플레이어를 고르게 뽑음 (티어 편향 방지)
  2) 시드 플레이어들의 최근 90일 매치 목록을 가져오고, 매치 상세를 저장
  3) 매치 참가자(puuid)를 새로운 시드로 추가해 계속 확장 (BFS)
  4) 목표 매치 수(TARGET_MATCHES)에 도달하거나 큐가 빌 때까지 반복

중단되면 --resume 없이 그냥 다시 실행해도 됩니다: data/raw_matches/ 에 이미 저장된
매치와 data/state/ 의 방문 기록을 읽어서 자동으로 이어서 진행합니다.
"""
import os
import sys
import json
import time
import random
from collections import deque

import config
from riot_client import RiotClient

os.makedirs(config.RAW_MATCH_DIR, exist_ok=True)
os.makedirs(config.STATE_DIR, exist_ok=True)

VISITED_PUUID_FILE = os.path.join(config.STATE_DIR, "visited_puuids.json")
QUEUE_FILE = os.path.join(config.STATE_DIR, "queue.json")

_log_fh = open(config.LOG_FILE, "a", encoding="utf-8")


def log(msg):
    line = f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    _log_fh.write(line + "\n")
    _log_fh.flush()


client = RiotClient(logger=log)


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(tmp, path)


def already_collected_match_ids():
    """raw_matches 폴더를 직접 스캔 -- 이게 진짜 진실의 source. 상태 파일이 없어도 복구 가능."""
    ids = set()
    for fn in os.listdir(config.RAW_MATCH_DIR):
        if fn.endswith(".json"):
            ids.add(fn[:-5])
    return ids


# ---------- 1) 티어 다양성 시드 수집 ----------
def collect_seed_puuids():
    seeds = []

    for tier in config.APEX_TIERS:
        if tier == "CHALLENGER":
            url = f"https://{config.PLATFORM}.api.riotgames.com/lol/league/v4/challengerleagues/by-queue/{config.QUEUE_TYPE}"
        elif tier == "GRANDMASTER":
            url = f"https://{config.PLATFORM}.api.riotgames.com/lol/league/v4/grandmasterleagues/by-queue/{config.QUEUE_TYPE}"
        else:
            url = f"https://{config.PLATFORM}.api.riotgames.com/lol/league/v4/masterleagues/by-queue/{config.QUEUE_TYPE}"
        data = client.get(url)
        if not data:
            continue
        entries = data.get("entries", [])
        random.shuffle(entries)
        for e in entries[: config.SEED_PER_BUCKET]:
            puuid = e.get("puuid")
            if puuid:
                seeds.append(puuid)
        log(f"시드 확보: {tier} -> {min(len(entries), config.SEED_PER_BUCKET)}명 (누적 {len(seeds)})")

    for tier in config.NORMAL_TIERS:
        for div in config.DIVISIONS:
            page = 1
            url = (f"https://{config.PLATFORM}.api.riotgames.com/lol/league/v4/entries/"
                   f"{config.QUEUE_TYPE}/{tier}/{div}?page={page}")
            data = client.get(url)
            if not data:
                continue
            random.shuffle(data)
            for e in data[: config.SEED_PER_BUCKET]:
                puuid = e.get("puuid")
                if puuid:
                    seeds.append(puuid)
            log(f"시드 확보: {tier} {div} -> {min(len(data), config.SEED_PER_BUCKET)}명 (누적 {len(seeds)})")

    seeds = list(dict.fromkeys(seeds))  # 중복 제거, 순서 유지
    log(f"=== 시드 수집 완료: 총 {len(seeds)}명 ===")
    return seeds


# ---------- 2) 매치 수집 (BFS 스노우볼) ----------
def run():
    collected = already_collected_match_ids()
    log(f"기존에 수집된 매치: {len(collected)}개 (이어서 진행)")

    visited_puuids = set(load_json(VISITED_PUUID_FILE, []))
    queue = deque(load_json(QUEUE_FILE, []))

    if not queue and not visited_puuids:
        seeds = collect_seed_puuids()
        queue = deque(seeds)

    start_time = time.time() - 1e-6
    start_collected = len(collected)
    end_ts_sec = int(time.time())
    start_ts_sec = end_ts_sec - config.DAYS_BACK * 86400

    since_checkpoint = 0

    while queue and len(collected) < config.TARGET_MATCHES:
        puuid = queue.popleft()
        if puuid in visited_puuids:
            continue
        visited_puuids.add(puuid)

        start = 0
        new_match_ids = []
        while True:
            url = (f"https://{config.REGION}.api.riotgames.com/lol/match/v5/matches/by-puuid/{puuid}/ids"
                   f"?queue=420&type=ranked&startTime={start_ts_sec}&endTime={end_ts_sec}"
                   f"&start={start}&count=100")
            ids = client.get(url)
            if not ids:
                break
            new_match_ids.extend(ids)
            if len(ids) < 100:
                break
            start += 100
            if start >= 1000:  # 한 유저당 과도한 페이지네이션 방지 (안전장치)
                break

        for mid in new_match_ids:
            if mid in collected or len(collected) >= config.TARGET_MATCHES:
                continue
            detail_url = f"https://{config.REGION}.api.riotgames.com/lol/match/v5/matches/{mid}"
            detail = client.get(detail_url)
            if not detail:
                continue

            with open(os.path.join(config.RAW_MATCH_DIR, f"{mid}.json"), "w", encoding="utf-8") as f:
                json.dump(detail, f, ensure_ascii=False)
            collected.add(mid)
            since_checkpoint += 1

            for p in detail.get("info", {}).get("participants", []):
                pu = p.get("puuid")
                if pu and pu not in visited_puuids:
                    queue.append(pu)

            if since_checkpoint >= config.CHECKPOINT_EVERY:
                save_json(VISITED_PUUID_FILE, list(visited_puuids))
                save_json(QUEUE_FILE, list(queue))
                since_checkpoint = 0
                elapsed = time.time() - start_time
                done = len(collected) - start_collected
                rate = done / elapsed * 3600 if elapsed > 0 else 0
                remaining = config.TARGET_MATCHES - len(collected)
                eta_hr = remaining / rate if rate > 0 else float("inf")
                log(f"진행: {len(collected)}/{config.TARGET_MATCHES} 매치 | "
                    f"이번 세션 {done}건, 시간당 {rate:.0f}건 | 큐 {len(queue)}명 대기 | "
                    f"예상 잔여 시간 {eta_hr:.1f}시간")

        if len(collected) >= config.TARGET_MATCHES:
            break

    save_json(VISITED_PUUID_FILE, list(visited_puuids))
    save_json(QUEUE_FILE, list(queue))
    log(f"=== 종료: 총 {len(collected)}개 매치 수집 (목표 {config.TARGET_MATCHES}) ===")


if __name__ == "__main__":
    try:
        run()
    except KeyboardInterrupt:
        log("사용자가 중단함 (Ctrl+C) -- 상태는 저장되어 있으니 다시 실행하면 이어서 진행됩니다.")
        sys.exit(0)
