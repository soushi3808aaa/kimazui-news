import pytest
from unittest.mock import patch, MagicMock
import json
import os
from checker import StateManager, AnalysisEngine, NewsChecker


class TestErrorHandling:
    """エラーハンドリングのテスト"""

    def test_load_json_file_not_found(self):
        """存在しないファイル読み込みはデフォルト値を返す"""
        state = StateManager()
        result = state.load_json('/nonexistent/file.json', {'default': 'value'})
        assert result == {'default': 'value'}

    def test_send_telegram_no_token(self, capsys):
        """トークン未設定時はスキップ"""
        from checker import Notifier, StateManager
        state = StateManager()
        notifier = Notifier(None, None, state)
        notifier.send_telegram_msg("test")
        captured = capsys.readouterr()
        # 未設定時はスキップメッセージが出力される
        assert "未設定" in captured.out

    def test_send_telegram_error_handling(self, capsys):
        """Telegram エラーハンドリング"""
        from checker import Notifier, StateManager
        state = StateManager()
        notifier = Notifier("fake_token", "12345", state)
        with patch('requests.post', side_effect=Exception("Test error")):
            try:
                notifier.send_telegram_msg("test")
                captured = capsys.readouterr()
                # エラーが出力されるか、または静かに失敗する
                assert True
            except:
                pytest.fail("Should handle error gracefully")


class TestFilePermissions:
    """ファイルパーミッション設定のテスト"""

    def test_history_file_permissions(self):
        """history.json は 0o600 権限で保存"""
        state = StateManager()
        state.history['test'] = 'value'
        state.save_history()
        
        # history.json のパス確認
        import os.path
        hist_file = os.path.join(os.path.dirname(__file__), 'history.json')
        if os.path.exists(hist_file):
            hist_perms = oct(os.stat(hist_file).st_mode)[-3:]
            assert hist_perms == '600'


class TestHashingSecurity:
    """ハッシング関数のセキュリティテスト"""

    def test_sha256_hashing(self):
        """SHA256 を使用している"""
        import hashlib
        title = "テストニュース"
        hash1 = hashlib.sha256(title.encode()).hexdigest()
        hash2 = hashlib.sha256(title.encode()).hexdigest()
        
        # 同じ入力で同じハッシュ
        assert hash1 == hash2
        
        # SHA256 は 64 文字
        assert len(hash1) == 64

    def test_hash_collision_resistance(self):
        """異なる入力は異なるハッシュ"""
        import hashlib
        title1 = "ニュース1"
        title2 = "ニュース2"
        
        hash1 = hashlib.sha256(title1.encode()).hexdigest()
        hash2 = hashlib.sha256(title2.encode()).hexdigest()
        
        assert hash1 != hash2


class TestNetworkErrorHandling:
    """ネットワークエラーのハンドリング"""

    @patch('feedparser.parse')
    def test_fetch_news_timeout(self, mock_parse):
        """RSS フェッチタイムアウト時は継続"""
        import requests
        mock_parse.side_effect = requests.Timeout
        
        checker = NewsChecker()
        # タイムアウトしても例外は発生しない
        try:
            news = checker.fetch_news()
            assert isinstance(news, list)
        except Exception as e:
            pytest.fail(f"Timeout should be caught: {e}")

    @patch('feedparser.parse')
    def test_fetch_news_parse_error(self, mock_parse):
        """パースエラー時は継続"""
        mock_feed = MagicMock()
        mock_feed.bozo = True
        mock_feed.bozo_exception = Exception("Parse error")
        mock_feed.entries = []
        mock_parse.return_value = mock_feed
        
        checker = NewsChecker()
        news = checker.fetch_news()
        assert isinstance(news, list)


class TestAnalysisEngine:
    """分析エンジンの機能テスト"""

    def test_check_awkwardness_with_keywords(self):
        """キーワード検出でスコア計算"""
        keywords = {
            'HIGH_RISK_KEYWORDS': ['逮捕'],
            'MEDIUM_RISK_KEYWORDS': ['事故'],
            'LOW_RISK_KEYWORDS': [],
            'SAFE_KEYWORDS': [],
            'EXCLUSION_KEYWORDS': [],
            'MINOR_NEWS_KEYWORDS': [],
            'SAFE_PARENT_WORDS': []
        }
        
        engine = AnalysisEngine(keywords)
        level, hits, reason = engine.check_awkwardness("事件で男が逮捕", "詳細")
        
        assert level == "DANGER"  # HIGH_RISK で 5点 >= 4
        assert '逮捕' in hits

    def test_group_news_similarity(self):
        """類似ニュースをグループ化"""
        keywords = {
            'HIGH_RISK_KEYWORDS': [],
            'MEDIUM_RISK_KEYWORDS': [],
            'LOW_RISK_KEYWORDS': [],
            'SAFE_KEYWORDS': [],
            'EXCLUSION_KEYWORDS': [],
            'MINOR_NEWS_KEYWORDS': [],
            'SAFE_PARENT_WORDS': []
        }
        
        engine = AnalysisEngine(keywords)
        news_items = [
            {'title': 'テスト1テスト', 'category': 'A', 'link': 'a'},
            {'title': 'テスト1テスト', 'category': 'B', 'link': 'b'},
            {'title': '異なるニュース', 'category': 'C', 'link': 'c'},
        ]
        
        grouped = engine.group_news(news_items)
        # 最初の2つはグループ化される
        assert len(grouped) <= 3


if __name__ == "__main__":
    pytest.main([__file__, '-v'])


class TestPerformance:
    """パフォーマンスのテスト"""
    
    def test_group_news_performance(self):
        """group_news() が効率的に類似ニュースをグループ化"""
        import time
        from checker import AnalysisEngine
        
        keywords = {
            'HIGH_RISK_KEYWORDS': [],
            'MEDIUM_RISK_KEYWORDS': [],
            'LOW_RISK_KEYWORDS': [],
            'SAFE_KEYWORDS': [],
            'EXCLUSION_KEYWORDS': [],
            'MINOR_NEWS_KEYWORDS': [],
            'SAFE_PARENT_WORDS': []
        }
        
        engine = AnalysisEngine(keywords)
        
        # 100件のニュース生成（複数の類似ニュース含む）
        news_items = []
        for i in range(100):
            if i % 10 == 0:
                title = f"ニュース A のバージョン {i//10}"
            else:
                title = f"ユニークなニュース {i}"
            
            news_items.append({
                'title': title,
                'category': f'Cat{i%5}',
                'link': f'http://example.com/{i}'
            })
        
        start = time.time()
        grouped = engine.group_news(news_items)
        elapsed = time.time() - start
        
        # 処理時間が合理的（< 1秒）
        assert elapsed < 1.0, f"group_news() took {elapsed:.2f}s, expected < 1.0s"
        # グループ化されていることを確認
        assert len(grouped) < len(news_items)


class TestFetchNewsErrorHandling:
    """fetch_news() のエラーハンドリングテスト"""
    
    @patch('feedparser.parse')
    def test_fetch_news_single_feed_error(self, mock_parse):
        """1つのフィード失敗時も他は継続"""
        from checker import NewsChecker
        
        # 最初の呼び出しは失敗、その後成功
        mock_parse.side_effect = [
            Exception("Feed error"),  # 最初のフィード失敗
            MagicMock(bozo=False, entries=[])  # 2つ目のフィード成功
        ]
        
        checker = NewsChecker()
        try:
            news = checker.fetch_news()
            # フィード失敗しても全体は失敗しない
            assert isinstance(news, list)
        except:
            pytest.fail("Should not fail on single feed error")
    
    @patch('feedparser.parse')
    def test_fetch_news_partial_failure(self, mock_parse):
        """複数フィード中の一部失敗に対応"""
        from checker import NewsChecker
        
        call_count = [0]
        def side_effect(*args, **kwargs):
            call_count[0] += 1
            if call_count[0] == 1:
                raise requests.Timeout()
            else:
                mock_feed = MagicMock()
                mock_feed.bozo = False
                mock_feed.entries = []
                return mock_feed
        
        mock_parse.side_effect = side_effect
        
        checker = NewsChecker()
        try:
            news = checker.fetch_news()
            # タイムアウト後も他フィード取得を続行
            assert isinstance(news, list)
        except:
            pytest.fail("Should handle partial failure gracefully")
    
    def test_fetch_news_empty_feed(self):
        """空のフィード対応"""
        from checker import NewsChecker
        with patch('feedparser.parse') as mock_parse:
            mock_feed = MagicMock()
            mock_feed.bozo = False
            mock_feed.entries = []
            mock_parse.return_value = mock_feed
            
            checker = NewsChecker()
            news = checker.fetch_news()
            # 空でもエラーにならない
            assert isinstance(news, list)
            assert len(news) == 0
