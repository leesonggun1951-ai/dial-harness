# near30.py — 30주선 근접 레버리지 신호(시험, Mr.Red 261215 "더 좋은 방식이 있으면 업데이트")
# 근거: 10년 백테스트(2016-12~2026-12, 드라이브 "4) ai/클로드 규칙/30주 근접 레버리지 백테스트 데이터 261215.md")
#   3번 규칙 3% 근접: 나스닥100 2배 $141,332(−40.5%)·3배 $330,760(−47.3%), SOXX 2배 $294,208(−60.9%)·3배 $556,525(−75.2%),
#   그냥 보유 나스닥100 $52,604(−35.6%)·SOXX $94,286(−46.2%). 레버리지 ETF 보수·차입 비용 미반영.
# 규칙(주 마지막 종가로 정하고 다음 주 적용):
#   1) 30주선 아래에서 3% 안으로 가까워지면 레버리지(3배), 위에서 3% 안으로 내려오면 보통주(1배).
#      3%보다 멀리 위 = 레버리지, 멀리 아래 = 보통주.
#   2) 물가 금리인상기 또는 채권금리 경고(10년물이 30주 평균 위이고 4주 전보다 높음) 중이면 현금 20%.
#   2-1) 경고 2단계(Mr.Red 261215): 10년물 경고 = "금리 경고", 10년물 경고 + 순유동성 4주 전보다 줄어듦 = "자산 핵심 경고". 순유동성은 참고 숫자(비중·현금 조건은 바꾸지 않음).
#   3) 고점 대비 15% 이상 하락하면 현금 20% 투입, 새 고점이면 다시 현금 20%.
# 표시·알람용 시험값이다. 다이얼%·비중한도%는 바꾸지 않는다(비중 규칙은 Mr.Red가 정함).
# 실패하면 이유만 적고 지난 값으로 채우지 않는다.
import datetime as dt, time
import pandas as pd, yfinance as yf

VER = "near30 v261216a"
NEAR, CASH, DROP, PRE_DROP = 0.03, 0.20, 0.15, 0.12  # 261215 Mr.Red 확정: 3배·3%·고점 −15% 현금 투입
# 물가 금리인상기(연준 성명 기준). 끝나면 끝 날짜를 적는다(지금 ③ 진행 중).
HIKES = [("2022-03-17", "2023-07-26"), ("2026-09-17", None)]
TARGETS = {"^NDX": "나스닥100", "^DJI": "다우", "SOXX": "SOXX"}  # 261215 Mr.Red "나스닥100·다우·SOXX 3개로 바꿔" (백테스트한 지수와 맞춤)
YIELD = "^TNX"  # 10년물 금리(CBOE, 깃허브에서 FRED가 자주 시간 초과라 야후로 받음)


def in_hike(d):
    d = str(d)
    return any(a <= d and (b is None or d <= b) for a, b in HIKES)


def _close(t, tries=3, wait=20):
    """못 받으면 기다렸다가 다시 받는다(최대 3번, 20·40초 간격)."""
    err = None
    for k in range(tries):
        try:
            h = yf.Ticker(t).history(period="3y", auto_adjust=True)["Close"].dropna()
            if len(h) >= 200:
                h.index = h.index.tz_localize(None)
                return h
            err = ValueError("자료 부족")
        except Exception as e:
            err = e
        time.sleep(wait * (k + 1))
    raise err


def _fred_dgs10(tries=2, wait=30):
    """^TNX를 못 받으면 FRED DGS10을 기다렸다가 받는다(시간 초과 60초)."""
    import urllib.request as u
    cosd = (dt.date.today() - dt.timedelta(days=500)).isoformat()
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10&cosd={cosd}"
    err = None
    for k in range(tries):
        try:
            r = u.urlopen(u.Request(url, headers={"User-Agent": "Mozilla/5.0 dial-harness"}), timeout=60).read().decode()
            rows = [l.split(",") for l in r.strip().splitlines()[1:]]
            s = pd.Series({pd.Timestamp(a): float(b) for a, b in rows if b not in (".", "")})
            return s.sort_index()
        except Exception as e:
            err = e
            time.sleep(wait)
    raise err


def _fred(sid, days=400, tries=1, wait=20):
    """FRED 한 계열. fred(시간 초과 45초) → alfred 순서로 받는다. 못 받으면 기다렸다 다시."""
    import urllib.request as u
    cosd = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    urls = [f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={cosd}",
            f"https://alfred.stlouisfed.org/graph/alfredgraph.csv?id={sid}&cosd={cosd}"]
    err = None
    for url in urls:
        for k in range(tries):
            try:
                r = u.urlopen(u.Request(url, headers={"User-Agent": "Mozilla/5.0 dial-harness"}), timeout=45).read().decode()
                rows = [l.split(",") for l in r.strip().splitlines()[1:]]
                s = pd.Series({pd.Timestamp(a): float(b) for a, b in rows if len(b) and b not in (".", "")}).sort_index()
                if len(s):
                    return s
            except Exception as e:
                err = e
                time.sleep(wait)
    raise err or ValueError("자료 없음")


def _walcl_h41():
    """연준 총자산(백만 달러, 수요일 잔액)을 연준 H.4.1 발표문(목요일)에서 읽는다. FRED가 막힐 때 쓴다."""
    import urllib.request as u, re
    out, got = {}, 0
    d = dt.date.today()
    thursdays = [d - dt.timedelta(days=(d.weekday() - 3) % 7 + 7 * k) for k in range(7)]
    for th in thursdays:
        url = f"https://www.federalreserve.gov/releases/h41/{th.strftime('%Y%m%d')}/h41.htm"
        try:
            h = u.urlopen(u.Request(url, headers={"User-Agent": "Mozilla/5.0 dial-harness"}), timeout=30).read().decode("utf-8", "ignore")
        except Exception:
            continue
        got += 1
        txt = re.sub(r"<[^>]+>", " ", h)
        txt = re.sub(r"&nbsp;|\s+", " ", txt)
        m = re.search(r"Total assets\s*(?:\(\d+\))?\s*([\d,]{7,})", txt)
        if m:
            out[pd.Timestamp(th - dt.timedelta(days=1))] = float(m.group(1).replace(",", ""))
    if len(out) < 5:
        raise ValueError(f"H.4.1 페이지 {got}/7 받음, 총자산 {len(out)}주 읽음")
    return pd.Series(out).sort_index()


def _json(url):
    import urllib.request as u, json as j
    return j.loads(u.urlopen(u.Request(url, headers={"User-Agent": "Mozilla/5.0 dial-harness"}), timeout=45).read().decode())


def _tga():
    """재무부 계좌(백만 달러). FRED WTREGEN → 재무부 fiscaldata 일일 잔고(Treasury General Account 마감 잔고)."""
    try:
        return _fred("WTREGEN"), "FRED"
    except Exception:
        d = (dt.date.today() - dt.timedelta(days=400)).isoformat()
        js = _json("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/operating_cash_balance"
                   f"?filter=record_date:gte:{d}&page[size]=10000&fields=record_date,account_type,close_today_bal,open_today_bal")
        s = {}
        for r in js["data"]:
            if "Treasury General Account" in r["account_type"] and "Total" not in r["account_type"]:
                v = r.get("close_today_bal") if r.get("close_today_bal") not in (None, "null") else r.get("open_today_bal")
                s[pd.Timestamp(r["record_date"])] = float(v)
        return pd.Series(s).sort_index(), "재무부 fiscaldata"


def _rrp():
    """역레포(십억 달러). FRED RRPONTSYD → 뉴욕 연준 API."""
    try:
        return _fred("RRPONTSYD"), "FRED"
    except Exception:
        d = (dt.date.today() - dt.timedelta(days=400)).isoformat()
        js = _json(f"https://markets.newyorkfed.org/api/rp/reverserepo/propositions/search.json?startDate={d}")
        s = {pd.Timestamp(o["operationDate"]): float(o.get("totalAmtAccepted", 0)) / 1e9 for o in js["repo"]["operations"]}
        return pd.Series(s).sort_index(), "뉴욕 연준"


def net_liquidity():
    """순유동성(십억 달러) = (연준 총자산 WALCL − 재무부 계좌 WTREGEN) ÷ 1000 − 역레포 RRPONTSYD.
    금요일 기준으로 4주 전보다 줄었으면 "줄어듦"(Mr.Red 261215: 참고 숫자, 10년물과 둘 다 걸리면 자산 핵심 경고)."""
    try:
        w, ws = _fred("WALCL"), "FRED"
    except Exception:
        w, ws = _walcl_h41(), "연준 H.4.1"
    (g, gs), (r, rs) = _tga(), _rrp()
    idx = pd.date_range(min(w.index.min(), g.index.min(), r.index.min()), dt.date.today(), freq="D")
    f = lambda s: s.reindex(idx).ffill()
    net = ((f(w) - f(g)) / 1000 - f(r)).dropna()
    fri = net[net.index.weekday == 4]
    fri = fri[fri.index <= pd.Timestamp(dt.date.today())]
    a, b = float(fri.iloc[-1]), float(fri.iloc[-5])
    return {"상태": "ok", "기준일": str(fri.index[-1].date()), "순유동성_십억달러": round(a, 1),
            "4주전": round(b, 1), "변화": round(a - b, 1), "줄어듦": a < b, "출처": f"총자산 {ws} · TGA {gs} · 역레포 {rs}"}


def bond_warning(y):
    """10년물이 30주 평균 위이고 4주 전보다 높은가(마지막으로 끝난 금요일 기준)."""
    wk = y.resample("W-FRI").last().dropna()
    wk = wk[wk.index <= y.index[-1]]
    sma = wk.rolling(30).mean()
    last = wk.index[-1]
    v, s, v4 = float(wk.iloc[-1]), float(sma.iloc[-1]), float(wk.iloc[-5])
    on = v > s and v > v4
    return {"상태": "ok", "기준일": str(last.date()), "10년물%": round(v / 10 if v > 20 else v, 2),
            "30주평균%": round(s / 10 if s > 20 else s, 2), "4주전%": round(v4 / 10 if v4 > 20 else v4, 2), "경고": on}


def one(px, cash_on):
    wk = px.resample("W-FRI").last()
    wk = wk[wk.index <= px.index[-1]]
    sma = wk.rolling(30).mean()
    lf = wk.index[-1]
    wc, ws = float(wk.iloc[-1]), float(sma.iloc[-1])
    gap = wc / ws - 1
    if gap >= 0:
        base = "보통주(1배)" if gap <= NEAR else "레버리지(3배)"
    else:
        base = "레버리지(3배)" if gap >= -NEAR else "보통주(1배)"
    # 고점 대비와 현금 투입 상태(새 고점이면 다시 현금 20%)
    hi, dep = 0.0, False
    for c in px.values:
        if c > hi:
            hi, dep = float(c), False
        if c <= hi * (1 - DROP):
            dep = True
    last = float(px.iloc[-1])
    dd = last / hi - 1
    cash = cash_on and not dep
    pos = ("현금 20% + " + base + " 80%") if cash else base
    g_today = last / ws - 1
    alarms = []
    if -NEAR <= g_today < 0:
        alarms.append("매수 재촉: 30주선 아래 3% 안(레버리지 투입 구간, 금요일 종가로 확정)")
    if 0 <= g_today <= NEAR and gap > NEAR:
        alarms.append("매도 경고: 30주선 위 3% 안으로 내려옴(보통주로 줄일 구간, 금요일 종가로 확정)")
    if g_today < 0 <= gap:
        alarms.append("위험: 30주선 아래로 내려옴")
    if cash_on and not dep and dd <= -PRE_DROP:
        alarms.append(f"현금 투입 예고: 고점 대비 {dd*100:.1f}% (−15%에서 투입)")
    return {"기준일": str(lf.date()), "주봉종가": round(wc, 2), "30주선": round(ws, 2), "30주선_괴리%": round(gap * 100, 1),
            "종가": round(last, 2), "종가일": str(px.index[-1].date()), "오늘_괴리%": round(g_today * 100, 1),
            "고점": round(hi, 2), "고점대비%": round(dd * 100, 1), "현금투입됨": dep,
            "레버투입선": round(ws * (1 - NEAR), 2), "보통주전환선": round(ws * (1 + NEAR), 2),
            "현금투입선": round(hi * (1 - DROP), 2), "모델": pos, "알람": alarms}



def _n(x):
    return f"{x:,.0f}" if x >= 1000 else f"{x:,.1f}"


def _plain(name, r, cash_on):
    """한 지수를 사람이 읽는 한 줄로(Mr.Red 261215)."""
    g, dd = r["오늘_괴리%"], r["고점대비%"]
    where = (f"지금 {_n(r['종가'])}({r['종가일'][5:].replace('-', '/')} 종가). "
             f"30주 평균선 {_n(r['30주선'])}보다 {abs(g):.1f}% {'아래' if g < 0 else '위'}, "
             f"최고점 {_n(r['고점'])}보다 {abs(dd):.1f}% 아래")
    m = r["모델"]
    if "레버리지" in m:
        hold = "3배 레버리지 구간"
    else:
        hold = "1배(레버리지 없이)로 버티는 구간"
    if m.startswith("현금 20%"):
        hold += ", 현금 20%는 아직 남겨 둠"
    t = f"{name}: {where} → {hold}."
    if "레버리지" not in m:
        t += f" {_n(r['레버투입선'])}까지 오르면 3배로 바꿀 자리."
    if cash_on:
        if r.get("현금투입됨"):
            t += " 남겨 둔 현금은 고점 −15%를 지나 이미 넣은 것으로 계산."
        else:
            t += f" {_n(r['현금투입선'])}(고점 −15%)까지 빠지면 남겨 둔 현금 투입."
    if r.get("알람"):
        t += " 알림: " + "; ".join(r["알람"])
    return t

def build():
    out = {"버전": VER, "규칙": "30주 근접 3%·현금 20%(인상기·채권금리 경고)·고점 −15% 투입", "대상": {}}
    try:
        bw = bond_warning(_close(YIELD)); bw["출처"] = "야후 ^TNX"
    except Exception:
        try:
            bw = bond_warning(_fred_dgs10()); bw["출처"] = "FRED DGS10"
        except Exception as e:
            bw = {"상태": f"실패({type(e).__name__}) — 다음 실행에서 다시 받음", "경고": None}
    today = dt.date.today()
    hike = in_hike(today)
    try:
        nl = net_liquidity()
    except Exception as e:
        nl = {"상태": f"실패({type(e).__name__}: {str(e)[:80]}) — 다음 실행에서 다시 받음", "줄어듦": None}
    out["채권금리경고"], out["인상기"], out["순유동성"] = bw, hike, nl
    # Mr.Red 261215: 1단계 = 10년물 경고, 2단계 = 10년물 경고 + 순유동성 줄어듦 = "자산 핵심 경고"
    core = bool(bw.get("경고")) and bool(nl.get("줄어듦"))
    out["자산핵심경고"] = core
    cash_on = hike or bool(bw.get("경고"))
    out["현금20%조건"] = cash_on
    lines = []
    for t, name in TARGETS.items():
        try:
            r = one(_close(t), cash_on)
            out["대상"][t] = r
            # Mr.Red 261216 형식. 투입선 안내는 3%(NEAR) 안으로 다가왔을 때만 붙인다.
            ln = (f"{name} : {r['종가']:.2f}, 고점대비 {r['고점대비%']:.1f}%, "
                  f"30주선 고점대비 : {r['30주선_괴리%']:+.1f}%, 현재 {r['모델']}구간")
            px_, lev, csh = r["종가"], r["레버투입선"], r["현금투입선"]
            if "레버리지" not in r["모델"] and px_ < lev and lev / px_ - 1 <= NEAR:
                ln += f"\n  레버투입할 포인트가 {(lev / px_ - 1) * 100:.1f}% 남았습니다."
            if r["모델"].startswith("현금 20%") and px_ > csh and 1 - csh / px_ <= NEAR:
                ln += f"\n  현금투입할 포인트가 {(1 - csh / px_) * 100:.1f}% 남았습니다."
            lines.append(ln)
        except Exception as e:
            out["대상"][t] = {"오류": type(e).__name__}
            lines.append(f"{name} 확인 불가({type(e).__name__})")
    cond = ("인상기" if hike else "") + (" · 채권금리 경고" if bw.get("경고") else "")
    liq = ("10년물 경고 켜짐" if bw.get("경고") else "10년물 경고 꺼짐") + (
        f" · 순유동성 {nl['순유동성_십억달러']:,}십억$(4주 {nl['변화']:+,})" if nl.get("상태") == "ok" else " · 순유동성 확인 불가")
    lines.append(f"현금 20% 조건: {'켜짐(' + cond.strip(' ·') + ')' if cash_on else '꺼짐'}")
    lines.append(f"금리 경고: {liq}" + (" → ■ 자산 핵심 경고" if core else ""))
    out["줄"] = "\n".join(lines)
    al = []
    if core:
        al.append("■ 자산 핵심 경고: 10년물이 30주 평균 위에서 오르고 순유동성도 4주 전보다 줄어듦")
    elif bw.get("경고"):
        al.append("금리 경고: 10년물이 30주 평균 위이고 4주 전보다 높음(현금 20% 조건)")
    al += [f"{TARGETS[t]} {a}" for t, r in out["대상"].items() for a in r.get("알람", [])]
    out["알람"] = al
    return out


if __name__ == "__main__":
    import json
    print(json.dumps(build(), ensure_ascii=False, indent=1))
