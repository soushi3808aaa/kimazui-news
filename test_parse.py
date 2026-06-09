import pytest
from unittest.mock import patch, MagicMock
from checker import NewsChecker, AnalysisEngine

def fetch_and_analyze():
    """ニュースを取得・分析"""
    checker = NewsChecker()
    return checker.fetch_news()

class TestParseAndAnalysis:
    """パース・分析機能のテスト"""
    
    def test_fetch_and_analyze_returns_list(self):
        """fetch_and_analyze は リストを返す"""
        with patch('feedparser.parse') as mock_parse:
            mock_feed = MagicMock()
            mock_feed.bozo = False
            mock_feed.entries = []
            mock_parse.return_value = mock_feed
            
            result = fetch_and_analyze()
            assert isinstance(result, list)
    
    def test_analysis_engine_detection(self):
        """分析エンジンが危険キーワードを検出"""
        keywords = {
            'HIGH_RISK_KEYWORDS': ['危険'],
            'MEDIUM_RISK_KEYWORDS': [],
            'LOW_RISK_KEYWORDS': [],
            'SAFE_KEYWORDS': [],
            'EXCLUSION_KEYWORDS': [],
            'MINOR_NEWS_KEYWORDS': [],
            'SAFE_PARENT_WORDS': []
        }
        
        engine = AnalysisEngine(keywords)
        level, hits, reason = engine.check_awkwardness("危険な事件が発生", "")
        
        assert level in ["DANGER", "WARNING"]
        assert '危険' in hits

if __name__ == "__main__":
    pytest.main([__file__, '-v'])
