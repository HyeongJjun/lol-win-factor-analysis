# -*- coding: utf-8 -*-
"""
Riot API 호출 래퍼: rate limit 준수 + 429/403(키 만료) 자동 처리.
"""
import os
import time
import json
import collections
import requests

import config


def load_api_key():
    if os.path.exists(config.API_KEY_FILE):
        with open(config.API_KEY_FILE, encoding="utf-8") as f:
            key = f.read().strip()
            if key:
                return key
    env_key = os.environ.get("RIOT_API_KEY", "").strip()
    if env_key:
        return env_key
    return None


class RateLimiter:
    """20req/1s, 100req/2min 슬라이딩 윈도우 rate limiter."""

    def __init__(self):
        self.short_hits = collections.deque()
        self.long_hits = collections.deque()

    def wait(self):
        while True:
            now = time.time()
            while self.short_hits and now - self.short_hits[0] > config.RATE_LIMIT_SHORT_WINDOW:
                self.short_hits.popleft()
            while self.long_hits and now - self.long_hits[0] > config.RATE_LIMIT_LONG_WINDOW:
                self.long_hits.popleft()

            if len(self.short_hits) < config.RATE_LIMIT_SHORT_MAX and len(self.long_hits) < config.RATE_LIMIT_LONG_MAX:
                self.short_hits.append(now)
                self.long_hits.append(now)
                return

            wait_short = (config.RATE_LIMIT_SHORT_WINDOW - (now - self.short_hits[0])) if self.short_hits else 0
            wait_long = (config.RATE_LIMIT_LONG_WINDOW - (now - self.long_hits[0])) if self.long_hits else 0
            time.sleep(max(0.05, min(max(wait_short, wait_long), 5.0)))


class RiotClient:
    def __init__(self, logger=print):
        self.limiter = RateLimiter()
        self.session = requests.Session()
        self.log = logger
        self._key = load_api_key()
        if not self._key:
            raise RuntimeError(
                f"API 키를 찾을 수 없습니다. {config.API_KEY_FILE} 파일에 키를 한 줄로 저장하거나 "
                "환경변수 RIOT_API_KEY 를 설정하세요."
            )

    def _headers(self):
        return {"X-Riot-Token": self._key}

    def get(self, url, max_retries=8):
        """키 만료(401/403)는 사용자가 키 파일을 교체할 때까지 대기, 429는 Retry-After만큼 대기."""
        for attempt in range(max_retries):
            self.limiter.wait()
            try:
                resp = self.session.get(url, headers=self._headers(), timeout=15)
            except requests.exceptions.RequestException as e:
                self.log(f"[네트워크 오류] {e} -- 10초 후 재시도")
                time.sleep(10)
                continue

            if resp.status_code == 200:
                return resp.json()

            if resp.status_code == 404:
                return None  # 존재하지 않는 매치/유저 등 -- 정상적인 케이스로 취급

            if resp.status_code == 429:
                retry_after = int(resp.headers.get("Retry-After", "5"))
                self.log(f"[429 rate limit] {retry_after}초 대기")
                time.sleep(retry_after + 1)
                continue

            if resp.status_code in (401, 403):
                self.log(
                    f"\n[!] API 키가 만료/무효한 것 같습니다 (HTTP {resp.status_code}).\n"
                    f"    개발자 포털에서 새 키를 발급받아 {config.API_KEY_FILE} 파일 내용을 "
                    "교체해주세요.\n    30초마다 자동으로 다시 확인합니다 (Ctrl+C로 중단 가능)...\n"
                )
                while True:
                    time.sleep(30)
                    new_key = load_api_key()
                    if new_key and new_key != self._key:
                        self._key = new_key
                        self.log("[+] 새 키 감지, 이어서 진행합니다.")
                        break
                continue

            self.log(f"[경고] 예상치 못한 응답 {resp.status_code}: {resp.text[:200]} -- 5초 후 재시도")
            time.sleep(5)

        self.log(f"[실패] 재시도 초과, 이 요청은 건너뜁니다: {url}")
        return None
