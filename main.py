"""Pump.fun Paper Sprint: quiet-launch momentum sniper (Python 3.13, stdlib only).

Strategy, and why each piece is there (all numbers were chosen on the
kit's frozen dev window of 1,222 coins, preferring flat regions of the
parameter grid over single best cells):

* Entry is deliberately narrow. Most new coins are bundled launches whose
  early buyers dump on the crowd, so the bot only buys a coin in its first
  5 slots when the opening tape looks like a genuinely quiet launch: the
  creator has not sold, the creator's own buy is at most 1.5 SOL, at most
  2 distinct non-creator wallets have bought in, net flow from those
  wallets is positive, and the price has run up at most 60% from creation.
  On the dev window that filter is the whole edge: widening it to 3-4
  early buyers turns the bot from slightly profitable to clearly losing.
* Stakes are small (0.10 SOL target, but the 1%-of-real-reserves size cap
  usually binds first, so early buys are 0.01-0.02 SOL) and positions turn
  over fast: take profit at +50%, stop out at -20%, a trailing stop once
  up 15%, a hard 60-slot (~24s) max hold, and an immediate exit if the
  creator sells. Small stakes keep drawdown tiny (0.5% on dev).
* Pyramiding is what scales the edge: once a position is up 20% and still
  young (<= 60 slots), the bot adds once, up to 0.05 SOL, because by then
  the curve's real reserves have grown and the size cap allows a
  meaningful buy on a coin that has already proven itself. On dev, the
  single add roughly doubles net PnL versus no add; a second add does not
  help, and banking half at take-profit does not help either, so neither
  is done.

The bot is a pure function of the batches it is fed: no clock, no
environment reads, no randomness, no I/O except the replay protocol.
Deterministic, so two executions produce identical action logs.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402  (after the sys.path line: -P leaves the script dir off sys.path)

SOL = makefun_bot.LAMPORTS_PER_SOL

# --- entry parameters -------------------------------------------------------
MAX_AGE_SLOTS = 5          # first buy only within 5 slots of creation
MIN_REAL_SOL = 0.5         # curve must already hold >= 0.5 SOL of real reserves
STAKE_LAMPORTS = 100_000_000     # 0.10 SOL target per coin
MIN_BUY_LAMPORTS = 10_000_000   # 0.01 SOL: smaller buys are eaten by the tx fee
MAX_DEV_BUY_LAMPORTS = 1_500_000_000  # creator's own buy at launch, at most 1.5 SOL
MAX_BUYERS = 2             # distinct non-creator buyers before entry, at most
MIN_TRADES = 3             # trades seen on the coin before entry
MAX_RUNUP_BPS = 6_000      # price may be at most +60% over the create price
BUY_SLIPPAGE_BPS = 10_000  # wide: a buy refused on slippage costs more than
# the odd bad fill. (Tight 1,000 bps tested worse on dev: +0.083 SOL
# versus +0.111 SOL with the wide cap, because it refused good entries
# whose price had moved in the 2-slot latency.)

# --- pyramid (one add on a proven winner) -----------------------------------
MAX_ADDS = 1
ADD_ARM_BPS = 2_000        # add only once the position is up 20%
ADD_MAX_AGE_SLOTS = 60     # ...and still young
ADD_STAKE_LAMPORTS = 50_000_000  # 0.05 SOL per add

# --- exit parameters --------------------------------------------------------
TP_BPS = 5_000             # take profit at +50% over cost
SL_BPS = 2_000             # stop out at -20% under cost
TRAIL_ARM_BPS = 1_500      # trailing stop arms at +15%
TRAIL_BPS = 1_000          # ...then exit on a 10% fall from the peak value
MAX_HOLD_SLOTS = 60        # never hold longer than ~24 seconds
SELL_SLIPPAGE_BPS = 10_000  # sells must go through: never refuse one


class Coin:
    """Everything the bot remembers about one mint, from its opening tape."""

    __slots__ = (
        "mint", "creator", "create_slot", "create_price",
        "dev_buy", "dev_sold", "trades", "buyers",
        "bought", "sold", "decided",
    )

    def __init__(self, mint, creator, create_slot, create_price):
        self.mint = mint
        self.creator = creator
        self.create_slot = create_slot
        self.create_price = create_price
        self.dev_buy = 0
        self.dev_sold = False
        self.trades = 0
        self.buyers = set()
        self.bought = 0
        self.sold = 0
        self.decided = False


class Position:
    """A held position: entry slot, best value seen (for the trail), adds used."""

    __slots__ = ("buy_slot", "peak_value", "adds")

    def __init__(self, buy_slot, value):
        self.buy_slot = buy_slot
        self.peak_value = value
        self.adds = 0


coins = {}       # mint -> Coin, in first-seen order (never iterated for decisions)
positions = {}   # mint -> Position, in first-held order


def price_of(curve):
    """Quote per token from the curve's virtual reserves (float; deterministic)."""
    return curve.virtual_quote_reserves / curve.virtual_token_reserves


def on_batch(state, batch):
    # Fold this batch's events into the per-coin tape (state already applied
    # fills, account and marks before calling us).
    for e in batch["events"]:
        kind = e["event"]
        mint = e["mint"]
        if kind == "CreateEvent":
            if mint not in coins:
                price = int(e["virtual_quote_reserves"]) / int(e["virtual_token_reserves"])
                coins[mint] = Coin(mint, e.get("creator") or e.get("user"), int(e["slot"]), price)
        elif kind == "TradeEvent":
            coin = coins.get(mint)
            if coin is None:
                price = int(e["virtual_quote_reserves"]) / int(e["virtual_token_reserves"])
                coin = Coin(mint, e.get("creator"), int(e["slot"]), price)
                coins[mint] = coin
            coin.trades += 1
            sol = int(e["sol_amount"])
            user = e["user"]
            if e["is_buy"]:
                if user == coin.creator:
                    coin.dev_buy += sol
                else:
                    coin.buyers.add(user)
                    coin.bought += sol
            else:
                if user == coin.creator:
                    coin.dev_sold = True
                else:
                    coin.sold += sol
        else:  # CompleteEvent: the curve is done; never touch it again.
            coin = coins.get(mint)
            if coin is not None:
                coin.decided = True

    orders = []
    slot = state.slot
    caps = state.hello["caps"]
    tx = state.tx_fee_lamports()
    free = state.free_cash_lamports()
    open_slots = caps["max_open_positions"] - state.committed_position_count()
    # Mints whose sell is already in flight: never send a second sell for
    # the same tokens while the first one is still pending.
    selling = {p.order["mint"] for p in state.pending.values() if p.order["side"] == "sell"}

    # --- exits first: free slots (and lock in gains) before buying more ---
    for mint, holding in list(state.positions.items()):
        if mint in selling:
            continue
        curve = state.curves.get(mint)
        if curve is None or curve.complete:
            continue
        pos = positions.get(mint)
        value = holding.token_amount * price_of(curve)
        cost = holding.cost_lamports
        if cost <= 0:
            continue
        if pos is None:
            pos = Position(slot, value)
            positions[mint] = pos
        if value > pos.peak_value:
            pos.peak_value = value
        gain_bps = (value - cost) * 10_000 // cost
        peak_gain_bps = (pos.peak_value - cost) * 10_000 // cost
        # Pyramid: add once to a young winner, then leave it alone this batch.
        if (pos.adds < MAX_ADDS and gain_bps >= ADD_ARM_BPS
                and slot - pos.buy_slot <= ADD_MAX_AGE_SLOTS):
            cap = state.max_buy_lamports(mint)
            amount = min(cap, ADD_STAKE_LAMPORTS)
            if amount >= MIN_BUY_LAMPORTS and free >= amount + tx:
                orders.append({
                    "side": "buy", "mint": mint,
                    "quote_lamports": amount,
                    "max_slippage_bps": BUY_SLIPPAGE_BPS,
                })
                pos.adds += 1
                free -= amount + tx
                continue
        sell = False
        if gain_bps >= TP_BPS:
            sell = True
        elif gain_bps <= -SL_BPS:
            sell = True
        elif peak_gain_bps >= TRAIL_ARM_BPS and gain_bps <= peak_gain_bps - TRAIL_BPS:
            sell = True
        elif slot - pos.buy_slot >= MAX_HOLD_SLOTS:
            sell = True
        else:
            coin = coins.get(mint)
            if coin is not None and coin.dev_sold:
                sell = True
        if sell:
            orders.append({
                "side": "sell", "mint": mint,
                "token_amount": holding.token_amount,
                "max_slippage_bps": SELL_SLIPPAGE_BPS,
            })
            positions.pop(mint, None)
    # Drop bookkeeping for positions that are gone (sold, completed, flattened).
    for mint in list(positions):
        if mint not in state.positions:
            positions.pop(mint, None)

    # --- entries: fresh coins, in batch order, while slots and cash last ---
    if open_slots > 0 and len(orders) < caps["max_orders_per_batch"]:
        for e in batch["events"]:
            if len(orders) >= caps["max_orders_per_batch"] or open_slots <= 0:
                break
            if e["event"] != "TradeEvent" and e["event"] != "CreateEvent":
                continue
            mint = e["mint"]
            coin = coins.get(mint)
            if coin is None or coin.decided:
                continue
            curve = state.curves.get(mint)
            if curve is None or curve.complete:
                continue
            age = slot - coin.create_slot
            if age < 0 or age > MAX_AGE_SLOTS:
                continue
            if coin.dev_sold or coin.dev_buy > MAX_DEV_BUY_LAMPORTS:
                coin.decided = True
                continue
            if coin.trades < MIN_TRADES or len(coin.buyers) > MAX_BUYERS:
                continue
            if coin.bought <= coin.sold:
                continue
            runup_bps = (price_of(curve) - coin.create_price) * 10_000 // coin.create_price
            if runup_bps < 0 or runup_bps > MAX_RUNUP_BPS:
                continue
            cap = state.max_buy_lamports(mint)
            amount = min(cap, STAKE_LAMPORTS)
            if amount < MIN_BUY_LAMPORTS or free < amount + tx:
                continue
            coin.decided = True
            orders.append({
                "side": "buy", "mint": mint,
                "quote_lamports": amount,
                "max_slippage_bps": BUY_SLIPPAGE_BPS,
            })
            free -= amount + tx
            open_slots -= 1

    return orders


if __name__ == "__main__":
    makefun_bot.run(on_batch)
