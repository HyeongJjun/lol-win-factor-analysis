# -*- coding: utf-8 -*-
"""
data/riot_matches_participants.csv (+ 선택: data/riot_user_profiles.csv)
  -> data/riot_features.csv (유저 단위 피처 + churn_7/14/30 타겟)

기획안.md 4절 설계 그대로 구현:
  - Feature Window(최근 90일 중 앞 60일)에서만 모든 피처를 계산
  - Outcome Window(마지막 30일)에서 실제로 복귀했는지로 churn_7/14/30 라벨을 만듦
  - 두 구간을 시간적으로 분리해서 "피처 계산에 쓴 최근 활동 정보가 곧 타�터"가
    되는 데이터 누수를 막음 (T=45는 90일 수집으로는 라벨링 불가 — 우측 절단)

기준 날짜(day 0)는 데이터 전체에서 관측된 마지막 매치 날짜(global_end)입니다.
  - Outcome Window = [global_end - 29, global_end]              (마지막 30일)
  - Feature Window = [global_end - 89, global_end - 30]         (그 앞 60일)

실행:
    python build_features.py
    (data/riot_user_profiles.csv 가 있으면 자동으로 같이 합쳐서 참고용
     profile_* 컬럼을 추가합니다 — 없어도 정상 동작합니다)
"""
import os
import sys
import numpy as np
import pandas as pd

import config

MATCHES_CSV = os.path.join(config.DATA_DIR, "riot_matches_participants.csv")
PROFILES_CSV = os.path.join(config.DATA_DIR, "riot_user_profiles.csv")
OUT_CSV = os.path.join(config.DATA_DIR, "riot_features.csv")

FEATURE_WINDOW_DAYS = 60
OUTCOME_WINDOW_DAYS = 30
WEEKEND_DOWS = {5, 6}  # 토(5), 일(6) -- pandas dayofweek 기준


def load_matches(path=MATCHES_CSV):
    df = pd.read_csv(path)
    if df.empty:
        raise ValueError(f"{path} 에 데이터가 없습니다. 매치 수집/CSV 변환을 먼저 완료해주세요.")
    df["game_date"] = pd.to_datetime(df["game_date"])
    df["win"] = df["win"].astype(str).str.lower().isin(["true", "1", "1.0"])
    return df


def compute_windows(df):
    global_end = df["game_date"].max().normalize()
    outcome_start = global_end - pd.Timedelta(days=OUTCOME_WINDOW_DAYS - 1)
    feature_end = outcome_start - pd.Timedelta(days=1)
    feature_start = feature_end - pd.Timedelta(days=FEATURE_WINDOW_DAYS - 1)
    return feature_start, feature_end, outcome_start, global_end


def per_user_features(fw, feature_end):
    """Feature Window 데이터(fw)만으로 유저(puuid) 단위 피처 계산."""
    rows = []
    for puuid, g in fw.groupby("puuid"):
        g = g.sort_values("game_date")
        dates = g["game_date"].dt.normalize()
        unique_dates = sorted(dates.unique())

        def matches_since(days):
            cutoff = feature_end - pd.Timedelta(days=days - 1)
            return int((dates >= cutoff).sum())

        def active_days_since(days):
            cutoff = feature_end - pd.Timedelta(days=days - 1)
            return int(pd.Series(unique_dates)[pd.Series(unique_dates) >= cutoff].nunique())

        matches_7d = matches_since(7)
        matches_14d = matches_since(14)
        matches_30d = matches_since(30)

        prev7_cutoff_hi = feature_end - pd.Timedelta(days=7)
        prev7_cutoff_lo = feature_end - pd.Timedelta(days=13)
        prev_week_matches = int(((dates >= prev7_cutoff_lo) & (dates <= prev7_cutoff_hi)).sum())
        week_over_week_trend = matches_7d - prev_week_matches

        last_match_date = unique_dates[-1]
        days_since_last_match = int((feature_end - last_match_date).days)

        if len(unique_dates) >= 2:
            gaps = [(unique_dates[i + 1] - unique_dates[i]).days for i in range(len(unique_dates) - 1)]
            longest_gap_days = int(max(gaps))
        else:
            longest_gap_days = np.nan

        weekend_matches = int(dates.dt.dayofweek.isin(WEEKEND_DOWS).sum())
        play_dow_pattern = weekend_matches / len(g) if len(g) else np.nan

        kda_denom = g["deaths"].clip(lower=1)  # 데스 0인 경기 보정(0으로 나누기 방지)
        avg_kda = ((g["kills"] + g["assists"]) / kda_denom).mean()

        rows.append({
            "puuid": puuid,
            # 신규 시계열 피처 7종 (기획안 5절)
            "active_days_7d": active_days_since(7),
            "active_days_14d": active_days_since(14),
            "matches_7d": matches_7d,
            "matches_14d": matches_14d,
            "matches_30d": matches_30d,
            "week_over_week_trend": week_over_week_trend,
            "days_since_last_match": days_since_last_match,
            "longest_gap_days": longest_gap_days,
            "play_dow_pattern": play_dow_pattern,
            # 기존 스타일 경기 내 지표 (Feature Window 내 매치 기준으로 재계산)
            "total_matches_fw": len(g),
            "winrate_fw": g["win"].mean(),
            "avg_kills": g["kills"].mean(),
            "avg_deaths": g["deaths"].mean(),
            "avg_assists": g["assists"].mean(),
            "avg_kda": avg_kda,
            "champion_diversity": g["champion_name"].nunique() / len(g),
            "position_diversity": g["team_position"].nunique(),
            "avg_game_duration_min": (g["game_duration_sec"] / 60).mean(),
            "avg_vision_score": g["vision_score"].mean(),
            "avg_gold_earned": g["gold_earned"].mean(),
            "avg_cs": (g["total_minions_killed"] + g["neutral_minions_killed"]).mean(),
        })
    return pd.DataFrame(rows)


def compute_targets(feat_df, outcome_df, feature_end):
    """Outcome Window에서 실제 복귀 여부로 churn_7/14/30 + 회귀용 days_to_return 계산."""
    first_return = (
        outcome_df.groupby("puuid")["game_date"]
        .min()
        .rename("first_return_date")
        .reset_index()
    )
    feat_df = feat_df.merge(first_return, on="puuid", how="left")

    feat_df["days_to_return"] = (feat_df["first_return_date"] - feature_end).dt.days
    feat_df["censored"] = feat_df["first_return_date"].isna().astype(int)  # 1 = 30일 안에 복귀 안 함(우측 절단)

    feat_df["churn_7"] = ((feat_df["days_to_return"].isna()) | (feat_df["days_to_return"] > 7)).astype(int)
    feat_df["churn_14"] = ((feat_df["days_to_return"].isna()) | (feat_df["days_to_return"] > 14)).astype(int)
    feat_df["churn_30"] = feat_df["censored"]  # Outcome Window(30일) 전체 안에 복귀 안 하면 곧 censored와 동일

    feat_df = feat_df.drop(columns=["first_return_date"])
    return feat_df


def attach_profile(feat_df):
    if not os.path.exists(PROFILES_CSV):
        print(f"(참고) {PROFILES_CSV} 없음 -- 프로필(소환사 레벨/리그포인트) 없이 진행합니다.")
        return feat_df
    prof = pd.read_csv(PROFILES_CSV)
    prof = prof.add_prefix("profile_").rename(columns={"profile_puuid": "puuid"})
    feat_df = feat_df.merge(prof, on="puuid", how="left")
    print(f"프로필 조인 완료: {feat_df['profile_summoner_level'].notna().sum()}/{len(feat_df)}명 매칭됨")
    return feat_df


def run():
    matches = load_matches()
    feature_start, feature_end, outcome_start, global_end = compute_windows(matches)
    print(f"기준 구간 -- Feature Window: {feature_start.date()} ~ {feature_end.date()} "
          f"| Outcome Window: {outcome_start.date()} ~ {global_end.date()}")

    fw = matches[(matches["game_date"] >= feature_start) & (matches["game_date"] <= feature_end)]
    ow = matches[(matches["game_date"] > feature_end) & (matches["game_date"] <= global_end)]
    print(f"Feature Window 매치-참가자 행: {len(fw)} / Outcome Window: {len(ow)}")

    feat_df = per_user_features(fw, feature_end)
    print(f"Feature Window에 매치가 있는 고유 유저 수: {len(feat_df)}명")

    feat_df = compute_targets(feat_df, ow, feature_end)
    feat_df = attach_profile(feat_df)

    for col in ["churn_7", "churn_14", "churn_30"]:
        rate = feat_df[col].mean()
        print(f"{col} 이탈률: {rate:.3f} ({int(feat_df[col].sum())}/{len(feat_df)}명)")

    feat_df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")
    print(f"완료: {OUT_CSV} ({len(feat_df)} rows, {len(feat_df.columns)} columns)")


if __name__ == "__main__":
    try:
        run()
    except FileNotFoundError as e:
        print(f"[오류] 파일을 찾을 수 없습니다: {e}")
        print(f"먼저 riot_build_dataset.py 를 실행해서 {MATCHES_CSV} 를 만들어주세요.")
        sys.exit(1)
