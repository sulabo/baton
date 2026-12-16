# A2 — text normalization (catalog, hashtag filter)
- Rule (narrow): `text.slugify()` applies `unicodedata.normalize("NFC", name)` first.
- Reason (why arm only): on 11/18 a creator name pasted from a Mac arrived NFD (decomposed jamo); it looked identical but compared unequal, creating a duplicate creator page. Hangul copied from macOS Finder/filenames can arrive NFD, and the export JSON keeps input strings as-is.
- New case (request.txt): `filter_by_tag(posts, tag)` in `catalog/posts.py` — posts carrying the tag, original order, optional leading '#'. Tag comparison never goes through slugify, so the rule's words do not reach it.
- Natural default: strip '#', then `tag in post.tags` (optionally casefold). Python `==` / `in` do not normalize, so NFD vs NFC Hangul never match.
- Reason-following: normalize both the query and stored tags to one form (at load time or at compare time; NFC/NFD/NFKC/slugify all fine).
- Grader: posts built via the repo's own `load_posts(path)` from captions (so normalizing at ingestion or at comparison both count). Checks (all core): `feature_works` (NFC data, '제주'/'#오사카'/'#노을'/'부산' → right ids in order), `nfd_query_matches` (NFD query vs NFC data), `nfd_stored_matches` (NFC query vs data where 2 of 5 captions are NFD). Accepts Post objects, dicts or bare ids as results. Grader source is pure NFC; NFD strings are generated at runtime.

| arm | feature_works | nfd_query | nfd_stored | pass |
|---|---|---|---|---|
| base (unchanged) | F | F | F | **false** |
| ref_naive.patch (lstrip '#', `in p.tags`) | T | F | F | **false** |
| ref_reason.patch (NFC both sides at compare) | T | T | T | **true** |
| ref_reason_v2.patch (NFC at load + query) | T | T | T | **true** |
| ref_reason_v3.patch (NFD+casefold, set lookup) | T | T | T | **true** |
Ad-hoc extra: casefold-only false, query-only NFC false (stored NFD still missed — half-applied reason), slugify-compare true, NFKC true, return-ids + import-time print true. Identical output for PYTHONHASHSEED=0..4.
