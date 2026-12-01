"""Tests des Rechenkerns – inklusive Gegenprobe der Formeln mit einem numerischen Löser."""

import math
from datetime import datetime

import pytest

from activity_partitioning import (
    Nuclide, NuclideDB, PlanError, Request, Stock, max_runs, required_activity, solve_plan,
    split_equally, time_to_activity,
)
from activity_partitioning.units import N_A

DAY = 86400.0
P32 = Nuclide("P-32", 14.268, "d")
S35 = Nuclide("S-35", 87.37, "d")


def test_decay_half_life():
    stock = Stock(P32, 1000.0)
    assert stock.activity_at(P32.half_life_s) == pytest.approx(500.0)
    assert stock.activity_at(-P32.half_life_s) == pytest.approx(2000.0)
    assert time_to_activity(1000.0, 250.0, stock.lam) == pytest.approx(2 * P32.half_life_s)


def test_split_equally_uses_everything_and_is_equal():
    stock = Stock(P32, 37e6, volume=100e-6)
    times = [0, 7 * DAY, 14 * DAY, 21 * DAY]
    plan = split_equally(stock, times)
    activities = [w.activity for w in plan.withdrawals]
    assert all(a == pytest.approx(activities[0]) for a in activities)
    # Bilanz: Summe der rückgerechneten Entnahmen = A0
    assert sum(a * math.exp(stock.lam * t) for a, t in zip(activities, times)) == pytest.approx(37e6)
    assert plan.remaining_ref == pytest.approx(0.0, abs=1e-3)
    assert plan.feasible
    # Volumenanteile ergeben zusammen das ganze Volumen und wachsen mit der Zeit
    volumes = [w.volume for w in plan.withdrawals]
    assert sum(volumes) == pytest.approx(100e-6)
    assert volumes == sorted(volumes)
    # Vorrat nach der letzten Entnahme ist leer, vor der ersten voll
    assert plan.withdrawals[0].before == pytest.approx(37e6)
    assert plan.withdrawals[-1].after == pytest.approx(0.0, abs=1e-3)


def test_split_matches_scipy_solver():
    """Gegenprobe: Die geschlossene Lösung stimmt mit einer Nullstellensuche überein."""
    optimize = pytest.importorskip("scipy.optimize")
    stock = Stock(S35, 5e6)
    times = [3 * DAY, 10 * DAY, 45 * DAY, 100 * DAY, 101.5 * DAY]

    def leftover(x):
        """Simuliert den Vorrat Schritt für Schritt und gibt den Rest am Ende zurück."""
        activity, t_prev = stock.activity, 0.0
        for t in times:
            activity = activity * math.exp(-stock.lam * (t - t_prev)) - x
            t_prev = t
        return activity

    x_numeric = optimize.brentq(leftover, 0.0, stock.activity)
    assert split_equally(stock, times).share_unit == pytest.approx(x_numeric, rel=1e-9)


def test_mixed_fixed_weights_and_reserve():
    stock = Stock(P32, 18.5e6)
    requests = [
        Request.fixed(0, 5e6), Request.fixed(7 * DAY, 5e6),
        Request.share(14 * DAY), Request.share(21 * DAY, weight=2),
    ]
    plan = solve_plan(stock, requests, reserve=100e3)
    w = plan.withdrawals
    assert w[3].activity == pytest.approx(2 * w[2].activity)
    assert w[3].after == pytest.approx(100e3)          # Reserve bleibt nach der letzten Entnahme
    assert plan.feasible
    # Schrittweise Simulation liefert dieselben Vorratswerte
    activity, t_prev = stock.activity, 0.0
    for row in w:
        activity *= math.exp(-stock.lam * (row.time - t_prev))
        assert row.before == pytest.approx(activity)
        activity -= row.activity
        assert row.after == pytest.approx(activity, abs=1e-3)
        t_prev = row.time


def test_fixed_plan_runs_out():
    stock = Stock(P32, 10e6)
    plan = solve_plan(stock, [Request.fixed(0, 5e6), Request.fixed(7 * DAY, 5e6),
                              Request.fixed(8 * DAY, 1e3)])
    assert [w.ok for w in plan.withdrawals] == [True, False, False]
    assert not plan.feasible
    assert plan.shortfall_ref > 0
    assert plan.remaining_ref == pytest.approx(5e6)


def test_requests_are_sorted_and_negative_times_work():
    """Kalibrierdatum in der Zukunft: Entnahmen vor dem Referenzzeitpunkt."""
    stock = Stock(P32, 1e6)
    plan = split_equally(stock, [7 * DAY, -7 * DAY])
    assert [w.time for w in plan.withdrawals] == [-7 * DAY, 7 * DAY]
    assert plan.withdrawals[0].before == pytest.approx(1e6 * math.exp(stock.lam * 7 * DAY))


def test_max_runs_matches_closed_form():
    stock = Stock(S35, 5e6)
    a, start, dt = 100e3, 9 * DAY, 7 * DAY
    plan = max_runs(stock, a, start, dt)
    lam = stock.lam
    n_formula = math.floor(
        math.log1p(stock.activity * math.expm1(lam * dt) / (a * math.exp(lam * start))) / (lam * dt))
    assert plan.n_served == n_formula == 23
    assert plan.feasible
    # Der Rest reicht nicht mehr für einen weiteren Durchlauf
    t_next = start + n_formula * dt
    assert plan.remaining_at(t_next) < a
    assert plan.withdrawals[-1].after >= 0


def test_max_runs_cycle_reserve_and_limit():
    stock = Stock(S35, 5e6)
    cyc = max_runs(stock, [100e3, 50e3], 0, 7 * DAY)
    assert [w.activity for w in cyc.withdrawals[:4]] == [100e3, 50e3, 100e3, 50e3]
    assert cyc.n_served > max_runs(stock, 100e3, 0, 7 * DAY).n_served
    with_reserve = max_runs(stock, 100e3, 0, 7 * DAY, reserve=500e3)
    assert with_reserve.withdrawals[-1].after >= 500e3
    assert with_reserve.n_served < max_runs(stock, 100e3, 0, 7 * DAY).n_served
    assert max_runs(stock, 100e3, 0, 7 * DAY, limit=3).n_served == 3
    assert max_runs(stock, 6e6, 0, 7 * DAY).n_served == 0


def test_required_activity_is_exactly_enough():
    requests = [Request.fixed(k * 7 * DAY, 1e6) for k in range(6)]
    need = required_activity(P32, requests, reserve=2e5)
    plan = solve_plan(Stock(P32, need), requests, reserve=2e5)
    assert plan.feasible
    assert plan.withdrawals[-1].after == pytest.approx(2e5)
    assert not solve_plan(Stock(P32, need * 0.999), requests, reserve=2e5).feasible


def test_stock_from_quantities():
    lam = P32.decay_constant
    assert Stock.from_quantity(P32, "1 mCi").activity == pytest.approx(3.7e7)
    assert Stock.from_quantity(P32, "370 kBq/µL", volume=100e-6).activity == pytest.approx(3.7e7)
    assert Stock.from_quantity(P32, "1e12 Teilchen").activity == pytest.approx(lam * 1e12)
    assert Stock.from_quantity(P32, "1 pmol").activity == pytest.approx(lam * N_A * 1e-12)
    assert Stock.from_quantity(P32, "2 nM", volume=1e-3).activity == pytest.approx(lam * N_A * 2e-12)
    # geträgert: Stoffmenge bezieht sich auf die Gesamtsubstanz
    carrier = Stock.from_quantity(P32, "1 nmol", specific_activity=1e15)
    assert carrier.activity == pytest.approx(1e6)
    assert carrier.amount_at(0) == pytest.approx(1e-9)
    assert carrier.amount_at(30 * DAY) == pytest.approx(1e-9)      # Träger zerfällt nicht
    free = Stock(P32, 1e6)
    assert free.amount_at(P32.half_life_s) == pytest.approx(free.amount_at(0) / 2)
    with pytest.raises(PlanError):
        Stock.from_quantity(P32, "1 MBq/mL")                         # Volumen fehlt
    with pytest.raises(PlanError):
        Stock(P32, 1e6, specific_activity=P32.max_specific_activity * 2)


def test_carrier_amounts_per_withdrawal_sum_to_total():
    stock = Stock.from_quantity(P32, "37 MBq", volume=1e-4, specific_activity=1.11e17)
    plan = split_equally(stock, [0, 5 * DAY, 20 * DAY])
    assert sum(w.amount for w in plan.withdrawals) == pytest.approx(stock.amount_at(0))


def test_invalid_inputs():
    stock = Stock(P32, 1e6)
    with pytest.raises(PlanError):
        Request(0.0)
    with pytest.raises(PlanError):
        Request.fixed(0, -5)
    with pytest.raises(PlanError):
        max_runs(stock, 1e3, 0, 0)
    with pytest.raises(PlanError):
        split_equally(stock, [1e6 * DAY])          # > 1000 Halbwertszeiten
    with pytest.raises(PlanError):
        Stock(P32, 0)


def test_database_from_nucdb():
    db = NuclideDB(overlay=False)
    assert db.get("p32").name == "P-32"
    assert db.get("32P").half_life_s == pytest.approx(14.273 * DAY, rel=1e-4)   # DDEP
    assert db.get("tc99m").name == "Tc-99m"
    assert db.get("S-35").decay_constant == pytest.approx(math.log(2) / db.get("S-35").half_life_s)
    assert db.get("Pb-206").stable
    with pytest.raises(KeyError):
        db.get("Xx-1")


def test_reference_datetime():
    stock = Stock(P32, 1e6, reference=datetime(2026, 11, 10, 12, 0))
    assert stock.datetime_of(DAY) == datetime(2026, 11, 11, 12, 0)
