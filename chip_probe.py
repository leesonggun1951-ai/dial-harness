# 261201 시험용: 깃허브에서 대만 재정부 수출 표와 증권거래소 월매출을 받을 수 있는지, 표 구성이 어떤지 본다.
# 결과는 docs/chip_probe.json 에 남긴다. 시험이 끝나면 지운다.
import json, io, datetime, urllib.request, urllib.parse
import openpyxl

UA = {"User-Agent": "Mozilla/5.0"}
out = {"시각": datetime.datetime.utcnow().isoformat() + "Z", "재정부": {}, "증권거래소": {}}

def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.status, r.read()

for ym in ["11510", "11509"]:
    for n in range(1, 18):
        url = "https://service.mof.gov.tw/public/Data/statistic/trade/news/%s/%s" % (ym, urllib.parse.quote("表%d.xlsx" % n))
        key = "%s/표%d" % (ym, n)
        try:
            st, b = get(url)
            wb = openpyxl.load_workbook(io.BytesIO(b), data_only=True)
            sheets = {}
            for ws in wb.worksheets[:2]:
                rows = []
                for row in ws.iter_rows(min_row=1, max_row=70, values_only=True):
                    vals = [("" if v is None else str(v))[:24] for v in row[:12]]
                    if any(vals):
                        rows.append(" | ".join(vals))
                sheets[ws.title] = rows
            out["재정부"][key] = {"상태": st, "크기": len(b), "시트": sheets}
        except Exception as e:
            out["재정부"][key] = {"오류": "%s: %s" % (type(e).__name__, str(e)[:200])}
    if any("시트" in v for k, v in out["재정부"].items() if k.startswith(ym)):
        break

try:
    st, b = get("https://openapi.twse.com.tw/v1/opendata/t187ap05_L")
    d = json.loads(b)
    keep = [r for r in d if r.get("公司代號") in ("2382", "3231", "6669", "2376", "2317")]
    out["증권거래소"] = {"상태": st, "건수": len(d), "서버사": keep}
except Exception as e:
    out["증권거래소"] = {"오류": "%s: %s" % (type(e).__name__, str(e)[:200])}

json.dump(out, open("docs/chip_probe.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print({k: (v.get("상태"), v.get("오류")) for k, v in out["재정부"].items()})
print("증권거래소", out["증권거래소"].get("상태"), out["증권거래소"].get("오류"))
