# SANAL bot: cüzdan yok, anahtar yok, gerçek işlem yok.
import json, os, time, requests

API = "https://api.dexscreener.com"
DOSYA = "durum.json"
ISLEM, EN_FAZLA = 2.0, 5              # işlem başına sanal $, aynı anda açık sayısı
ZARAR, KAR, SURE = -0.18, 0.50, 24    # zarar durdur, kâr al, en fazla saat
MALIYET = 0.03                        # her yön için varsayılan kayma + ücret
MIN_LIKIDITE, MIN_HACIM = 20000, 20000

def al(yol):
    r = requests.get(API + yol, timeout=30)
    r.raise_for_status()
    return r.json()

def ciftler(adresler):
    sonuc = {}
    for i in range(0, len(adresler), 30):
        grup = adresler[i:i+30]
        for p in al("/tokens/v1/solana/" + ",".join(grup)):
            a = p["baseToken"]["address"]
            lik = (p.get("liquidity") or {}).get("usd") or 0
            if a in grup and lik >= sonuc.get(a, {}).get("lik", -1):
                sonuc[a] = dict(ad=p["baseToken"]["symbol"], lik=lik,
                                fiyat=float(p.get("priceUsd") or 0),
                                hacim=(p.get("volume") or {}).get("h1") or 0,
                                degisim=(p.get("priceChange") or {}).get("h1") or 0)
    return sonuc

def calistir():
    d = {"nakit": 20.0, "acik": {}, "kapali": [], "gorulen": []}
    if os.path.exists(DOSYA):
        d = json.load(open(DOSYA))
    simdi = time.time()

    # 1) açık işlemleri kontrol et
    fiyatlar = ciftler(list(d["acik"])) if d["acik"] else {}
    for a, p in list(d["acik"].items()):
        v = fiyatlar.get(a)
        saat = (simdi - p["zaman"]) / 3600
        if v is None or v["lik"] < 1000:
            getiri, neden = -1.0, "satılamadı sayıldı"
        else:
            g = v["fiyat"] / p["fiyat"] - 1
            if not (g <= ZARAR or g >= KAR or saat >= SURE):
                continue
            getiri = (1 + g) * (1 - MALIYET) ** 2 - 1
            neden = "zarar durdur" if g <= ZARAR else "kâr al" if g >= KAR else "süre"
        d["nakit"] += ISLEM * (1 + getiri)
        d["kapali"].append(dict(ad=p["ad"], adres=a, getiri=round(getiri, 3), neden=neden))
        del d["acik"][a]

    # 2) yeni aday ara
    yeni = [x["tokenAddress"] for x in al("/token-profiles/latest/v1")
            if x.get("chainId") == "solana" and x["tokenAddress"] not in d["gorulen"]]
    for a, v in (ciftler(yeni) if yeni else {}).items():
        if len(d["acik"]) >= EN_FAZLA or d["nakit"] < ISLEM:
            break
        if v["fiyat"] > 0 and v["lik"] >= MIN_LIKIDITE and v["hacim"] >= MIN_HACIM and v["degisim"] > 0:
            d["nakit"] -= ISLEM
            d["acik"][a] = dict(ad=v["ad"], fiyat=v["fiyat"], zaman=simdi)
            d["gorulen"].append(a)
    d["gorulen"] = d["gorulen"][-2000:]
    json.dump(d, open(DOSYA, "w"), indent=1, ensure_ascii=False)

    k = d["kapali"]
    print(f"Nakit {d['nakit']:.2f}$ | açık {len(d['acik'])} | kapanan {len(k)} | "
          f"kazanan {sum(x['getiri'] > 0 for x in k)} | net {sum(ISLEM*x['getiri'] for x in k):+.2f}$")

if __name__ == "__main__":
    calistir()
