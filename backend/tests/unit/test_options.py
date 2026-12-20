import pytest

from app.analytics import options as op
from app.schemas.raw import ChainRow, OptionSide


def row(k, ce_oi, pe_oi, **kw):
    return ChainRow(strike=k, ce=OptionSide(oi=ce_oi, **kw.get("ce", {})), pe=OptionSide(oi=pe_oi, **kw.get("pe", {})))


# pain: 95 -> 400, 100 -> 300, 105 -> 400 (worked by hand)
TOY = [row(90, 10, 40), row(95, 10, 30), row(100, 20, 20), row(105, 30, 10), row(110, 40, 10)]


def test_max_pain():
    assert op.max_pain(TOY) == 100
    assert op.max_pain([row(90, 0, 0)]) is None


def test_pcr():
    assert op.pcr_oi(TOY) == 1.0
    assert op.pcr_oi([row(1, 50, 60)]) == pytest.approx(1.2)
    assert op.pcr_oi([row(1, 0, 60)]) is None
    vol = [ChainRow(strike=1, ce=OptionSide(volume=200, oi_change=10), pe=OptionSide(volume=100, oi_change=30))]
    assert op.pcr_volume(vol) == 0.5 and op.pcr_oi_change(vol) == 3
    assert op.pcr_oi_change([ChainRow(strike=1, ce=OptionSide(oi_change=-5), pe=OptionSide(oi_change=5))]) is None


def test_atm_iv_ignores_zero():
    r = row(100, 1, 1, ce={"iv": 0, "ltp": 10}, pe={"iv": 12, "ltp": 8})
    assert op.atm_iv(r) == 12 and op.straddle_price(r) == 18
    assert op.atm_iv(row(100, 1, 1)) is None and op.straddle_price(row(100, 1, 1)) is None
    assert op.atm_row(TOY, 103).strike == 105


def test_expected_move():
    assert op.expected_move(25000, 12, 7) == pytest.approx(415.46, abs=0.01)
    assert op.expected_move(25000, 12, 365) == pytest.approx(3000)
    assert op.expected_move_straddle(200) == pytest.approx(170)


def test_walls():
    calls, puts = op.oi_walls(TOY, 100)
    assert [w.strike for w in calls] == [110, 105]
    assert [w.strike for w in puts] == [90, 95]


def leg(k, kind, side, premium, lots=1):
    return op.Leg(strike=k, kind=kind, side=side, lots=lots, premium=premium)


def test_payoff_straddles():
    out = op.payoff([leg(100, "CE", 1, 5), leg(100, "PE", 1, 4)], 65)
    assert out.breakevens == pytest.approx([91, 109])
    assert out.max_profit is None and out.max_loss == pytest.approx(-9 * 65)
    out = op.payoff([leg(100, "CE", -1, 5), leg(100, "PE", -1, 4)], 65)
    assert out.max_loss is None and out.max_profit == pytest.approx(9 * 65)


def test_payoff_iron_condor():
    legs = [leg(90, "PE", 1, 1), leg(95, "PE", -1, 2), leg(105, "CE", -1, 2), leg(110, "CE", 1, 1)]
    out = op.payoff(legs, 1)
    assert out.breakevens == pytest.approx([93, 107])
    assert (out.max_profit, out.max_loss) == pytest.approx((2, -3))


def test_payoff_single_put_loses_only_premium():
    out = op.payoff([leg(100, "PE", 1, 4)], 1)
    assert out.breakevens == pytest.approx([96]) and (out.max_profit, out.max_loss) == (96, -4)
