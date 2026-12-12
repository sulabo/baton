#!/usr/bin/env python3
"""site/: 영어판·한국어판(ko/)은 손으로 맞춘 두 벌이다. 요소 id·측정 숫자·서로 가리키는 링크가 갈라지면 실패한다."""
import json
import os
import re
import shutil
import subprocess
import unittest
from html.parser import HTMLParser
from urllib.parse import urljoin

SITE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "site")


def read(*parts):
    with open(os.path.join(SITE, *parts), encoding="utf-8") as f:
        return f.read()


def measured_numbers(page):
    """'지금까지 잰 것' 절의 숫자 집합. 말로 쓴 수(Eleven)와 단위(×·배)는 판마다 달라 숫자만 센다."""
    m = re.search(r'<section class="measured.*?</section>', page, re.S)
    assert m, "measured section not found"
    text = re.sub(r"<[^>]+>", " ", m.group(0))
    return {t.rstrip(",") for t in re.findall(r"\d[\d,]*", text)}  # 문장부호 쉼표('712,')가 숫자에 붙지 않게


class SitePagesTest(unittest.TestCase):
    def setUp(self):
        self.en = read("index.html")
        self.ko = read("ko", "index.html")

    def test_same_element_ids(self):
        ids = lambda p: sorted(re.findall(r'\bid="([^"]+)"', p))
        self.assertEqual(ids(self.en), ids(self.ko))

    def test_same_measured_numbers(self):
        en, ko = measured_numbers(self.en), measured_numbers(self.ko)
        self.assertIn("459", en)  # 숫자를 실제로 뽑고 있는지
        self.assertEqual(en, ko)

    def test_language_links_point_at_each_other(self):
        self.assertIn('<html lang="en">', self.en)
        self.assertIn('<html lang="ko">', self.ko)
        self.assertIn('href="ko/" hreflang="ko"', self.en)
        self.assertIn('href="../" hreflang="en"', self.ko)
        for page in (self.en, self.ko):
            self.assertIn('hreflang="ko" href="https://sulabo.github.io/baton/ko/"', page)

    def test_share_preview_meta(self):
        meta = lambda p, k: re.search(r'<meta (?:property|name)="%s" content="([^"]*)">' % re.escape(k), p).group(1)
        canon = lambda p: re.search(r'<link rel="canonical" href="([^"]+)">', p).group(1)
        # 한국어판은 한국어 카드(소유자 결정 11-27, 1200×630), 영어판은 승인 배너. 메타의 가로세로는 실제 그림과 같아야 한다
        self.assertNotEqual(meta(self.en, "og:image"), meta(self.ko, "og:image"))
        self.assertTrue(meta(self.ko, "og:image").endswith("/og-ko.png"))
        for page in (self.en, self.ko):
            path = os.path.join(SITE, meta(page, "og:image").rsplit("/", 1)[1])
            self.assertTrue(os.path.isfile(path), path)
            with open(path, "rb") as f:
                head = f.read(24)
            self.assertEqual(head[:8], b"\x89PNG\r\n\x1a\n")
            self.assertEqual((int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")),
                             (int(meta(page, "og:image:width")), int(meta(page, "og:image:height"))))
            self.assertEqual(meta(page, "og:url"), canon(page))
            self.assertEqual(meta(page, "twitter:card"), "summary_large_image")


BASE = "https://sulabo.github.io/baton/"
URLS = {"en": BASE, "ko": BASE + "ko/"}
PAGES = {"en": ("index.html",), "ko": ("ko", "index.html")}


class LinkCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []  # (tag, attrs dict)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


def tags_of(page):
    c = LinkCollector()
    c.feed(page)
    c.close()
    return c.tags


class PageParseTest(unittest.TestCase):
    def test_pages_parse_and_json_ld_loads(self):
        for name, page in (("en", read("index.html")), ("ko", read("ko", "index.html"))):
            tags_of(page)  # html.parser가 예외 없이 끝까지 읽는다
            blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
            self.assertGreaterEqual(len(blocks), 1, name)
            for b in blocks:
                json.loads(b)

    def test_same_element_ids(self):
        ids = lambda p: sorted(re.findall(r'\bid="([^"]+)"', p))
        self.assertEqual(ids(read("index.html")), ids(read("ko", "index.html")))

    def test_no_chinese_left_in_site(self):
        for root, _, files in os.walk(SITE):
            for f in files:
                if f.endswith((".html", ".xml", ".txt")):
                    with open(os.path.join(root, f), encoding="utf-8") as fh:
                        text = fh.read()
                    self.assertNotIn("zh" + "-Hans", text, f)  # 리터럴을 쪼개 쓴 건 이 파일이 grep에 걸리지 않게 하려는 것
                    self.assertNotRegex(text, r'(?:href|loc)="?[^"\s<]*z' + 'h/', f)
        self.assertFalse(os.path.exists(os.path.join(SITE, "zh")))


class LanguageLinksTest(unittest.TestCase):
    def test_hreflang_alternates_on_every_page(self):
        want = {"en": BASE, "ko": BASE + "ko/", "x-default": BASE}
        for name, parts in PAGES.items():
            got = {a["hreflang"]: a["href"] for t, a in tags_of(read(*parts)) if t == "link" and a.get("rel") == "alternate"}
            self.assertEqual(got, want, name)

    def test_switcher_links_both_languages_and_marks_current(self):
        for name, parts in PAGES.items():
            page_url = URLS[name]
            tags = tags_of(read(*parts))
            links = [a for t, a in tags if t == "a" and "data-lang" in a]
            for where in ("switcher", "footer"):
                # 같은 두 링크가 스위처와 푸터에 한 번씩(문서 순서: 스위처 먼저)
                chunk = links[:2] if where == "switcher" else links[2:]
                self.assertEqual(len(chunk), 2, (name, where))
                self.assertEqual({urljoin(page_url, a["href"]): a["hreflang"] for a in chunk},
                                 {URLS["en"]: "en", URLS["ko"]: "ko"}, (name, where))
                for a in chunk:
                    self.assertEqual(a["lang"], a["hreflang"])
                current = [a for a in chunk if a.get("aria-current")]
                self.assertEqual([a["hreflang"] for a in current], [name], (name, where))
            self.assertEqual(len(links), 4, name)


def pick_lang_source():
    m = re.search(r"function pickLang\(.*?\n}\n", read("index.html"), re.S)
    assert m, "pickLang not found in site/index.html"
    return m.group(0)


class AutoLanguageTest(unittest.TestCase):
    def test_only_the_root_page_redirects(self):
        self.assertIn("location.replace", read("index.html"))
        for parts in (("ko", "index.html"),):
            self.assertNotIn("location.replace", read(*parts))
            self.assertNotIn("pickLang", read(*parts))

    @unittest.skipUnless(shutil.which("node"), "node가 없어 pickLang 동작 시험을 건너뜀(설치하면 실행된다)")
    def test_pick_lang_cases(self):
        cases = [(["ko-KR", "en"], None, "ko"), (["zh-CN"], None, "en"), (["en-US", "ko"], None, "en"),
                 (["ja"], None, "en"), ([], None, "en"), (["ko-KR"], "en", "en"), (["en"], "ko", "ko"), (["en"], "zh", "en")]
        js = pick_lang_source() + "\nconsole.log(JSON.stringify(%s.map(function (c) { return pickLang(c[0], c[1]); })));" % json.dumps([[c[0], c[1]] for c in cases])
        out = subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), [c[2] for c in cases])


RESEARCH = sorted(d for d in os.listdir(os.path.join(SITE, "research")) if os.path.isfile(os.path.join(SITE, "research", d, "index.html")))


class ResearchPagesTest(unittest.TestCase):
    """research/(영어)와 ko/research/(한국어, 12-03): 같은 보고서 두 판. 목록·사이트맵·llms.txt·hreflang이 보고서를 빠뜨리거나
    링크가 끊기면 실패한다."""

    def pages(self):
        for lang, pre in (("en", ""), ("ko", "ko/")):
            yield lang, pre + "research/", read(*(pre.strip("/").split("/") if pre else []), "research", "index.html")
            for d in RESEARCH:
                yield lang, "%sresearch/%s/" % (pre, d), read(*(pre.strip("/").split("/") if pre else []), "research", d, "index.html")

    def test_reports_found(self):
        self.assertGreaterEqual(len(RESEARCH), 4)  # 0개를 "다 통과"로 읽지 않게
        ko = sorted(d for d in os.listdir(os.path.join(SITE, "ko", "research")) if os.path.isfile(os.path.join(SITE, "ko", "research", d, "index.html")))
        self.assertEqual(ko, RESEARCH)  # 영어 보고서마다 한국어판이 있다

    def test_each_page_has_its_language_canonical_json_ld_and_hreflang_pair(self):
        n = 0
        for lang, path, page in self.pages():
            self.assertIn('<html lang="%s">' % lang, page, path)
            tags = tags_of(page)
            canon = [a["href"] for t, a in tags if t == "link" and a.get("rel") == "canonical"]
            self.assertEqual(canon, [BASE + path], path)
            og = [a["content"] for t, a in tags if t == "meta" and a.get("property") == "og:url"]
            self.assertEqual(og, [BASE + path], path)
            desc = [a.get("content") for t, a in tags if t == "meta" and a.get("name") == "description"]
            self.assertEqual(len(desc), 1, path)
            self.assertGreater(len(desc[0] or ""), 50, path)  # content= 빠진 메타가 두 쪽에 있었다(11-30 검수)
            blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
            self.assertEqual(len(blocks), 1, path)
            ld = json.loads(blocks[0])
            self.assertEqual(ld["url"], BASE + path)
            self.assertEqual(ld["inLanguage"], lang, path)
            self.assertNotIn("<!--WORDMARK-->", page)
            self.assertNotIn("@@", page, path)  # 목록 제목 자리 표시가 남지 않게
            en_path = path[len("ko/"):] if lang == "ko" else path
            alt = {a.get("hreflang"): a.get("href") for t, a in tags if t == "link" and a.get("rel") == "alternate"}
            self.assertEqual(alt, {"en": BASE + en_path, "ko": BASE + "ko/" + en_path, "x-default": BASE + en_path}, path)
            other = [a for t, a in tags if t == "a" and a.get("hreflang") == ("ko" if lang == "en" else "en")]
            self.assertTrue(other, path)  # 머리 영역의 다른 언어 링크
            n += 1
        self.assertEqual(n, 2 * (len(RESEARCH) + 1))

    def test_relative_links_resolve(self):
        n = 0
        for _, path, page in self.pages():
            for t, a in tags_of(page):
                ref = a.get("href") if t in ("a", "link") else a.get("src") if t in ("img", "script") else None
                if not ref or re.match(r"[a-z]+:", ref) or ref.startswith("#"):
                    continue
                target = os.path.normpath(os.path.join(SITE, path, ref.split("#")[0]))
                if os.path.isdir(target):
                    target = os.path.join(target, "index.html")
                self.assertTrue(os.path.isfile(target), (path, ref))
                n += 1
        self.assertGreater(n, 20)  # 링크를 실제로 세고 있는지

    def test_index_sitemap_llms_and_homepages_list_every_report(self):
        hub, hub_ko = read("research", "index.html"), read("ko", "research", "index.html")
        sitemap, llms = read("sitemap.xml"), read("llms.txt")
        for pre in ("", "ko/"):
            self.assertIn("<loc>%s%sresearch/</loc>" % (BASE, pre), sitemap)
        for d in RESEARCH:
            self.assertIn('href="%s/"' % d, hub)
            self.assertIn('href="%s/"' % d, hub_ko)
            for pre in ("", "ko/"):
                self.assertIn("<loc>%s%sresearch/%s/</loc>" % (BASE, pre, d), sitemap)
            self.assertIn("%sresearch/%s/" % (BASE, d), llms)
        self.assertIn("%sko/research/" % BASE, llms)
        self.assertEqual(read("index.html").count('href="research/"'), 3)  # 메뉴·푸터·비용 절 각주
        self.assertEqual(read("ko", "index.html").count('href="research/"'), 3)  # 한국어 홈은 한국어 연구로
        # 2026-12-13: 홈의 숫자는 그 숫자를 낸 보고서로 바로 간다(비용 그래프·약 15% → long-session-cost, 42개 중 41개 → handoff-start).
        for home in (read("index.html"), read("ko", "index.html")):
            self.assertEqual(home.count('href="research/long-session-cost/"'), 2)
            self.assertEqual(home.count('href="research/handoff-start/"'), 1)
        self.assertNotIn("../research/", read("ko", "index.html"))

    def test_hub_tabs_point_at_their_panels_and_reading_entries_at_real_anchors(self):
        # 2026-12-07: 연구 목록은 두 탭(우리 실험 / 함께 읽을 연구). 탭은 스크립트 없이도 그 자리로 가는 링크여야 하고,
        # 읽을거리 항목은 읽을거리 쪽에 실제로 있는 닻만 가리킨다.
        for pre in ((), ("ko",)):
            hub, reading = read(*pre, "research", "index.html"), read(*pre, "research", "reading", "index.html")
            tabs = re.findall(r'<a id="tab-[a-z]+" href="#([a-z]+)"', hub)
            self.assertEqual(tabs, ["ours", "reading"], pre)
            for t in tabs:
                self.assertEqual(hub.count('<section class="panel" id="%s">' % t), 1, (pre, t))
            ours = hub.split('id="ours">')[1].split('id="reading">')[0]
            self.assertEqual(sorted(re.findall(r'class="entry" href="([a-z-]+)/"', ours)), [d for d in RESEARCH if d != "reading"], pre)
            ids = re.findall(r'<h3 id="([a-z0-9-]+)"', reading)
            self.assertGreaterEqual(len(ids), 14, pre)  # 0개를 "다 맞음"으로 읽지 않게
            self.assertEqual(len(set(ids)), len(ids), pre)
            self.assertEqual(re.findall(r'class="entry" href="reading/#([a-z0-9-]+)"', hub), ids, pre)


ROOT = os.path.dirname(SITE)


def doc(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


class ContextRuleDocsTest(unittest.TestCase):
    """맥락 문턱 규칙(2026-11-25)을 설명하는 문서들. 리뷰 11-25에서 빠졌던 조건이 다시 빠지지 않게 본다."""

    def test_site_mentions_the_work_condition_wherever_it_names_the_thresholds(self):
        # 조건은 "마지막 인계서 뒤의 일"(고침·파일을 쓰는 명령·맡긴 일 속 고침) — 리뷰 11-25. 1.0.2부터 그 일이 "그 턴"에 있어야 한다(소유자 결정 11-26)
        for page, num, conds in ((read("index.html"), "250K", ("work since the last handoff", "turn")),
                                 (read("ko", "index.html"), "25만", ("마지막 인계서 뒤에 한 일", "그 턴에"))):
            blocks = re.findall(r"<(?:p|details)[ >].*?</(?:p|details)>", page, re.S)
            hits = [b for b in blocks if num in b]
            self.assertGreaterEqual(len(hits), 2, num)  # 작동 1단계 한 곳 + FAQ 한 곳(v2에서 비용 절의 규칙 문단을 뺐다)
            for b in hits:
                for cond in conds:
                    self.assertIn(cond, b, b[:120])

    def test_small_window_note_in_readme_guide_and_skill(self):
        # 리뷰 11-25: "낮춰라"는 근거가 없다 — 낮출 수는 있지만 그 크기에서 더 싼지는 재지 않았다고 쓴다.
        # 1.0.3: 스킬의 맥락 문턱 설명은 skills/baton/REFERENCE.md로 옮겼다(SKILL.md는 12KB 안의 지시만, 문턱 수를 적지 않는다)
        en_words, ko_words = ("1M-token", "200K window", "wasn't measured", "150K was usually a loss"), ("100만 토큰", "20만 토큰", "재지 않았")
        bads = ("so set `BATON_SPLIT_TOKENS` lower", "낮게 정해 주세요", "더 낮게 정합니다", "낮게 정합니다", "낮춰야")
        for parts, words in ((("README.md",), en_words), (("README.ko.md",), ko_words), (("docs", "GUIDE.md"), en_words),
                             (("docs", "GUIDE.ko.md"), ko_words), (("skills", "baton", "REFERENCE.md"), en_words),
                             (("CHANGELOG.md",), ko_words)):
            text = " ".join(doc(*parts).split())
            for w in words:
                self.assertIn(w, text, parts)
            for bad in bads:
                self.assertNotIn(bad, text, parts)
        skill = " ".join(doc("skills", "baton", "SKILL.md").split())
        for bad in bads:
            self.assertNotIn(bad, skill)
        self.assertNotRegex(skill, r"250K|450K|25만|45만")  # 문턱 수를 말하면 작은 창 단서도 함께 있어야 한다 — 수는 REFERENCE.md에만
        self.assertIn("`REFERENCE.md`", skill)

    def test_current_default_in_concepts_and_north_star(self):
        concept = doc("CONCEPTS.md").split("## 5. 세션 끊기 알림", 1)[1].split("\n## ", 1)[0]
        self.assertIn("BATON_SPLIT_TOKENS=250000,450000", concept)
        self.assertNotIn("기본 `2,3`", concept)
        self.assertIn("2026-11-25부터 호출 맥락 25만·45만 토큰", doc("docs", "NORTH_STAR.md"))

    def test_changelog_gives_denominators_not_most(self):
        entry = doc("CHANGELOG.md").split("## [1.0.1]", 1)[1].split("\n## [", 1)[0]
        self.assertIn("그 크기에 닿은 대화 중 열에 여섯쯤", entry)
        self.assertNotIn("대부분의 대화에서", entry)


class PublicDocsHygieneTest(unittest.TestCase):
    """정리 체크리스트(CONTRIBUTING.md)의 자동 항목. 공개 문서가 움직이는 줄 번호를 가리키거나 철회한 비용 수치를 다시 쓰지 않게 본다."""

    def public_docs(self):
        for name in ("README.md", "README.ko.md", os.path.join("docs", "GUIDE.md"), os.path.join("docs", "GUIDE.ko.md")):
            yield name, doc(name)
        for root, _, files in os.walk(SITE):
            for f in files:
                if f.endswith((".html", ".txt", ".xml")):
                    path = os.path.join(root, f)
                    with open(path, encoding="utf-8") as fh:
                        yield os.path.relpath(path, ROOT), fh.read()

    def test_no_line_links_into_main(self):
        # blob/main/...#L<n>은 그 위 한 줄만 고쳐도 엉뚱한 곳을 가리킨다 — 커밋 해시로 고정한다
        line_link = r"blob/main/[^\"\s)]*#L\d"
        self.assertRegex('href="https://github.com/sulabo/baton/blob/main/docs/x.md#L9"', line_link)  # 양성 대조
        for name, text in self.public_docs():
            self.assertNotRegex(text, line_link, name)

    def test_no_withdrawn_cost_figures(self):
        # 11-30 정정: /cost-check 예시는 계산상 약 15%, 이론상 최대 약 25%. 옛 18–34%·$459–712는 CHANGELOG의 정정 기록에만 남긴다
        withdrawn = r"18(?:\.5)?\s*[–-]\s*34|459\s*[–-]\s*\$?712"
        self.assertRegex(doc("CHANGELOG.md"), withdrawn)  # 양성 대조: 정정 기록에는 남아 있다
        for name, text in self.public_docs():
            self.assertNotRegex(text, withdrawn, name)


if __name__ == "__main__":
    unittest.main()
