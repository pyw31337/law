"""표시 정제 계약 — 안내성 결측 문구는 슬롯을 숨기고(법안 소관부처 등), 외부 뉴스 사진은 포털 축소본으로 받는다.

- 결측 표준: lets docs/DATA_DISPLAY_STANDARD.md §1 (결측 숨김이 기본)
- 대상: js/law-common.js (hasText) · js/bills.js · js/statutes.js · js/hero.js
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def js(name):
    return (ROOT / "js" / name).read_text(encoding="utf-8")


class MissingTextGuard(unittest.TestCase):
    def test_hastext_is_exported(self):
        src = js("law-common.js")
        self.assertRegex(src, r"function hasText\(v\)")
        self.assertRegex(src, r"TYPE_IC, hasText,")

    def test_bills_hide_missing_ministry(self):
        src = js("bills.js")
        self.assertIn("const { $, esc, ic, tip, fmtN, dotDate, json, hasText } = L;", src)
        # 목록 배지: '소관부처 확인 불가'를 그대로 내보내지 않고 정부 표시로 대신한다
        self.assertIn("const org = hasText(ministry) ? ministry : (hasText(gov) ? gov : '');", src)
        self.assertNotIn("ministry || gov", src)
        # 상세 모달: 결측 문구는 값이 아니다
        self.assertIn("const ministry = hasText(ministryRaw) ? ministryRaw : '';", src)
        self.assertIn(".filter(x => hasText(x[1]))", src)
        # 부처 필터에 결측 문구가 선택지로 오르지 않는다
        self.assertIn(".map(m => m.m).filter(hasText).slice(0, 24)", src)

    def test_statutes_hide_missing_ministry(self):
        src = js("statutes.js")
        self.assertIn("hasText(law.ministry)", src)

    @unittest.skipUnless(shutil.which("node"), "node 없음 — JS 판정 생략")
    def test_hastext_behaviour(self):
        src = js("law-common.js")
        lines = re.search(r"(const MISSING_EXACT = .*?\n\s*const MISSING_TAIL = .*?\n\s*function hasText\(v\) \{[^\n]*\})", src, re.S)
        self.assertIsNotNone(lines, "hasText 정의를 찾지 못함")
        probe = (
            lines.group(1)
            + "\nconst cases=[['소관부처 확인 불가',false],['장관 재임기록 범위 밖 — 확인 불가',false],"
            "['미확인',false],['확인 필요',false],['—',false],['',false],['국토교통부',true],"
            "['법무부',true],['제22대 국회',true]];"
            "let bad=0;for(const [v,want] of cases){if(hasText(v)!==want){bad++;console.error(v,hasText(v));}}"
            "console.log(JSON.stringify({bad}));"
        )
        out = subprocess.run(["node", "-e", probe], capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(json.loads(out)["bad"], 0)


class HeroNewsImages(unittest.TestCase):
    def test_naver_news_images_use_small_variants(self):
        src = js("hero.js")
        self.assertIn("NAVER_IMG = /^https:\\/\\/imgnews\\.pstatic\\.net\\//", src)
        # 슬라이드는 화면 폭에 맞는 축소본 하나만(srcset 480/800/1200), 탭 썸네일도 같은 후보 URL 을 쓴다(요청 1번)
        self.assertIn("u.searchParams.set('type', 'w' + w)", src)
        self.assertIn("img.srcset = `${s480} 480w, ${s800} 800w, ${s1200} 1200w`", src)
        self.assertIn("setSrc(img, x.image);", src)
        self.assertIn("setSrc(thumb, x.image);", src)
        # 축소본이 열리지 않으면 원본으로 되돌린다(깨지는 URL 방지)
        self.assertIn("function fallbackToOriginal(img, original)", src)
        # 다른 도메인(연합·매경·다음 등)은 URL 을 건드리지 않는다
        self.assertIn("if (!NAVER_IMG.test(url)) return null;", src)
        # 외부 뉴스 사진은 모두 lazy + async decoding
        self.assertIn("img.decoding = 'async';", src)
        self.assertIn("thumb.decoding = 'async';", src)
        self.assertIn("img.loading = 'lazy';", src)


if __name__ == "__main__":
    unittest.main()
