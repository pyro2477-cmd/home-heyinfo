"""쿠팡 파트너스 API로 오늘의 특가 페이지를 다시 만든다. 표준 라이브러리만 사용.
키: 환경변수 COUPANG_ACCESS_KEY, COUPANG_SECRET_KEY. 실패하면 기존 페이지를 그대로 둔다."""
import hashlib, hmac, html, json, os, re, sys, time, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HIST = ROOT / "history.json"
KST = timezone(timedelta(hours=9))
HOST = "https://api-gateway.coupang.com"
BASE = "/v2/providers/affiliate_open_api/apis/openapi/v1/products"
SOURCES = [("goldbox", f"{BASE}/goldbox"),
           ("식품", f"{BASE}/bestcategories/1012?limit=50"),
           ("생활용품", f"{BASE}/bestcategories/1014?limit=50"),
           ("주방용품", f"{BASE}/bestcategories/1013?limit=30")]
MAX_PRICE = 30000   # 벤치마킹한 방은 88%가 2만원 이하
SHOW = 24

def call(path):
    ts = datetime.now(timezone.utc).strftime("%y%m%dT%H%M%SZ")
    p, _, q = path.partition("?")
    sig = hmac.new(os.environ["COUPANG_SECRET_KEY"].encode(), (ts + "GET" + p + q).encode(), hashlib.sha256).hexdigest()
    auth = f"CEA algorithm=HmacSHA256, access-key={os.environ['COUPANG_ACCESS_KEY']}, signed-date={ts}, signature={sig}"
    req = urllib.request.Request(HOST + path, headers={"Authorization": auth})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.load(r)
    if str(d.get("rCode")) != "0":
        raise RuntimeError(f"쿠팡 응답 오류 {d.get('rCode')} {d.get('rMessage')}")
    return d.get("data") or []

def unit_price(name, price):
    """'190ml, 40개' 같은 이름에서 개당 가격. 애매하면 None."""
    n = re.findall(r"(\d+)\s*(개|팩|봉|병|캔|롤|매)(?!입|월|들이)", name)
    n = [(int(a), u) for a, u in n if u != "매"]
    if len(n) != 1 or "+" in name or not 2 <= n[0][0] <= 200:
        return None
    return round(price / n[0][0]), n[0][1]

def rank(items, hist, today):
    out, seen = [], set()
    for src, it in items:
        pid, price = str(it.get("productId")), int(it.get("productPrice") or 0)
        url = str(it.get("productUrl") or "")
        if pid in seen or not 0 < price <= MAX_PRICE or not url.startswith("https://link.coupang.com/"):
            continue
        seen.add(pid)
        past = [p for d, p in hist.get(pid, {}).items() if d < today]
        avg = sorted(past)[len(past) // 2] if len(past) >= 5 else None   # 5일 이상 본 상품만 비교
        drop = round((avg - price) / avg * 100) if avg else 0
        out.append(dict(pid=pid, name=str(it.get("productName")), price=price, url=url, img=str(it.get("productImage") or ""),
                        src=src, rocket=bool(it.get("isRocket")), avg=avg, drop=drop, unit=unit_price(str(it.get("productName")), price)))
    out.sort(key=lambda x: (-(x["drop"] if x["drop"] >= 5 else 0), x["src"] != "goldbox", x["unit"] is None))
    return out[:SHOW]

def page(deals, now):
    e = html.escape
    cards = []
    for d in deals:
        big = f"1{d['unit'][1]}당 {d['unit'][0]:,}원" if d["unit"] else f"{d['price']:,}원"
        sub = f"{d['price']:,}원" if d["unit"] else ""
        tag = f"평소보다 {d['drop']}% 내려감" if d["drop"] >= 5 else ("오늘 하루 특가" if d["src"] == "goldbox" else "")
        cards.append(f'<a class="c" href="{e(d["url"])}" rel="sponsored nofollow"><img src="{e(d["img"])}" alt="" loading="lazy" width="96" height="96">'
                     f'<div>{f"<em>{tag}</em>" if tag else ""}<b>{big}</b><p>{e(d["name"])}</p><small>{sub}{" · 로켓배송" if d["rocket"] else ""}</small></div></a>')
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>오늘 싸게 풀린 생필품</title>
<meta property="og:title" content="오늘 싸게 풀린 생필품 {len(deals)}개"><meta property="og:description" content="{now:%-m월 %-d일 %H시} 가격 확인">
<style>*{{box-sizing:border-box}}body{{margin:0;background:#f2f4f6;color:#191f28;font:16px/1.5 -apple-system,"Apple SD Gothic Neo","Noto Sans KR",sans-serif}}
main{{max-width:560px;margin:auto;padding:16px}}.ad{{font-size:13px;color:#6b7684;margin:0 0 20px}}h1{{font-size:26px;line-height:1.35;margin:0 0 4px}}
.t{{color:#4e5968;margin:0 0 16px}}.c{{display:flex;gap:14px;background:#fff;border-radius:18px;padding:14px;margin-bottom:10px;color:inherit;text-decoration:none}}
.c div{{min-width:0}}.c img{{border-radius:12px;flex:none;object-fit:cover;background:#f2f4f6}}.c b{{display:block;font-size:20px}}.c em{{font-style:normal;font-size:13px;font-weight:700;color:#d22030}}
.c p{{margin:2px 0;font-size:15px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}}.c small{{color:#6b7684;font-size:13px}}</style></head>
<body><main><p class="ad">이 페이지는 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.</p>
<h1>오늘 싸게 풀린 생필품</h1><p class="t" id="t" data-t="{now.isoformat()}">{now:%-m월 %-d일 %H:%M} 가격 확인. 품절되거나 바뀔 수 있어요.</p>
{"".join(cards)}</main>
<script>var t=document.getElementById("t");if(Date.now()-new Date(t.dataset.t)>864e5)t.textContent="하루 넘게 지난 가격이에요. 누르면 지금 가격을 볼 수 있어요."</script></body></html>"""

def main(fetch=call, now=None):
    now = now or datetime.now(KST); today = now.strftime("%Y-%m-%d")
    items, ok = [], 0
    for src, path in SOURCES:
        try:
            items += [(src, x) for x in fetch(path)]; ok += 1
        except Exception as ex:
            print(f"{src} 실패: {type(ex).__name__} {ex}", file=sys.stderr)
        time.sleep(0 if fetch is not call else 2)
    hist = json.loads(HIST.read_text()) if HIST.exists() else {}
    deals = rank(items, hist, today)
    if len(deals) < 6:
        sys.exit(f"상품 {len(deals)}개뿐이라 기존 페이지 유지 (성공한 목록 {ok}/{len(SOURCES)})")
    cut = (now - timedelta(days=30)).strftime("%Y-%m-%d")
    for _, it in items:
        pid, price = str(it.get("productId")), int(it.get("productPrice") or 0)
        if price > 0:
            day = hist.setdefault(pid, {}); day[today] = min(price, day.get(today, price))
    hist = {k: v2 for k, v in hist.items() if (v2 := {d: p for d, p in v.items() if d >= cut})}
    (ROOT / "index.html").write_text(page(deals, now), encoding="utf-8")
    HIST.write_text(json.dumps(hist, separators=(",", ":"), sort_keys=True))
    print(f"특가 {len(deals)}개, 가격 기록 {len(hist)}개")

if __name__ == "__main__":
    main()
