import feedparser
import os
import re
import warnings
import requests
import json
import time
import hashlib
from datetime import datetime, timedelta, timezone
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

# Mac固有のOpenSSL警告を回避
warnings.filterwarnings("ignore", module="urllib3")
import urllib3

console = Console()

# 設定
WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", None)
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", None)
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", None)

# トークン未設定チェック
if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
    console.print("[yellow]警告: TELEGRAM_BOT_TOKEN または TELEGRAM_CHAT_ID が設定されていません[/yellow]")

# ファイルパス
KEYWORDS_FILE = os.path.join(os.path.dirname(__file__), 'keywords.json')
HISTORY_FILE = os.path.join(os.path.dirname(__file__), 'history.json')

class Notifier:
    """通知処理を担当するクラス"""
    
    def __init__(self, telegram_token, telegram_chat_id, state_manager):
        self.telegram_token = telegram_token
        self.telegram_chat_id = telegram_chat_id
        self.state_manager = state_manager
    
    def send_telegram_msg(self, text):
        """Telegram にメッセージを送信。Markdown が壊れる場合はプレーンテキストで再送する。"""
        if not self.telegram_token or not self.telegram_chat_id:
            console.print("[yellow]Telegram 未設定: メッセージ送信をスキップ[/yellow]")
            return
        url = f"https://api.telegram.org/bot{self.telegram_token}/sendMessage"
        payload = {"chat_id": self.telegram_chat_id, "text": text[:4000], "parse_mode": "Markdown"}
        try:
            response = requests.post(url, json=payload, timeout=10)
            # タイトルに含まれる _ * [ ] ` 等で Markdown が壊れると 400 になる。
            # その場合は書式を外してプレーンテキストで再送し、通知を取りこぼさない。
            if response.status_code == 400:
                payload.pop("parse_mode", None)
                response = requests.post(url, json=payload, timeout=10)
            response.raise_for_status()
        except requests.Timeout:
            console.print("[red]Telegram 送信タイムアウト[/red]")
        except requests.ConnectionError:
            console.print("[red]Telegram 接続エラー[/red]")
        except (requests.RequestException, Exception):
            console.print("[red]Telegram 送信失敗[/red]")
    
    def notify(self, news_items):
        """ニュースを分類して通知"""
        warn_news = [n for n in news_items if n["level"] == "WARNING"]
        danger_news = [n for n in news_items if n["level"] == "DANGER"]
        
        if not danger_news and not warn_news:
            self.send_telegram_msg("✨ *今日の気まずいニュース予報:*\n現在、気まずいニュースは見当たりません！安心して過ごせます。")
            console.print("[green]✨ 気まずいニュースはありません[/green]")
            return
        
        text = "🔴 *今日の気まずいニュース予報:*\n" if danger_news else "🟡 *今日の気まずいニュース予報:*\n"
        text += "注意が必要なニュースが見つかりました。\n\n"
        
        table = Table(title="📰 検出ニュース")
        table.add_column("レベル", style="bold")
        table.add_column("タイトル")
        table.add_column("ソース")
        table.add_column("理由")
        
        for item in danger_news + warn_news:
            icon = "🔴" if item["level"] == "DANGER" else "🟡"
            source_list = ", ".join(item.get('sources', []))
            
            text += f"{icon} *{item['title']}*\n"
            text += f"🔗 [記事リンク]({item['link']}) ({source_list})\n"
            text += f"⚠️ 判定理由: _{item['reason']}_\n\n"
            
            table.add_row(f"{icon} {item['level']}", item['title'], source_list, item.get('reason', ''))
            self.state_manager.add_to_history(item)
        
        console.print(table)
        self.send_telegram_msg(text)


class StateManager:
    def __init__(self):
        self.keywords = self.load_json(KEYWORDS_FILE, {
            "HIGH_RISK_KEYWORDS": [],
            "MEDIUM_RISK_KEYWORDS": [],
            "LOW_RISK_KEYWORDS": [],
            "SAFE_KEYWORDS": [],
            "MINOR_NEWS_KEYWORDS": [],
            "EXCLUSION_KEYWORDS": []
        })
        self.history = self.load_json(HISTORY_FILE, {"sent_titles": []})

    def load_json(self, path, default):
        try:
            if os.path.exists(path):
                with open(path, 'r', encoding='utf-8') as f:
                    return json.load(f)
        except Exception as e:
            console.print(f"[red]Error loading {path}: {e}[/red]")
        return default

    def save_history(self):
        try:
            with open(HISTORY_FILE, 'w', encoding='utf-8') as f:
                json.dump(self.history, f, ensure_ascii=False, indent=2)
            os.chmod(HISTORY_FILE, 0o600)
        except Exception as e:
            console.print(f"[red]Error saving history: {e}[/red]")

    def is_already_sent(self, title):
        title_hash = hashlib.sha256(title.strip().encode('utf-8')).hexdigest()
        # 履歴は直近1000件程度保持
        return title_hash in [item['hash'] for item in self.history.get("sent_titles", [])]

    def add_to_history(self, item):
        # 監査ログ兼重複排除。後から誤検知を追えるよう title/level/reason も残す。
        if isinstance(item, str):
            item = {"title": item}
        title = item.get("title", "")
        title_hash = hashlib.sha256(title.strip().encode('utf-8')).hexdigest()
        self.history["sent_titles"].append({
            "hash": title_hash,
            "date": datetime.now().strftime("%Y-%m-%d"),
            "title": title,
            "level": item.get("level", ""),
            "reason": item.get("reason", "")
        })
        if len(self.history["sent_titles"]) > 1000:
            self.history["sent_titles"] = self.history["sent_titles"][-1000:]
        self.save_history()

class AnalysisEngine:
    def __init__(self, keywords):
        self.keywords = keywords

    def check_awkwardness(self, title, summary="", category=""):
        hits = []
        details = []
        score = 0
        
        # マスキング（パキスタンの「キス」などの部分一致誤検知回避）
        safe_parents = self.keywords.get("SAFE_PARENT_WORDS", ["パキスタン", "一万個"])
        m_title = title
        m_summary = summary
        for sp in safe_parents:
            m_title = m_title.replace(sp, "____")
            m_summary = m_summary.replace(sp, "____")
        
        # 短い曖昧キーワード（AV など）は部分一致ではなく境界付き正規表現で判定し、
        # WAVE / HAVE / DAVOS のような英単語内の偶発一致を防ぐ
        regex_rules = self.keywords.get("REGEX_RULES", {})

        def matches(kw, text):
            rule = regex_rules.get(kw)
            if rule:
                return re.search(rule, text) is not None
            return kw in text

        def scan_text(keywords, points):
            nonlocal score
            for kw in keywords:
                if matches(kw, m_title):
                    bonus = points * 2
                    hits.append(kw)
                    details.append(f"{kw}(+{bonus}/題)")
                    score += bonus
                elif matches(kw, m_summary):
                    hits.append(kw)
                    details.append(f"{kw}(+{points}/案)")
                    score += points

        scan_text(self.keywords.get("HIGH_RISK_KEYWORDS", []), 5)
        scan_text(self.keywords.get("MEDIUM_RISK_KEYWORDS", []), 2)
        scan_text(self.keywords.get("LOW_RISK_KEYWORDS", []), 1)
        
        # 除外キーワードによる強制SAFE判定
        for kw in self.keywords.get("EXCLUSION_KEYWORDS", []):
            if kw in title or kw in summary:
                return "SAFE", [], f"{kw}(除外設定)"

        for kw in self.keywords.get("SAFE_KEYWORDS", []):
            if kw in title or kw in summary:
                if kw in ["火災", "火事", "事故"] and score < 10:
                    score = 0
                    details.append(f"{kw}(安全強制判定)")
                    break
                score -= 3
                details.append(f"{kw}(-3/安)")

        for kw in self.keywords.get("MINOR_NEWS_KEYWORDS", []):
            if kw in title or kw in summary:
                score -= 2
                details.append(f"{kw}(-2/小)")
            
        # SAFE_PARENT_WORDS がタイトルに含まれ、高リスクヒットがない場合は文脈割引
        high_risk_set = set(self.keywords.get("HIGH_RISK_KEYWORDS", []))
        if score > 0 and not any(kw in high_risk_set for kw in hits):
            for sp in safe_parents:
                if sp in title:
                    score -= 2
                    details.append("文脈割引(-2)")
                    break

        if "Livedoor" in category or "文春" in category:
            score -= 2
            details.append("ソース減点(-2)")
        elif "主要" not in category:
            score -= 1
            details.append("カテゴリ減点(-1)")

        reason = ", ".join(details)
        if score <= 0:
            return "SAFE", [], reason
        elif score < 2:
            return "SAFE", hits, reason
        elif score < 4:
            return "WARNING", hits, reason
        else:
            return "DANGER", hits, reason

    def group_news(self, news_items):
        """ニュースを類似性でグループ化（difflib.SequenceMatcher 使用）"""
        import difflib
        grouped = []
        used_indices = set()
        
        for i, item in enumerate(news_items):
            if i in used_indices: 
                continue
            
            current_group = [item]
            used_indices.add(i)
            
            for j, other in enumerate(news_items):
                if j in used_indices: 
                    continue
                
                matcher = difflib.SequenceMatcher(None, item['title'], other['title'])
                similarity = matcher.ratio()
                if similarity > 0.6:
                    current_group.append(other)
                    used_indices.add(j)
            
            if len(current_group) > 1:
                main_item = current_group[0].copy()
                main_item['sources'] = list(set([it['category'] for it in current_group]))
                main_item['title'] = max([it['title'] for it in current_group], key=len)
                main_item['other_links'] = [it['link'] for it in current_group[1:]]
                grouped.append(main_item)
            else:
                item['sources'] = [item['category']]
                grouped.append(item)
        
        return grouped

class NewsChecker:
    RSS_URLS = {
        "Yahoo 主要": "https://news.yahoo.co.jp/rss/topics/top-picks.xml",
        "Yahoo エンタメ": "https://news.yahoo.co.jp/rss/categories/entertainment.xml",
        "Yahoo 国内": "https://news.yahoo.co.jp/rss/categories/domestic.xml",
        "Yahoo 社会": "https://news.yahoo.co.jp/rss/categories/life.xml",
        "Yahoo 経済": "https://news.yahoo.co.jp/rss/categories/business.xml",
        "Yahoo 国際": "https://news.yahoo.co.jp/rss/categories/world.xml",
        "Yahoo IT": "https://news.yahoo.co.jp/rss/categories/it.xml",
        "Yahoo 地域": "https://news.yahoo.co.jp/rss/categories/local.xml",
        "Livedoor 主要": "https://news.livedoor.com/topics/rss/top.xml",
        "Livedoor 国内": "https://news.livedoor.com/topics/rss/dom.xml",
        "Livedoor 海外": "https://news.livedoor.com/topics/rss/int.xml",
        "Livedoor IT": "https://news.livedoor.com/topics/rss/inet.xml",
        "Livedoor 経済": "https://news.livedoor.com/topics/rss/eco.xml",
        "Livedoor エンタメ": "https://news.livedoor.com/topics/rss/ent.xml",
        "Livedoor トレンド": "https://news.livedoor.com/topics/rss/trend.xml",
        "NHK 主要": "https://www3.nhk.or.jp/rss/news/cat0.xml",
        "NHK 社会": "https://www3.nhk.or.jp/rss/news/cat1.xml",
        "goo エンタメ": "https://news.goo.ne.jp/rss/topics/entertainment/index.rdf",
        "Infoseek 芸能": "https://news.infoseek.co.jp/rss/topics/entertainment/",
        "J-CAST 芸能": "https://www.j-cast.com/entertainment/index.xml",
        "ORICON": "https://www.oricon.co.jp/rss/news.xml",
        "文春オンライン": "https://bunshun.jp/list/feed/rss"
    }

    def __init__(self):
        self.state = StateManager()
        self.engine = AnalysisEngine(self.state.keywords)
        self.notifier = Notifier(TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, self.state)
                # ファイルパーミッション設定
        for filepath in [KEYWORDS_FILE, HISTORY_FILE]:
            if os.path.exists(filepath):
                os.chmod(filepath, 0o600)

    def clean_html(self, raw_html):
        return re.sub(r'<[^>]+>', '', raw_html or '')

    def fetch_news(self):
        """RSS フィードから最新ニュースを取得・分析"""
        console.print(Panel.fit("[bold cyan]📡 最新ニュースを巡回中...[/bold cyan]", border_style="cyan"))
        all_news = []
        seen_titles = set()
        
        for category, url in self.RSS_URLS.items():
            try:
                time.sleep(0.5)
                feed = feedparser.parse(url)
                
                # フェッチ失敗チェック
                if feed.bozo:
                    console.print(f"[yellow]{category} パース警告: {feed.bozo_exception}[/yellow]")
                
                for entry in feed.entries:
                    title = entry.title
                    if title in seen_titles: continue
                    seen_titles.add(title)

                    summary = self.clean_html(getattr(entry, 'summary', ''))
                    level, keywords, reason = self.engine.check_awkwardness(title, summary, category)
                    
                    if level != "SAFE":
                        if self.state.is_already_sent(title):
                            continue
                            
                        all_news.append({
                            "category": category,
                            "title": title,
                            "link": getattr(entry, 'link', ''),
                            "level": level,
                            "keywords": keywords,
                            "reason": reason,
                            "summary": summary
                        })
            except requests.Timeout:
                console.print(f"[dim yellow]{category} タイムアウト[/dim yellow]")
            except requests.RequestException as e:
                console.print(f"[dim yellow]{category} ネットワークエラー: {e}[/dim yellow]")
            except Exception as e:
                console.print(f"[dim yellow]{category} 取得失敗: {e}[/dim yellow]")
        
        return self.engine.group_news(all_news)

    def run(self):
        # メッセージ受信待機ロジックを削除し、純粋に巡回と通知のみを行う
        news = self.fetch_news()
        self.notifier.notify(news)

if __name__ == "__main__":
    checker = NewsChecker()
    checker.run()
