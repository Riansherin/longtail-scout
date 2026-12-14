# LongTail Scout — Solana long-tail screener with a decision log

Built during the **CoinGecko Long Tail Hackathon** build window (1–15 Dec
2026) for the Trading & Financial Markets track on Superteam Earn.
Everything in this repo — `scout.py`, the scoring model, the Solana mint
verification, and the decision-log output — was built in that window.

## What it does

Pulls the full Solana-ecosystem universe from the CoinGecko API
(`/coins/markets?category=solana-ecosystem`, 500 tokens) and scores every
token 0–100 on:

- **Liquidity** — 24h volume / market cap (can you actually exit?)
- **Momentum** — healthy 24h move rewarded, vertical pumps penalised as chase risk
- **Drawdown** — distance from ATH; deep-but-alive is the long-tail value zone
- **Size** — true long-tail band $100k–$50M market cap
- **Real volume** — absolute 24h volume floor

Every ranking ships with human-readable reasons in `decision-log.json` —
a screener with a decision log, not a black box. Traders, LPs and treasuries
use it to find, size and sanity-check long-tail Solana positions before
committing capital.

## Solana usage (onchain leg)

A ranking is only actionable if the token's mint is real. For the top 10,
LongTail Scout resolves each token's Solana mint address from CoinGecko's
coin detail (`platforms.solana`), then confirms the mint account exists on
Solana mainnet through the public RPC (`getSlot` + `getMultipleAccounts`,
checking the account owner is the SPL Token or Token-2022 program). The
verified mint, the check result, and the Solana slot at check time are
written into `decision-log.json`.

## Setup and run

No dependencies beyond Python 3. No API key needed on the public tier.

```bash
python3 scout.py            # public CoinGecko tier, no key needed
cp .env.example .env        # optional: add a Demo/Analyst key for higher limits
COINGECKO_API_KEY=... python3 scout.py
```

Output: ranked table in the terminal (score, symbol, market cap, 24h move,
mint-verified flag, top reasons) plus `decision-log.json` with the top 25,
their reasons, Solana mints, and verification results.

## Data attribution

Market data by [CoinGecko](https://www.coingecko.com) via the CoinGecko API.
Solana onchain checks via the public Solana mainnet RPC.
