#!/usr/bin/env python3
"""LongTail Scout — Solana long-tail screener powered by CoinGecko API.
Scores small-cap Solana-ecosystem tokens on liquidity, momentum, drawdown
and volatility, and writes a decision log explaining every ranking.
No API key required for the public tier; set COINGECKO_API_KEY for Pro/Demo.
"""
import json, os, sys, time, urllib.request, urllib.parse, datetime

BASE = "https://api.coingecko.com/api/v3"
KEY = os.environ.get("COINGECKO_API_KEY", "")

def get(path, params):
    url = BASE + path + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "LongTailScout/1.0",
        **({"x-cg-demo-api-key": KEY} if KEY else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def score(c):
    mcap = c.get("market_cap") or 0
    vol = c.get("total_volume") or 0
    ch24 = c.get("price_change_percentage_24h") or 0
    ath_ch = c.get("ath_change_percentage") or -100
    reasons, s = [], 0.0
    liq = vol / mcap if mcap else 0
    if liq >= 0.10: s += 30; reasons.append(f"strong liquidity vol/mcap={liq:.2f}")
    elif liq >= 0.03: s += 18; reasons.append(f"ok liquidity vol/mcap={liq:.2f}")
    elif liq >= 0.01: s += 8; reasons.append(f"thin liquidity vol/mcap={liq:.3f}")
    else: reasons.append(f"illiquid vol/mcap={liq:.3f} (risk)")
    if 2 <= ch24 <= 25: s += 25; reasons.append(f"healthy momentum 24h {ch24:+.1f}%")
    elif 0 <= ch24 < 2: s += 12; reasons.append(f"flat 24h {ch24:+.1f}%")
    elif ch24 > 25: s += 5; reasons.append(f"overheated 24h {ch24:+.1f}% (chase risk)")
    else: s += max(0, 10 + ch24); reasons.append(f"falling 24h {ch24:+.1f}%")
    if -90 <= ath_ch <= -50: s += 20; reasons.append(f"deep drawdown from ATH {ath_ch:.0f}% (long-tail value zone)")
    elif ath_ch > -50: s += 12; reasons.append(f"moderate drawdown {ath_ch:.0f}%")
    else: s += 4; reasons.append(f"near-dead vs ATH {ath_ch:.0f}% (risk)")
    if 100_000 <= mcap <= 50_000_000: s += 15; reasons.append(f"true long-tail mcap ${mcap:,.0f}")
    elif mcap > 50_000_000: s += 6; reasons.append(f"mid-cap ${mcap:,.0f}")
    else: reasons.append(f"micro mcap ${mcap:,.0f} (risk)")
    if vol >= 50_000: s += 10; reasons.append(f"real volume ${vol:,.0f}/24h")
    elif vol >= 5_000: s += 5; reasons.append(f"some volume ${vol:,.0f}/24h")
    return round(s, 1), reasons

def solana_rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request("https://api.mainnet-beta.solana.com", data=body,
        headers={"Content-Type": "application/json", "User-Agent": "LongTailScout/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get("result")

def verify_solana_mints(top, limit=10):
    """Resolve each top token's Solana mint via CoinGecko, then confirm the
    mint account exists on Solana mainnet via public RPC. This is the
    onchain leg: a ranked token is only actionable if its mint is real."""
    checked = []
    for r in top[:limit]:
        mint = None
        try:
            detail = get(f"/coins/{r['id']}", {"localization": "false", "tickers": "false",
                "market_data": "false", "community_data": "false", "developer_data": "false"})
            mint = (detail.get("platforms") or {}).get("solana") or None
        except Exception as e:
            r["solana_mint"] = None
            r["solana_mint_verified"] = False
            r["solana_check"] = f"CoinGecko detail lookup failed: {e}"
            continue
        r["solana_mint"] = mint
        if mint:
            checked.append((r, mint))
        else:
            r["solana_mint_verified"] = False
            r["solana_check"] = "no Solana platform address on CoinGecko"
        time.sleep(1.2)  # stay inside public-tier rate limits
    slot = None
    if checked:
        try:
            slot = solana_rpc("getSlot", [])
            infos = solana_rpc("getMultipleAccounts",
                [[m for _, m in checked], {"encoding": "base64"}])
            values = (infos or {}).get("value") or []
            for (r, mint), info in zip(checked, values):
                ok = bool(info) and info.get("owner") in (
                    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
                    "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb")
                r["solana_mint_verified"] = ok
                r["solana_check"] = (f"mint account live on Solana mainnet at slot {slot}"
                                      if ok else "mint account not found / not a token mint")
        except Exception as e:
            for r, _ in checked:
                r["solana_mint_verified"] = False
                r["solana_check"] = f"Solana RPC check failed: {e}"
    return slot

def main():
    coins = []
    for page in (1, 2):
        coins += get("/coins/markets", {"vs_currency": "usd", "category": "solana-ecosystem",
            "order": "market_cap_desc", "per_page": 250, "page": page,
            "price_change_percentage": "24h"})
        time.sleep(1)
    ranked = []
    for c in coins:
        if not c.get("market_cap"): continue
        s, reasons = score(c)
        ranked.append({"id": c["id"], "symbol": c["symbol"].upper(), "name": c["name"],
            "price_usd": c["current_price"], "market_cap": c["market_cap"],
            "volume_24h": c["total_volume"], "change_24h_pct": c.get("price_change_percentage_24h"),
            "ath_change_pct": c.get("ath_change_percentage"), "score": s, "reasons": reasons})
    ranked.sort(key=lambda x: -x["score"])
    slot = verify_solana_mints(ranked[:25])
    out = {"generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
           "source": "CoinGecko API /coins/markets category=solana-ecosystem",
           "solana_rpc": "https://api.mainnet-beta.solana.com getSlot + getMultipleAccounts",
           "solana_slot_at_check": slot,
           "universe": len(ranked), "top": ranked[:25]}
    with open(os.path.join(os.path.dirname(__file__), "decision-log.json"), "w") as f:
        json.dump(out, f, indent=2)
    print(f"Universe: {len(ranked)} Solana-ecosystem tokens with market cap")
    print(f"Solana mainnet slot at mint check: {slot}")
    for r in ranked[:15]:
        verified = "mint-verified" if r.get("solana_mint_verified") else "mint-unverified"
        print(f"{r['score']:5.1f}  {r['symbol']:<10} mcap ${r['market_cap']:>12,.0f}  "
              f"24h {r['change_24h_pct'] or 0:+6.1f}%  [{verified}]  {'; '.join(r['reasons'][:2])}")
    return out

if __name__ == "__main__":
    main()
