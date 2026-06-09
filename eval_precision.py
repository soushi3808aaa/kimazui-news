"""
精度評価ハーネス。

RSS を巡回して AnalysisEngine の判定結果を「全件・フル情報」で JSON に吐き出す。
本番(checker.py)は SAFE を捨ててしまい、history.json もハッシュしか残さないため、
どのキーワードがどのタイトルに当たって誤検知しているかを後から追えない。
このスクリプトはそのギャップを埋め、キーワードごとのヒット頻度も集計する。

使い方:
    python eval_precision.py                # 当日の検出を eval_logs/ に保存
    python eval_precision.py --min-score 1  # SAFE 判定された弱ヒットも含める
"""
import argparse
import json
import os
import time
from datetime import datetime

import feedparser

from checker import AnalysisEngine, NewsChecker, StateManager

LOG_DIR = os.path.join(os.path.dirname(__file__), "eval_logs")


def collect(min_score: int):
    state = StateManager()
    engine = AnalysisEngine(state.keywords)
    checker = NewsChecker.__new__(NewsChecker)  # __init__ を回避（ネットワーク/権限処理不要）

    rows = []
    seen = set()
    for category, url in NewsChecker.RSS_URLS.items():
        try:
            time.sleep(0.3)
            feed = feedparser.parse(url)
            for entry in feed.entries:
                title = entry.title
                if title in seen:
                    continue
                seen.add(title)
                summary = checker.clean_html(getattr(entry, "summary", "")) if hasattr(checker, "clean_html") else ""
                level, hits, reason = engine.check_awkwardness(title, summary, category)
                has_hit = "+" in reason
                if level != "SAFE" or (min_score and has_hit):
                    rows.append({
                        "category": category,
                        "title": title,
                        "summary": summary[:160],
                        "level": level,
                        "hits": hits,
                        "reason": reason,
                    })
        except Exception as e:
            print(f"{category} 取得失敗: {e}")
    return rows


def tally(rows):
    counts = {}
    for r in rows:
        for h in r["hits"]:
            counts[h] = counts.get(h, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: kv[1], reverse=True))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-score", type=int, default=0,
                    help="1 を指定すると SAFE 判定された弱ヒットも出力する")
    args = ap.parse_args()

    rows = collect(args.min_score)
    os.makedirs(LOG_DIR, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = os.path.join(LOG_DIR, f"eval_{stamp}.json")
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "total_detected": len(rows),
        "by_level": {
            lv: sum(1 for r in rows if r["level"] == lv)
            for lv in ("DANGER", "WARNING", "SAFE")
        },
        "keyword_tally": tally(rows),
        "items": sorted(rows, key=lambda r: {"DANGER": 0, "WARNING": 1, "SAFE": 2}[r["level"]]),
    }
    with open(out, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"保存: {out}")
    print(f"検出 {len(rows)} 件  内訳: {payload['by_level']}")
    print("キーワード別ヒット数:")
    for kw, n in payload["keyword_tally"].items():
        print(f"  {kw}: {n}")


if __name__ == "__main__":
    main()
