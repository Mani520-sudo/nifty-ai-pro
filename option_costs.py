"""Groww/NSE long-option research fixtures. Ordinary executed turnover before rounding.

This module has no I/O. The affordability screen consumes an independently
established upper bound on charges; the ordinary fee result is not that bound.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Context, Decimal, InvalidOperation, ROUND_CEILING, localcontext

SNAPSHOT = date(2026, 12, 3)
LOSS_CAP = Decimal(500)
# Bounded inputs make additions and products exact regardless of caller precision.
_CALC = Context(prec=80)


def amount(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ValueError('expected a nonnegative exact INR amount')
    try:
        number = Decimal(value)
    except InvalidOperation:
        raise ValueError('invalid decimal') from None
    if not number.is_finite() or number < 0 or number.adjusted() > 17 or number.as_tuple().exponent < -8:
        raise ValueError('amount outside supported range or precision')
    return number


def positive(value):
    number = amount(value)
    if not number:
        raise ValueError('expected a positive value')
    return number


def count(value):
    if type(value) is not int or not 1 <= value <= 10**9:
        raise ValueError('expected a positive whole count within fixture bounds')
    return value


@dataclass(frozen=True)
class FeeBreakdown:
    brokerage: Decimal
    stt: Decimal
    exchange: Decimal
    sebi: Decimal
    ipft: Decimal
    stamp: Decimal
    gst: Decimal
    total: Decimal
    gross: Decimal
    net: Decimal


def ordinary_round_trip(buy, sell, *, as_of, buy_orders=1, sell_orders=1):
    """Positive executed premium turnover per side; counts are distinct executed orders."""
    if as_of != SNAPSHOT:
        raise ValueError('missing dated ordinary Groww NSE equity option tariff')
    b, s = positive(buy), positive(sell)
    with localcontext(_CALC):
        turnover = b + s
        brokerage = Decimal(20) * (count(buy_orders) + count(sell_orders))
        stt = s * Decimal('0.0015')
        exchange = turnover * Decimal('0.0003503')
        sebi = turnover * Decimal('0.000001')
        ipft = turnover * Decimal('0.000005')
        stamp = b * Decimal('0.00003')
        taxable = brokerage + exchange + sebi + ipft
        gst = taxable * Decimal('0.18')
        total = taxable + gst + stt + stamp
        return FeeBreakdown(brokerage, stt, exchange, sebi, ipft, stamp, gst, total, s-b, s-b-total)


def minimum_exit_tick(entry, lot, tick, *, as_of, target=0, buy_orders=1, sell_orders=1):
    """Ordinary fixture only. Find the first tick meeting a net INR target."""
    quantity, step, goal = count(lot), positive(tick), amount(target)
    with localcontext(_CALC):
        debit = positive(entry) * quantity
        # Differences of positive sell turnovers give the marginal net per tick.
        tick_turnover = step * quantity
        def net_at(n):
            return ordinary_round_trip(debit, n*tick_turnover, as_of=as_of,
                                       buy_orders=buy_orders, sell_orders=sell_orders).net
        first = net_at(1)
        ticks = max(1, 1 + ((goal-first)/(net_at(2)-first)).to_integral_value(rounding=ROUND_CEILING))
        if net_at(ticks) < goal or (ticks > 1 and net_at(ticks-1) >= goal):
            raise ArithmeticError('tick minimality check failed')
        return step * ticks


@dataclass(frozen=True)
class Affordability:
    status: str
    required: Decimal | None
    available_risk: Decimal


def screen_one_lot(*, adverse_entry, dated_lot, fee_bound, consumed_loss, reserved_loss, free_cash):
    """Necessary static arithmetic check only. Cash is already net of encumbrances.

    adverse_entry includes adverse entry slippage. fee_bound includes all
    applicable charges across entry/exit/expiry scenarios for this position.
    The caller supplies reconciled lifetime losses and outstanding reservations.
    """
    with localcontext(_CALC):
        available = max(Decimal(0), LOSS_CAP - amount(consumed_loss) - amount(reserved_loss))
        cash = amount(free_cash)
        if fee_bound is None:
            return Affordability('BLOCKED_UNKNOWN_FEE_BOUND', None, available)
        if dated_lot is None:
            return Affordability('BLOCKED_UNKNOWN_LOT', None, available)
        required = positive(adverse_entry) * count(dated_lot) + amount(fee_bound)
        if required > available:
            return Affordability('REJECT_RISK', required, available)
        if required > cash:
            return Affordability('REJECT_CASH', required, available)
        return Affordability('AFFORDABILITY_ONLY_PASS', required, available)
