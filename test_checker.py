from rich.console import Console
from rich.table import Table
from checker import NewsChecker

console = Console()

def display_results(news_items):
    """ニュース結果をテーブル表示"""
    if not news_items:
        console.print("[green]✨ 気まずいニュースはありません[/green]")
        return
    
    table = Table(title="📰 検出ニュース")
    table.add_column("レベル", style="bold")
    table.add_column("タイトル")
    table.add_column("ソース")
    table.add_column("理由")
    
    for item in news_items:
        icon = "🔴" if item['level'] == 'DANGER' else "🟡" if item['level'] == 'WARNING' else "🟢"
        source_str = ", ".join(item.get('sources', [item.get('category', 'N/A')]))
        table.add_row(f"{icon} {item['level']}", item['title'], source_str, item.get('reason', ''))
    
    console.print(table)

dummy_news = [
    {
        "category": "主要 (テスト)",
        "title": "有名タレントAとBの不倫が発覚！スクープ映像",
        "summary": "週刊誌の取材により、連ドラで共演中のAさんとBさんがお忍びで混浴を楽しんだあと、ホテルへ向かう様子が明らかになりました。衝撃の事実です。",
        "link": "http://example.com/danger",
        "level": "DANGER",
        "keywords": ["不倫", "ホテル", "混浴"],
        "sources": ["主要 (テスト)"]
    },
    {
        "category": "エンタメ (テスト)",
        "title": "人気アイドル、プライベート写真が流出か",
        "summary": "SNS上で、アイドルXのものと思われる過激な水着姿のキャプチャ画像が拡散され、ファンに衝撃を与えています。",
        "link": "http://example.com/warn",
        "level": "WARNING",
        "keywords": ["水着"],
        "sources": ["エンタメ (テスト)"]
    }
]

if __name__ == "__main__":
    print("=== DUMMY DATA TEST ===")
    display_results(dummy_news)


class TestNotify:
    """notify() メソッドのテスト"""
    
    def test_notify_console_output(self, capsys):
        """notify() がコンソール出力を行う"""
        from checker import StateManager, Notifier
        
        state = StateManager()
        notifier = Notifier(None, None, state)
        
        news_items = [
            {
                "level": "DANGER",
                "title": "テストニュース1",
                "link": "http://test.com/1",
                "reason": "危険キーワード検出",
                "sources": ["テスト1", "テスト2"]
            }
        ]
        
        notifier.notify(news_items)
        captured = capsys.readouterr()
        # テーブルが出力されることを確認
        assert "検出ニュース" in captured.out or "テストニュース1" in captured.out
    
    def test_notify_no_news(self, capsys):
        """notify() でニュースなしの場合"""
        from checker import StateManager, Notifier
        
        state = StateManager()
        notifier = Notifier(None, None, state)
        
        notifier.notify([])
        captured = capsys.readouterr()
        assert "気まずいニュースはありません" in captured.out
    
    def test_notify_adds_to_history(self):
        """notify() が履歴に追加する"""
        from checker import StateManager, Notifier
        
        state = StateManager()
        initial_count = len(state.history.get("sent_titles", []))
        
        notifier = Notifier(None, None, state)
        news_items = [
            {
                "level": "DANGER",
                "title": "ユニークなテストニュース",
                "link": "http://test.com",
                "reason": "テスト",
                "sources": ["テスト"]
            }
        ]
        
        notifier.notify(news_items)
        # 履歴が増えたことを確認
        assert len(state.history.get("sent_titles", [])) > initial_count
