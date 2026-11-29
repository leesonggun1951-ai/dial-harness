# segment.py — 다이얼 구간(꺼진/켜진 날 · n주째 · 누적 · 직전 구간 최고점/최저점 대비) (Mr.Red 261129)
# 드라이브 "다이얼 구간.py"의 analyse·lines를 그대로 옮긴 것. 아침 작업은 docs/data.json "구간"을 읽기만 한다(원본은 하네스 하나, 0절 22번).
# 규칙이 바뀌면 두 파일을 함께 고친다.
import math, numpy as np, pandas as pd, yfinance as yf
TARGET_VOL, SMA_WEEKS, VOL_DAYS = 0.30, 30, 20

def d(x): return f"{x.month}/{x.day}"
def pct(v): return ("+" if v > 0 else "−" if v < 0 else "") + f"{abs(v)*100:.1f}%"

def analyse(px):
    px = px.dropna()
    if len(px) < 260: return None
    wk = px.resample("W-FRI").last(); wk = wk[wk.index <= px.index[-1] + pd.Timedelta(days=0)]
    wk = wk.loc[:px.index[-1]]
    sma = wk.rolling(SMA_WEEKS).mean()
    ok = sma.dropna().index
    wk, sma = wk.loc[ok], sma.loc[ok]
    tr = (wk > sma).astype(int)
    dial = []
    for f in wk.index:
        r = px.loc[:f].pct_change().tail(VOL_DAYS).std() * math.sqrt(252)
        dial.append(round(int(tr.loc[f]) * min(1.0, TARGET_VOL / r) * 100) if r > 0 else int(tr.loc[f]) * 100)
    dial = pd.Series(dial, index=wk.index)
    # 구간 나누기
    ch = [i for i in range(1, len(tr)) if tr.iloc[i] != tr.iloc[i - 1]]
    now_on = bool(tr.iloc[-1]); last = px.index[-1]; lc = float(px.iloc[-1])
    out = {"종가일": str(last.date()), "종가": round(lc, 2), "상태": "켜짐" if now_on else "꺼짐", "다이얼%": int(dial.iloc[-1]),
           "30주선": round(float(sma.iloc[-1]), 2), "괴리%": round((float(wk.iloc[-1]) / float(sma.iloc[-1]) - 1) * 100, 1)}
    if not ch:
        out.update({"전환일": None, "주수": len(tr)}); return out, wk, sma, dial, tr
    si = ch[-1]; sw = wk.index[si]; swc = float(wk.iloc[si])
    out.update({"전환일": str(sw.date()), "전환종가": round(swc, 2), "주수": len(tr) - si, "전환후%": round((lc / swc - 1) * 100, 1)})
    ps = wk.index[ch[-2]] if len(ch) >= 2 else wk.index[0]
    seg = px.loc[(px.index >= ps) & (px.index <= sw)]  # 직전 구간 = 직전 전환 금요일부터 이번 전환 금요일까지
    if len(seg):
        if now_on:  # 직전 꺼짐 구간 최저점
            e = seg.idxmin(); out.update({"극점": "최저점", "극점일": str(e.date()), "극점가": round(float(seg.min()), 2)})
        else:       # 직전 켜짐 구간 최고점
            e = seg.idxmax(); out.update({"극점": "최고점", "극점일": str(e.date()), "극점가": round(float(seg.max()), 2)})
        out["극점후%"] = round((lc / out["극점가"] - 1) * 100, 1)
        out["직전구간시작"] = str(ps.date())
    return out, wk, sma, dial, tr

def lines(t, o):
    D = lambda s: d(pd.Timestamp(s))
    if not o.get("전환일"):
        return [f'{t} {o["상태"]} {o["주수"]}주 넘게 계속(받은 기간 안에 전환 없음) · {D(o["종가일"])} 종가 ${o["종가"]:,}']
    a = f'{t} {o["상태"]} {D(o["전환일"])}(금 종가 ${o["전환종가"]:,}) 이후 {o["주수"]}주째 · 누적 {pct(o["전환후%"]/100)}({D(o["종가일"])} 종가 ${o["종가"]:,})'
    b = ""
    if "극점" in o:
        kind = "직전 꺼짐 구간 최저점" if o["상태"] == "켜짐" else "직전 켜짐 구간 최고점"
        b = f'{kind} {D(o["극점일"])} ${o["극점가"]:,} 대비 {pct(o["극점후%"]/100)}'
    return [a] + ([b] if b else [])


def build(tickers=("SPY", "SOXX")):
    raw = yf.download(list(tickers), period="3y", auto_adjust=True, progress=False)["Close"]
    out = {}
    for t in tickers:
        try:
            r = analyse(raw[t])
        except Exception as e:
            r = None
        if not r:
            out[t] = {"줄": f"{t} 구간: 확인 불가(자료 부족)"}; continue
        o = r[0]; o["줄"] = "구간: " + " · ".join(lines(t, o)); out[t] = o
    return out

if __name__ == "__main__":
    import json
    print(json.dumps(build(), ensure_ascii=False, indent=1))
