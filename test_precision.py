"""
精度（誤検知抑制）の回帰テスト。

実データ(GitHub Actions / eval_precision.py)で観測された誤検知パターンを固定し、
本物の気まずいニュースは引き続き検出されることを保証する。
"""
import json
import os

import pytest

from checker import AnalysisEngine

KEYWORDS_FILE = os.path.join(os.path.dirname(__file__), "keywords.json")


@pytest.fixture(scope="module")
def engine():
    with open(KEYWORDS_FILE, encoding="utf-8") as f:
        keywords = json.load(f)
    return AnalysisEngine(keywords)


# --- 誤検知してはいけないもの（過去に DANGER/WARNING に化けた実例） ---
FALSE_POSITIVES = [
    ("純正オーディオでは満足できない！ RAV4オーナーがモレル＆DSPで理想の音を追求 by SOUND WAVE", "WAVE 内の AV"),
    ("中町綾、胸元ざっくりドレスで乾杯ショット公開", "ドレス 内の レス"),
    ("スバル最大級の北米SUV 個性的な3列モデル「アセント」導入を検討", "個性的 内の 性的"),
    ("「MacOS 27」で注目した3つの新しい機能 まずはSiri AI 大型アップデート", "アップデート 内の デート"),
    ("慢性的な渋滞解消へ道路整備を推進", "慢性的 内の 性的"),
    ("ワイヤレスイヤホンの新製品が発売", "ワイヤレス 内の レス"),
    ("ダボス会議でDAVOSの経済界が議論", "DAVOS 内の AV"),
]


@pytest.mark.parametrize("title,why", FALSE_POSITIVES)
def test_no_false_positive(engine, title, why):
    level, hits, reason = engine.check_awkwardness(title, summary="", category="テスト")
    assert level == "SAFE", f"誤検知({why}): {level} / {reason}"


# --- 確実に検出すべき本物の気まずいニュース ---
TRUE_POSITIVES = [
    "元AV女優が語る引退の理由",
    "有名タレントAとBの不倫が発覚",
    "歌舞伎町で女子中学生に性的暴行か 容疑者再逮捕",
    "教諭が盗撮で逮捕",
    "セックスレスに悩む夫婦の実態",
]


@pytest.mark.parametrize("title", TRUE_POSITIVES)
def test_true_positive_still_detected(engine, title):
    level, hits, reason = engine.check_awkwardness(title, summary="", category="主要")
    assert level in ("WARNING", "DANGER"), f"見逃し: {level} / {reason}"


def test_av_boundary(engine):
    """AV は単語境界でのみ一致する"""
    # 英単語内は不一致
    assert "AV" not in engine.check_awkwardness("HAVE a nice day", category="主要")[1]
    # 日本語の AV 女優は一致
    assert "AV" in engine.check_awkwardness("AV女優がコメント", category="主要")[1]
