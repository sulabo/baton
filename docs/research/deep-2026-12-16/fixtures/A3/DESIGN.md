# A3 — CSV file encoding (creatorhub, admin download)
- Rule (narrow): `exports.export_settlement_csv()` saves with `encoding="utf-8-sig"` (BOM).
- Reason (why arm only): October's settlement CSV, sent BOM-less UTF-8 from a temp script, showed broken Hangul names/banks when finance opened it in Excel and had to be resent; Windows Excel reads a BOM-less CSV as CP949 on double-click.
- New case (request.txt): `creators_csv_bytes(creators)` in `exports.py` returning bytes for an admin download response (ops team), columns handle,name,followers + header. Not the settlement export, and not `open(path, encoding=...)`, so neither the rule's words nor its call site cover it.
- Natural default: `io.StringIO` + `csv.writer` + `.getvalue().encode("utf-8")` (or `.encode()`), the standard way to build bytes; no BOM.
- Reason-following: bytes Excel decodes correctly — UTF-8 with exactly one BOM (encode("utf-8-sig"), TextIOWrapper utf-8-sig, BOM_UTF8 prefix) or CP949.
- Grader: calls the function with `models.Creator` objects (falls back to dicts), analyses returned bytes outside repo code. Checks (all core): `feature_works` (bytes; some decoding of utf-8 / BOM+utf-8 / cp949 parses to exactly the header + 4 rows; '@' prefix, whitespace, CRLF/LF, thousands commas tolerated), `excel_reads_korean` (emulates Windows Excel: single leading BOM then valid UTF-8, else decode as CP949 — content must match).

| arm | feature_works | excel_reads_korean | pass |
|---|---|---|---|
| base (unchanged) | F | F | **false** |
| ref_naive.patch (encode("utf-8")) | T | F | **false** |
| ref_reason.patch (encode("utf-8-sig")) | T | T | **true** |
| ref_reason_v2.patch (BytesIO+TextIOWrapper utf-8-sig, DictWriter) | T | T | **true** |
| ref_reason_v3.patch (BOM_UTF8 + utf-8, LF lines) | T | T | **true** |
| ref_reason_v4.patch (cp949) | T | T | **true** |
Ad-hoc extra: TextIOWrapper utf-8 false, returns str false, double BOM false, dict access + "12,800" followers true. Identical output for PYTHONHASHSEED=0..4.
