# -*- coding: utf-8 -*-
"""
data/profiles/*.json (유저 프로필 스냅샷) -> data/riot_user_profiles.csv 로 변환.

riot_collect_profiles.py 로 모은 유저 단위 프로필(소환사 레벨, 티어, 리그
포인트, 승/패 등)을 하나의 CSV로 합칩니다. riot_matches_participants.csv와
puuid 컬럼으로 조인해서 쓰면 됩니다.

수집이 다 끝나지 않아도(중간에) 실행해서 지금까지 모은 만큼 CSV로 뽑아볼 수 있습니다.
"""
import os
import json
import csv
import glob
import config

OUT_CSV = os.path.join(config.DATA_DIR, "riot_user_profiles.csv")

FIELDS = [
    "puuid", "summoner_level", "profile_icon_id", "tier", "rank",
    "league_points", "wins", "losses", "hot_streak", "veteran",
    "fresh_blood", "inactive",
]


def run():
    paths = glob.glob(os.path.join(config.PROFILE_DIR, "*.json"))
    print(f"프로필 파일 {len(paths)}개 발견, 변환 시작...")
    n_rows = 0
    with open(OUT_CSV, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for i, p in enumerate(paths):
            try:
                with open(p, encoding="utf-8") as pf:
                    profile = json.load(pf)
            except Exception as e:
                print(f"[스킵] {p}: {e}")
                continue
            writer.writerow({k: profile.get(k) for k in FIELDS})
            n_rows += 1
            if (i + 1) % 5000 == 0:
                print(f"  {i+1}/{len(paths)} 처리")
    print(f"완료: {n_rows} rows -> {OUT_CSV}")


if __name__ == "__main__":
    run()
