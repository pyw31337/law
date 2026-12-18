"""법조인 보도 제목은 원문 메타데이터에서 정확히 읽고 불완전한 값은 숨긴다."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_archive_web as archive  # noqa: E402


class ArticleTitles(unittest.TestCase):
    def test_metadata_keeps_apostrophes_inside_quoted_content(self):
        title = "장애인 '노동착취·감금' 염전업주 징역 4년 6개월"
        page = f'<meta property="og:title" content="{title}">'
        self.assertEqual(archive._meta_content(page, "og:title"), title)

    def test_name_title_is_used_when_open_graph_title_is_absent(self):
        title = "윤석열 전 대통령, ‘위증 혐의’ 대법원 오늘 선고"
        page = f'<meta name="title" content="{title}">'
        self.assertEqual(archive._meta_content(page, "og:title", "twitter:title", "title"), title)

    def test_declared_legacy_charset_overrides_incorrect_header(self):
        title = "국제신문 실제 기사 제목"
        raw = f'<meta charset="euc-kr"><meta property="og:title" content="{title}">'.encode("euc-kr")
        page = archive._decode_article_page(raw, "utf-8")
        self.assertEqual(archive._meta_content(page, "og:title"), title)

    def test_incomplete_or_placeholder_title_is_not_published(self):
        url = "https://example.com/article"
        self.assertEqual(archive.judge_article({"url": url, "title": "대법,"}, {}), [url, "", "", ""])
        self.assertEqual(
            archive.judge_article({"url": url, "title": "기사 제목 미확인"}, {}),
            [url, "", "", ""],
        )

    def test_source_headline_ellipsis_is_not_treated_as_truncation(self):
        self.assertFalse(archive._title_needs_refresh("'즉석밥 1개' 훔쳤다가 징역 1년 선고받은 男, 이유 보니…"))

    def test_verified_cache_title_replaces_unverified_input(self):
        url = "https://example.com/article"
        cached = [url, "대법, '불법 정치자금 수수' 전 의원 징역형 확정", "뉴스", "2026-11-12"]
        self.assertEqual(
            archive.judge_article({"url": url, "title": "대법,"}, {url: cached}),
            cached,
        )

    def test_published_titles_are_not_placeholders_or_mojibake(self):
        path = Path(__file__).resolve().parents[1] / "data/archive/judges.json"
        for judge in json.loads(path.read_text(encoding="utf-8")):
            for article in judge[3] or []:
                if article[1]:
                    self.assertTrue(archive._is_article_title(article[1]), article)
                    self.assertFalse(archive._title_needs_refresh(article[1]), article)


if __name__ == "__main__":
    unittest.main()
