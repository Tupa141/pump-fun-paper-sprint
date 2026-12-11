# Pump.fun Paper Sprint: Quiet-Launch Momentum Sniper

[![make.fun · u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c](https://make.fun/badge/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c.svg)](https://make.fun/bounty/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c?utm_source=github&utm_medium=readme&utm_campaign=u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c)
[![rank](https://make.fun/badge/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c/Tupa141/pump-fun-paper-sprint/rank.svg)](https://make.fun/bounty/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c)
[![reward](https://make.fun/badge/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c/Tupa141/pump-fun-paper-sprint/reward.svg)](https://make.fun/bounty/u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c?utm_source=github&utm_medium=readme&utm_campaign=u-azazex-pump-fun-paper-sprint-free-entry-six-5e97103c)

Entry for make.fun's "Pump.fun Paper Sprint: Free Entry, Six Hours, Top 10 Paid" bounty
($2 USDC, free to enter, deadline 13 Dec 2026 18:10 UTC / 14 Dec 2026 01:10 WIB).

A Python 3.13 program, standard library only, that paper-trades pump.fun
tokens on a replay of Solana chain data: it watches every new coin from
its CreateEvent, buys only genuinely quiet launches in their first 5
slots, pyramids once into proven winners, and exits fast (take profit
+50%, stop -20%, trailing stop, 60-slot max hold). See `STRATEGY.md` for
the full reasoning and the dev-window results.

## Results on the kit's dev window (1,222 coins)

| Bot | Net PnL | Fills | Coins | Max drawdown |
| --- | --- | --- | --- | --- |
| This bot | **+0.111 SOL** | 113 | 52 | 0.47% |
| Sniper pilot (kit) | -0.464 SOL | 844 | 351 | 5.1% |
| Equal-weight baseline (kit) | -0.019 SOL | 5 | 5 | 0.93% |
| Momentum pilot (kit) | -9.580 SOL | 440 | 51 | 96.2% |
| Reversion pilot (kit) | -3.911 SOL | 2,351 | 199 | 48.4% |

This bot was the only one of the five that finished the dev window in
profit, and it meets every guardrail (52 distinct mints with round trips
of at least 0.01 SOL, 0.47% max drawdown against a 50% cap).

## Run it

```sh
python3 -P -s main.py   # speaks agent-fun/replay/v2 on stdin/stdout
```

## Files

- `main.py` — the bot (entry, pyramid, exits; pure function of its batches)
- `vendor/makefun_bot.py` — the kit's Python replay shim (unchanged)
- `STRATEGY.md` — why each parameter is what it is, with numbers
- `LICENSE` — MIT
- `.makefun/owner.json` — the entry's payout wallet
