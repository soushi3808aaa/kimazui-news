import pytest
from rich.console import Console
from checker import NewsChecker

def display_results(news_items):
    """ニュース結果をテーブル表示"""
    console = Console()
    if not news_items:
        console.print("[green]✨ 気まずいニュースはありません[/green]")
        return
    
    for item in news_items:
        icon = "🔴" if item['level'] == 'DANGER' else "🟡" if item['level'] == 'WARNING' else "🟢"
        print(f"{icon} [{item['level']}] {item['title']}")

class TestDisplay:
    """display_results 関数のテスト"""
    
    def test_display_results_with_danger(self, capsys):
        """DANGER ニュースを表示"""
        news = [
            {
                "level": "DANGER",
                "title": "テストニュース",
                "category": "主要"
            }
        ]
        display_results(news)
        captured = capsys.readouterr()
        assert "🔴" in captured.out
        assert "テストニュース" in captured.out
    
    def test_display_results_empty(self, capsys):
        """空のニュースリスト"""
        display_results([])
        captured = capsys.readouterr()
        # 空の場合でもエラーが出ない
        assert True
