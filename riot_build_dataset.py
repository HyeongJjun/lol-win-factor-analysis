# -*- coding: utf-8 -*-
"""
data/raw_matches/*.json (매치 상세 JSON) -> 참가자 단위 CSV로 변환.

수집이 다 끝나지 않아도(중간에) 실행해서 지금까지 모은 만큼 CSV로 뽑아볼 수 있습니다.
"""
import os
import json
import csv
import glob
import config

OUT_CSV = os.path.join(config.DATA_DIR, "riot_matches_participants.csv")

FIELDS = [
    "match_id", "puuid", "game_date", "game_start_ts", "game_duration_sec",
    "queue_id", "platform_id", "champion_name", "team_position", "win",
    "kills", "deaths", "assists", "champ_level", "total_minions_killed",
    "neutral_minions_killed", "gold_earned", "vision_score",
    "total_damage_dealt_to_champions", "team_id",
]


def rows_from_match(path):
    with open(path, encoding="utf-8") as f:
        m = json.load(f)
    info = m.get("info", {})
    match_id = m.get("metadata", {}).get("matchId", os.path.basename(path)[:-5])

    start_ts = info.get("gameStartTimestamp") or info.get("gameCreation")
    if not start_ts:
        return []
    game_date = None
    try:
        import datetime
        game_date = datetime.datetime.utcfromtimestamp(start_ts / 1000).strftime("%Y-%m-%d")
    except Exception:
        pass

    duration = info.get("gameDuration")
    if duration and duration > 100000:  # 일부 구버전 매치는 gameDuration이 ms 단위로 들어옴 -> 초로 보정
        duration = duration / 1000

    rows = []
    for p in info.get("participants", []):
        rows.append({
            "match_id": match_id,
            "puuid": p.get("puuid"),
            "game_date": game_date,
            "game_start_ts": start_ts,
            "game_duration_sec": duration,
            "queue_id": info.get("queueId"),
            "platform_id": info.get("platformId"),
            "champion_name": p.get("championName"),
            "team_position": p.get("teamPosition") or p.get("individualPosition"),
            "win": p.get("win"),
            "kills": p.get("kills"),
            "deaths": p.get("deaths"),
            "assists": p.get("assists"),
            "champ_level": p.get("champLevel"),
            "total_minions_killed": p.get("totalMinionsKilled"),
            "neutral_minions_killed": p.get("neutralMinionsKilled"),
            "gold_earned": p.get("goldEarned"),
            "vision_score": p.get("visionScore"),
            "total_damage_dealt_to_champions": p.get("totalDamageDealtToChampions"),
            "team_id": p.get("teamId"),
        })
    return rows


def run():
    paths = glob.glob(os.path.join(config.RAW_MATCH_DIR, "*.json"))
    print(f"매치 파일 {len(paths)}개 발견, 변환 시작...")
    n_rows = 0
    with open(OUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for i, p in enumerate(paths):
            try:
                rows = rows_from_match(p)
            except Exception as e:
                print(f"[스킵] {p}: {e}")
                continue
            for r in rows:
                writer.writerow(r)
                n_rows += 1
            if (i + 1) % 2000 == 0:
                print(f"  {i+1}/{len(paths)} 매치 처리 ({n_rows} rows)")
    print(f"완료: {len(paths)}개 매치 -> {n_rows} rows -> {OUT_CSV}")


if __name__ == "__main__":
    run()
