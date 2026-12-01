# 칩 행선지 월간 수집 (Mr.Red 261201 "진행" · 조정 운영 체계 0-1절 25번 하네스 · 시험 3개월, 0-1절 37번)
# 무엇: 동남아 5개국 허가 규칙(11/19)과 엔비디아 동남아 4개국 서버 출하 보류 뒤, 대만에서 나가는 AI 서버·칩이 어디로 가는지.
# 원자료(A): 대만 재정부 월간 수출 발표 엑셀(표8 주요 국가·지역, 표13 신남향 18국)과 대만 증권거래소 공개 API 월매출.
# 결과: docs/chip_route.json(머리: 기준월·수집 시각·출처·상태·스크립트@버전), chip_route_history.csv(달마다 한 줄씩 쌓음).
# 판정은 시험이다. 다이얼·비중은 바꾸지 않는다(0절 별책 투자 44번 ⑦). "사라·팔아라"는 쓰지 않는다.
import csv, io, json, os, datetime, urllib.request, urllib.parse
import openpyxl

VER = "chip_route@v261201b"
UA = {"User-Agent": "Mozilla/5.0"}
MOF = "https://service.mof.gov.tw/public/Data/statistic/trade/news/%s/%s"
TWSE = "https://openapi.twse.com.tw/v1/opendata/t187ap05_L"
SERVER = {"2382": "광다", "3231": "위스트론", "6669": "위윈", "2376": "기가바이트"}
REF = {"2317": "폭스콘(참고·아이폰 섞임)"}
RESTRICTED = ["新加坡", "馬來西亞", "泰國", "印尼"]          # 11/19 허가 대상(동남아 4)
OUTSIDE = ["越南", "菲律賓", "印度"]                           # 규제 밖 후보
KO = {"中國大陸與香港": "중국·홍콩", "美　國": "미국", "美國": "미국", "東　協": "아세안", "東協": "아세안", "東協10國": "아세안",
      "日　本": "일본", "日本": "일본", "歐　洲": "유럽", "歐洲": "유럽", "新加坡": "싱가포르", "馬來西亞": "말레이시아",
      "越南": "베트남", "泰國": "태국", "印尼": "인도네시아", "菲律賓": "필리핀", "印度": "인도", "南向18國": "신남향18국",
      "韓　國": "한국", "韓國": "한국", "南韓": "한국", "南亞6國": "남아시아6국", "澳大利亞": "호주", "中　東": "중동", "中東": "중동"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read()


def roc_months(today):
    y, m = today.year, today.month
    out = []
    for _ in range(3):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        out.append((y, m, "%d%02d" % (y - 1911, m)))
    return out


def norm(s):
    return ("" if s is None else str(s)).replace("　", "").replace(" ", "").strip()


def parse_table(b, month):
    """표 하나에서 나라·지역별 (금액 백만 달러, 작년 대비 %)을 이번 달·지난달로 뽑는다. 금액 칸 = 이름이 처음 나오는 칸."""
    ws = openpyxl.load_workbook(io.BytesIO(b), data_only=True).worksheets[0]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    title = norm(rows[0][0]) or norm(rows[0][1] if len(rows[0]) > 1 else "")
    # 머리줄(1~4줄)에서 이름 → 금액 칸, 그 뒤 "年增率" 칸
    import re as _re
    k = next((i for i, r in enumerate(rows) if i > 0 and _re.match(r"^\d+年", norm(r[0]))), 4)
    head = rows[1:k]
    width = max(len(r) for r in rows)
    names = {}
    for r in head:
        for c in range(1, width):
            v = norm(r[c] if c < len(r) else "")
            if v and v not in ("金額", "占總出口", "年增率", "合計") and not v.startswith(("占", "單位", "表")) and v not in names.values():
                names[c] = v
    # 이름 칸마다 금액 칸·증가율 칸 찾기
    sub = {}
    for r in head:
        for c in range(1, width):
            sub.setdefault(c, set()).add(norm(r[c] if c < len(r) else ""))
    cols = {}
    keys = sorted(names)
    for i, c in enumerate(keys):
        end = keys[i + 1] if i + 1 < len(keys) else width
        span = list(range(c, end))
        amt = c
        yoy = next((x for x in span if "年增率" in sub.get(x, set())), None)
        # 금액 칸이 비고 "金額"이 다음 칸에 있는 표(표13 아세안 10국)를 위해
        if "金額" not in sub.get(c, set()) and any("金額" in sub.get(x, set()) for x in span):
            amt = next(x for x in span if "金額" in sub.get(x, set()))
        cols[names[c]] = (amt, yoy)
    # 이번 해 블록(…年1-N月) 아래의 월 줄
    roc_y = int(month[:3])
    start = next((i for i, r in enumerate(rows) if norm(r[0]).startswith("%d年1-" % roc_y)), None)
    months = {}
    if start is not None:
        for r in rows[start + 1:]:
            lab = norm(r[0])
            if not lab.endswith("月") or not lab[:-1].isdigit():
                break
            months[int(lab[:-1])] = r
    def val(r, c):
        try:
            return None if c is None or r[c] in (None, "") else round(float(r[c]), 3)
        except Exception:
            return None
    m = int(month[3:])
    res = {}
    for nm, (a, y) in cols.items():
        cur, prv = months.get(m), months.get(m - 1)
        a1, a0 = (val(cur, a) if cur else None), (val(prv, a) if prv else None)
        res[nm] = {"금액": a1, "작년대비%": val(cur, y) if cur else None,
                   "지난달금액": a0, "지난달작년대비%": val(prv, y) if prv else None,
                   "전월대비%": round((a1 / a0 - 1) * 100, 1) if a1 and a0 else None}
    return title, res


def find_tables(month):
    """번호가 바뀔 수 있어 제목으로 찾는다(표1~20)."""
    got = {}
    for n in range(1, 21):
        try:
            b = get(MOF % (month, urllib.parse.quote("表%d.xlsx" % n)))
        except Exception:
            continue
        t = norm(openpyxl.load_workbook(io.BytesIO(b), data_only=True).worksheets[0].cell(1, 1).value) or \
            norm(openpyxl.load_workbook(io.BytesIO(b), data_only=True).worksheets[0].cell(1, 2).value)
        if "主要國家/地區出口" in t:
            got["국가"] = (n, b)
        elif "新南向" in t and "出口" in t:
            got["남향"] = (n, b)
        if len(got) == 2:
            break
    return got


def main():
    now = datetime.datetime.now(datetime.timezone.utc)
    out = {"이름": "칩 행선지(시험)", "스크립트": VER, "수집시각": now.isoformat(timespec="seconds"),
           "출처": {"재정부": "대만 재정부 월간 수출 발표 엑셀(표 제목으로 찾음, A)", "증권거래소": "대만 증권거래소 공개 API 상장사 월매출(A)"},
           "상태": {}, "단위": "재정부 = 백만 달러, 서버 매출 = 천 대만달러"}
    # 1) 재정부: 가장 최근 발표 달
    trade, month, tabs = {}, None, {}
    for (_, _, ym) in roc_months(now):
        tabs = find_tables(ym)
        if tabs:
            month = ym
            break
    if month:
        try:
            for k, (n, b) in tabs.items():
                t, res = parse_table(b, month)
                for nm, v in res.items():
                    trade[KO.get(nm, nm)] = dict(v, 원래이름=nm, 표=n)
            out["상태"]["재정부"] = "ok"
        except Exception as e:
            out["상태"]["재정부"] = "fail: %s" % e
    else:
        out["상태"]["재정부"] = "fail: 최근 3달 발표 표를 못 찾음"
    out["재정부_기준월"] = None if not month else "%d-%s" % (int(month[:3]) + 1911, month[3:])
    out["수출"] = trade
    # 2) 증권거래소 월매출
    server = {}
    try:
        d = json.loads(get(TWSE))
        for r in d:
            code = r.get("公司代號")
            if code in SERVER or code in REF:
                ym = r.get("資料年月", "")
                server[code] = {"이름": SERVER.get(code) or REF.get(code), "참고만": code in REF,
                                "기준월": "%d-%s" % (int(ym[:3]) + 1911, ym[3:]) if len(ym) == 5 else ym,
                                "매출": float(r["營業收入-當月營收"]), "작년대비%": round(float(r["營業收入-去年同月增減(%)"]), 1),
                                "전월대비%": round(float(r["營業收入-上月比較增減(%)"]), 1)}
        out["상태"]["증권거래소"] = "ok" if len([c for c in server if c in SERVER]) == 4 else "fail: 서버 4사 중 일부 없음"
    except Exception as e:
        out["상태"]["증권거래소"] = "fail: %s" % e
    out["서버매출"] = server

    # 3) 기록(달마다 한 줄, 같은 달은 덮어씀)
    hist_path = "chip_route_history.csv"
    rows = list(csv.DictReader(open(hist_path, encoding="utf-8"))) if os.path.exists(hist_path) else []
    def keep(label, d):
        return {"구분": label, **{k: ("" if v is None else v) for k, v in d.items()}}
    newrows = []
    if month:
        for nm, v in trade.items():
            newrows.append(keep("수출", {"기준월": out["재정부_기준월"], "항목": nm, "값": v["금액"], "작년대비%": v["작년대비%"]}))
    for code, v in server.items():
        newrows.append(keep("서버", {"기준월": v["기준월"], "항목": "%s(%s)" % (v["이름"], code), "값": v["매출"], "작년대비%": v["작년대비%"]}))
    seen = {(r["구분"], r["기준월"], r["항목"]) for r in newrows}
    rows = [r for r in rows if (r["구분"], r["기준월"], r["항목"]) not in seen] + newrows
    with open(hist_path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["구분", "기준월", "항목", "값", "작년대비%"])
        w.writeheader()
        for r in sorted(rows, key=lambda r: (r["기준월"], r["구분"], r["항목"])):
            w.writerow(r)

    # 4) 판정(시험, 0-1절 37번): 공백 / 옮겨 감 / 우회로 / 변화 없음
    #    규제 4국(싱가포르·말레이시아·태국·인도네시아)과 규제 밖(베트남·필리핀·인도)은 금액의 전월 대비로 본다
    #    (표13에서 태국·인도네시아·필리핀·인도는 증가율 칸이 없음). 서버 4사는 작년 대비 증가율이 지난달 기록보다
    #    20%p 넘게 둔화했는지, 지난달 기록이 없으면 전월 대비 −10% 아래인지로 본다.
    def amt(nm, key="금액"):
        return (trade.get(nm) or {}).get(key)
    def group_mom(names):
        a1 = sum(amt(n) or 0 for n in names); a0 = sum(amt(n, "지난달금액") or 0 for n in names)
        return round((a1 / a0 - 1) * 100, 1) if a1 and a0 else None
    restricted = group_mom([KO[n] for n in RESTRICTED])
    outside = {KO[n]: (trade.get(KO[n]) or {}).get("전월대비%") for n in OUTSIDE}
    shift_to = group_mom(["미국", "일본", "유럽"])
    prev_server = {}
    for r in rows:
        if r["구분"] == "서버":
            prev_server.setdefault(r["항목"], []).append((r["기준월"], r["작년대비%"]))
    weak, basis = 0, "전월 대비 −10% 아래(지난달 기록 없음)"
    for code, v in server.items():
        if code not in SERVER:
            continue
        older = [h for h in sorted(prev_server.get("%s(%s)" % (v["이름"], code), [])) if h[0] < v["기준월"]]
        if older and older[-1][1] not in ("", None):
            basis = "작년 대비 증가율이 지난달보다 20%p 넘게 둔화"
            weak += float(v["작년대비%"]) < float(older[-1][1]) - 20
        else:
            weak += v["전월대비%"] < -10
    jumped = [k for k, m in outside.items() if m is not None and m > 30]
    if restricted is None:
        verdict, why = "판정 보류", "규제 4국 금액을 못 받음"
    elif weak >= 3 and restricted < -10:
        verdict, why = "공백", "규제 4국 전월 대비 %.1f%% + 서버 4사 중 %d곳 약함(%s)" % (restricted, weak, basis)
    elif jumped and restricted < -10:
        verdict, why = "우회로", "규제 4국 전월 대비 %.1f%%인데 규제 밖 %s 전월 대비 +30%% 넘게 뜀" % (restricted, "·".join(jumped))
    elif restricted < -10 and shift_to is not None and shift_to > 0 and weak < 3:
        verdict, why = "옮겨 감", "규제 4국 전월 대비 %.1f%% · 미국·일본·유럽 %+.1f%% · 서버 4사 버팀" % (restricted, shift_to)
    else:
        verdict, why = "변화 없음", "규제 4국 전월 대비 %+.1f%% — 판정 기준(−10%%) 밖" % restricted
    out["판정"] = {"값": verdict, "이유": why, "시험": True, "다이얼": "바꾸지 않음(조언)",
                 "규제4국_전월대비%": restricted, "규제밖_전월대비%": outside, "미국일본유럽_전월대비%": shift_to, "서버약함": weak}

    def pct(x):
        return "확인 불가" if x is None else "%+.1f%%" % x
    srv = " · ".join("%s %s" % (v["이름"].split("(")[0], pct(v["작년대비%"])) for c, v in server.items() if c in SERVER)
    out["줄"] = ("칩 행선지(시험) %s 대만 수출 전월 대비: 규제 4국 %s · 규제 밖(베트남 %s · 필리핀 %s · 인도 %s) · 미국·일본·유럽 %s | 작년 대비: 아세안 %s · 미국 %s · 중국·홍콩 %s | 서버 4사(%s) 작년 대비 %s | 판정: %s — %s"
                % (out["재정부_기준월"] or "?", pct(restricted), pct(outside.get("베트남")), pct(outside.get("필리핀")), pct(outside.get("인도")),
                   pct(shift_to), pct(amt("아세안", "작년대비%")), pct(amt("미국", "작년대비%")), pct(amt("중국·홍콩", "작년대비%")),
                   next(iter(server.values()), {}).get("기준월", "?"), srv or "확인 불가", verdict, why))
    os.makedirs("docs", exist_ok=True)
    json.dump(out, open("docs/chip_route.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(out["상태"])
    print(out["줄"])


if __name__ == "__main__":
    main()
