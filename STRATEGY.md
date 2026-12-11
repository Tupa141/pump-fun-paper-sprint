# Strategy: quiet-launch momentum sniper

## The game

10 SOL of paper money, max 5 open positions, no shorts or leverage. Each
buy is capped at 1% of the coin's real SOL reserves, and every order pays
a 105,000-lamport tx fee plus ~1.25% protocol + creator fees per leg — so
a round trip costs about 2.5% plus the fixed fees, and small buys are
punished hardest (the tx fee alone is 1% of a 0.01 SOL buy). Entries are
ranked on Net PnL over a fresh 6-hour replay after entries close, must
clear 0 SOL to take a prize, and must make round trips of at least 0.01
SOL on at least 20 distinct coins with max drawdown at most 50%.

## What the dev data says

The kit's frozen dev window holds 1,222 coins over ~45 hours. The base
rates are hostile: the median coin's max gain from its create price is
only 1.24x, and 2x+ coins reach their peak a median of 50 slots (~20s)
after creation. Momentum-chasing with big stakes is ruinous — the kit's
own momentum pilot lost 9.58 of its 10 SOL on dev, with 96% drawdown.

## The entry filter is the whole edge

The bot buys only in a coin's first 5 slots, and only when the opening
tape looks like a genuinely quiet launch:

- creator has not sold, and the creator's own buy is at most 1.5 SOL;
- at most 2 distinct non-creator wallets have bought in;
- net flow from those wallets is positive;
- at least 3 trades seen, price run-up at most +60% from creation.

An offline sweep of the dev data showed the buyer-count cap is the
decisive filter: allowing 3-4 early buyers turns the bot from slightly
profitable to clearly losing (-0.04 to -0.09 SOL), because those launches
are usually bundled clusters waiting to dump. With at most 2 buyers the
same strategy is about breakeven — and the rest of the edge comes from
the exits and the pyramid below.

## Exits: fast, asymmetric

Take profit +50%, stop out -20%, trailing stop (arms at +15%, exits on a
10% fall from the peak value), hard 60-slot (~24s) max hold, immediate
exit if the creator sells. The sweep preferred a short hold (60 slots
beats 600) and a wide take-profit (50% beats 20-30%): the coins that pay
are the ones that run, so the bot lets them run and cuts the rest quickly.

## Pyramid: the scaler

Once a position is up 20% and still young (<= 60 slots), the bot adds
once, up to 0.05 SOL. By then the curve's real reserves have grown, so
the 1% size cap allows a meaningful buy on a coin that has already proven
itself. On dev, the single add roughly doubles net PnL (from +0.050 to
+0.114 SOL in the offline sim); a second add does not help, and banking
half at take-profit does not help either, so neither is done.

## Slippage: wide wins

Buys use a wide 10,000 bps slippage cap. A tight 1,000 bps cap tested
worse on dev (+0.083 vs +0.111 SOL) because it refused good entries whose
price had moved in the 2-slot order latency. Sells use the same wide cap
so an exit is never refused.

## Dev-window results (grade-local, process driver)

| Bot | Net PnL | Fills | Coins | Max drawdown | Compliant |
| --- | --- | --- | --- | --- | --- |
| This bot (final) | **+0.111 SOL** | 113 | 52 | 0.47% | yes |
| This bot (tight slippage) | +0.083 SOL | 97 | 47 | 0.40% | yes |
| This bot (no pyramid) | -0.456 SOL | 392 | 196 | 4.86% | yes |
| Sniper pilot (kit) | -0.464 SOL | 844 | 351 | 5.09% | yes |
| Equal-weight baseline (kit) | -0.019 SOL | 5 | 5 | 0.93% | no (5 mints) |
| Momentum pilot (kit) | -9.580 SOL | 440 | 51 | 96.16% | no (drawdown) |
| Reversion pilot (kit) | -3.911 SOL | 2,351 | 199 | 48.41% | yes |

Two executions of this bot reproduce byte for byte (`l1.reproduced:
true`), as the harness requires. Parameters were picked from flat
regions of the sweep grid, not single best cells, so the edge should
survive the fresh final window better than a tuned-to-the-noise fit —
but the final window is new data, and a +0.11 SOL dev edge is thin: the
honest expectation is a small positive PnL with a real chance of landing
near zero.

## What was deliberately not copied

The kit ships three pilot baselines (momentum, reversion, sniper) and an
equal-weight example. This bot was written from scratch in Python around
the kit's SDK shim: its entry filter, exits and pyramid are its own, and
its numbers come from its own offline sweeps of the dev dataset. The
pilots were used only as benchmarks to beat, and the equal-weight example
only as the documented starting shape for the SDK.
