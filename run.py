# run.py — 깃허브 자동 실행용 감싸개 (Mr.Red 하네스, 조정 운영 체계 0절 44·45번)
# dial_core.py(다이얼 계산 원본)를 돌려 결과를 dial.json에 쓰고, dial_history.csv에 하루 한 줄 쌓는다.
# 비중 한도가 직전 기록보다 20%p 넘게 떨어지면 "줄임" 표시(늘림은 금요일 종가 뒤에만).
import subprocess, json, csv, os, sys
# 261202 Mr.Red "진행": 하루 세 번(06:37·07:37·08:07 한국) 돌므로, 방금 끝난 거래일 값이 이미 있으면 건너뛴다.
import datetime as _d0
from zoneinfo import ZoneInfo as _Z
def _ref():
    n = _d0.datetime.now(_Z("America/New_York")); d = n.date()
    if (n.hour, n.minute) < (16, 15): d -= _d0.timedelta(days=1)
    while d.weekday() >= 5: d -= _d0.timedelta(days=1)
    return str(d)
# 261202 Mr.Red "진행": 하이일드 신용 스프레드(FRED BAMLH0A0HYM2) — 아침 메모 소음판이 읽는다.
# 실패하면 이유만 적고 지난 값으로 채우지 않는다. 최근 60일만 받는다. 261202 시험: 깃허브에서 FRED가 시간 초과(두 번)라 한 번만 20초 시도하고, 아침 1·2회차가 앱 브라우저로 대신 읽는다.
def fetch_hy():
    import urllib.request as _u, time as _t
    cosd = (_d0.date.today() - _d0.timedelta(days=60)).isoformat()
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id=BAMLH0A0HYM2&cosd={cosd}"
    err = None
    for k in range(1):
        try:
            _r = _u.urlopen(_u.Request(url, headers={"User-Agent": "Mozilla/5.0 dial-harness"}), timeout=20).read().decode()
            _rows = [l.split(",") for l in _r.strip().splitlines()[1:]]
            _rows = [(a, float(b)) for a, b in _rows if b not in (".", "")]
            _a = _rows[-1]; _b = _rows[-6] if len(_rows) >= 6 else None
            return {"상태": "ok", "날짜": _a[0], "값%": _a[1],
                    "1주전날짜": _b[0] if _b else None, "1주전값%": _b[1] if _b else None,
                    "줄": f"HY 스프레드 {_a[1]:.2f}%({_a[0]}" + (f", 1주 전 {_b[1]:.2f}% 대비 {(_a[1]-_b[1])*100:+.0f}bp)" if _b else ")") + " · FRED BAMLH0A0HYM2"}
        except Exception as e:
            err = e
    return {"상태": f"실패({type(err).__name__}: {str(err)[:80]})"}
if os.environ.get("FORCE") != "1" and os.path.exists("dial.json"):
    try:
        _old = json.load(open("dial.json", encoding="utf-8"))
        if _old.get("상태") == "계산" and all(r.get("종가일") == _ref() for r in _old.get("결과", {}).values()):
            print(f"건너뜀: {_ref()} 값이 이미 있음")
            # HY 스프레드만 아직 못 받았으면 다시 받아 본다(07:37·08:07 실행)
            if os.path.exists("docs/data.json"):
                _s = json.load(open("docs/data.json", encoding="utf-8"))
                if (_s.get("HY스프레드") or {}).get("상태") != "ok":
                    _s["HY스프레드"] = fetch_hy(); print(_s["HY스프레드"])
                    json.dump(_s, open("docs/data.json", "w", encoding="utf-8"), ensure_ascii=False)
            sys.exit(0)
    except Exception:
        pass
cmd = [sys.executable, "dial_core.py"]
if os.path.exists("holdings.json"):
    cmd += ["--pos", "holdings.json"]
if os.environ.get("FORCE") == "1":
    cmd += ["--force"]
p = subprocess.run(cmd, capture_output=True, text=True)
txt = p.stdout
line = next((l[len("알림줄: "):] for l in txt.splitlines() if l.startswith("알림줄: ")), None)
if p.returncode != 0 or line is None:
    out = {"상태": "계산 실패", "알림줄": "다이얼: 계산 실패(깃허브 실행 오류)", "오류": p.stderr[-1500:]}
    json.dump(out, open("dial.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    sys.exit(0)
data = json.JSONDecoder().raw_decode(txt[txt.index("{"):])[0]
data["알림줄"] = line
hist = "dial_history.csv"
prev = {}
if os.path.exists(hist):
    rows = list(csv.DictReader(open(hist, encoding="utf-8")))
    for r in rows:
        prev[r["티커"]] = r
HEAD = ["날짜", "티커", "종가", "추세", "30주선_괴리%", "20일변동성%", "다이얼%", "비중한도%", "손절_닿음",
        "심리온도", "심리온도_순위%", "VIX", "VIX_5일변화",  # 261129 E26: 세 숫자 칸(SOXX 줄에만 적음)
        "30주선_방향", "방향다이얼%"]  # 261130: 5번 시험(다이얼%·비중한도%는 그대로)
if os.path.exists(hist):
    with open(hist, encoding="utf-8") as f:
        rr = list(csv.reader(f))
    if rr and rr[0] != HEAD:  # 옛 머리줄이면 새 칸을 붙여 다시 쓴다(옛 줄의 빈 칸은 비워 둠)
        with open(hist, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(HEAD)
            for r in rr[1:]:
                w.writerow(r + [""] * (len(HEAD) - len(r)))
if data.get("상태") == "계산":
    cuts = []
    tn = data.get("세숫자") or {}
    new = not os.path.exists(hist)
    with open(hist, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(HEAD)
        for t, r in data["결과"].items():
            if "다이얼%" not in r:
                continue
            if prev.get(t, {}).get("날짜") == r["종가일"]:
                continue  # 같은 날 두 번 쌓지 않음
            old = prev.get(t, {}).get("비중한도%")
            if old not in (None, "") and float(old) - r["비중한도%"] > 20:
                cuts.append(t)
            w.writerow([r["종가일"], t, r["종가"], r["추세"], r["30주선_괴리%"], r["20일변동성%"],
                        r["다이얼%"], r["비중한도%"], r.get("병조", {}).get("손절_닿음", "")] +
                       ([("" if tn.get(k) is None else tn.get(k)) for k in ("심리온도", "심리온도_순위%", "VIX", "VIX_5일변화")]
                        if t == "SOXX" else ["", "", "", ""]) +
                       [r.get("30주선_방향", ""), r.get("방향다이얼%", "")])
    if cuts:
        data["알림줄"] += " · 줄임 신호: " + ", ".join(cuts)
q = subprocess.run([sys.executable, "paper.py"], capture_output=True, text=True)
pl = next((l for l in q.stdout.splitlines() if l.startswith("장부: ")), None)
data["장부"] = pl or "장부: 계산 실패"
# 261215 Mr.Red "더 좋은 방식이 있으면 업데이트": 30주 근접 레버리지 신호(시험) — 알람은 알림줄 뒤에 붙인다. 실패해도 나머지는 돈다.
try:
    import near30
    _near = near30.build()
except Exception as e:
    _near = {"줄": f"30주 근접(시험): 확인 불가({type(e).__name__})", "알람": []}
data["근접"] = _near
if _near.get("알람"):
    data["알림줄"] += " · 근접 알람: " + "; ".join(_near["알람"])
json.dump(data, open("dial.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
# 페이지 자료에 오늘 다이얼 줄과 갱신 시각을 붙인다
import datetime as _dt
if os.path.exists("docs/data.json"):
    s = json.load(open("docs/data.json", encoding="utf-8"))
    s["다이얼줄"] = data.get("알림줄", "")
    # 261130 Mr.Red "진행": 30주선 방향 + 5번(방향 시험) 한 줄 — 아침 메모·스크리닝 보고서가 그대로 옮긴다.
    try:
        _res = data.get("결과", {})
        _pp = json.load(open("paper.json", encoding="utf-8")).get("방식", {})
        _m4 = _pp.get("추세×변동성(지금 다이얼)", {}); _m5 = next((v for k, v in _pp.items() if k.startswith("방향추세")), {})
        _dirs = " · ".join(f"{t} {r['30주선_방향']}(방향다이얼 {r['방향다이얼%']}%)" for t, r in _res.items() if "30주선_방향" in r)
        s["방향줄"] = (f"30주선 방향: {_dirs} | 가상 장부 4/17부터 4번 {_m4.get('누적%', 0):+.1f}%(최대낙폭 {_m4.get('최대낙폭%', 0):.1f}%)"
                      f" · 5번 방향 시험 {_m5.get('누적%', 0):+.1f}%(최대낙폭 {_m5.get('최대낙폭%', 0):.1f}%) [시험, 비중은 다이얼이 정함]") if _dirs else ""
    except Exception as e:
        s["방향줄"] = f"30주선 방향: 확인 불가({type(e).__name__})"
    # 지금 상황 해석(Mr.Red 261124): 그날 숫자로 네 줄을 새로 짓는다. 실패해도 나머지는 돈다.
    try:
        import interp
        _p = json.load(open("paper.json", encoding="utf-8"))
        s["해석"] = interp.build(data, _p)
        s["경고등"] = interp.stop_line(_p)
    except Exception as e:
        s["해석"] = [{"제목": "지금 상태", "글": f"해석을 만들지 못했다({type(e).__name__})."}]
        s["경고등"] = ""
    # 261129 D21·E28: 세 숫자(오늘)와 지난 4주(20거래일) 기록 — 아침 메모와 페이지 그래프가 읽는다
    s["세숫자"] = data.get("세숫자") or s.get("세숫자")
    try:
        rows = [r for r in csv.DictReader(open(hist, encoding="utf-8")) if r["티커"] == "SOXX"][-20:]
        f2 = lambda v: float(v) if v not in (None, "") else None
        s["세숫자4주"] = [{"날짜": r["날짜"], "다이얼%": f2(r["다이얼%"]), "심리온도": f2(r.get("심리온도")),
                          "VIX": f2(r.get("VIX"))} for r in rows]
    except Exception:
        pass
    # 261129 Mr.Red: 다이얼 구간(SPY·SOXX) — 아침 메모 "구간 줄"의 원본. 실패해도 나머지는 돈다.
    try:
        import segment
        s["구간"] = segment.build(("SPY", "SOXX"))
    except Exception as e:
        s["구간"] = {"오류": type(e).__name__}
    s["HY스프레드"] = fetch_hy()
    s["근접줄"] = _near.get("줄", ""); s["근접"] = _near
    s["갱신"] = _dt.datetime.now(_dt.timezone(_dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M (한국)")
    json.dump(s, open("docs/data.json", "w", encoding="utf-8"), ensure_ascii=False)
print(data["알림줄"]); print(data["장부"])
