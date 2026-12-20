"""Unit tests for the domain calculators (breeding, vaccines, ration, yield, weather, earnings)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.models import Animal, Insemination, Vaccination
from app.services import breeding, earnings, ration, vaccines, weather, yield_monitor
from tests.conftest import TODAY


# ------------------------------------------------------------------ breeding
def test_gestation_and_derived_dates():
    ai = date(2026, 1, 10)
    assert breeding.expected_calving(ai, "cow") == ai + timedelta(days=280)
    assert breeding.expected_calving(ai, "buffalo") == ai + timedelta(days=310)
    calving = breeding.expected_calving(ai, "cow")
    assert breeding.dry_off_date(calving) == calving - timedelta(days=60)
    assert breeding.pregnancy_check_date(ai) == ai + timedelta(days=60)


def test_ai_timing_am_pm_rule():
    assert breeding.ai_timing_advice("morning") == "evening_same_day"
    assert breeding.ai_timing_advice("evening") == "next_morning"


def test_next_heat_projects_21_day_cycles():
    base = TODAY - timedelta(days=20)
    assert breeding.next_heat_from(base, TODAY) == base + timedelta(days=21)
    assert breeding.next_heat_from(TODAY + timedelta(days=3), TODAY) == TODAY + timedelta(days=3)
    # within the +/-2 day window the current cycle is still shown
    assert breeding.next_heat_from(TODAY - timedelta(days=22), TODAY) == TODAY - timedelta(days=1)


def _cow(**kw) -> Animal:
    base = {"id": 1, "farmer_id": 1, "tag_id": "123456789012", "name": "Test", "species": "cow", "sex": "F", "status": "milking",
                "lactation_number": 2, "last_calving_date": TODAY - timedelta(days=100), "is_pregnant": False, "last_heat_date": None}
    base.update(kw)
    return Animal(**base)


def test_status_pregnant_after_positive_check():
    a = _cow(is_pregnant=True)
    ins = [Insemination(animal_id=1, date=TODAY - timedelta(days=90), method="AI", pregnancy_result="positive")]
    st = breeding.compute_status(a, ins, TODAY)
    assert st.state == "pregnant"
    assert st.days_pregnant == 90
    assert st.expected_calving_date == TODAY - timedelta(days=90) + timedelta(days=280)
    assert st.dry_off_date == st.expected_calving_date - timedelta(days=60)


def test_status_inseminated_has_check_and_return_heat():
    ins = [Insemination(animal_id=1, date=TODAY - timedelta(days=10), method="AI", pregnancy_result="pending")]
    st = breeding.compute_status(_cow(), ins, TODAY)
    assert st.state == "inseminated"
    assert st.pregnancy_check_date == TODAY + timedelta(days=50)
    assert st.next_heat_date == TODAY + timedelta(days=11)


def test_repeat_breeder_after_three_failed_ai():
    ins = [Insemination(animal_id=1, date=TODAY - timedelta(days=d), method="AI", pregnancy_result="negative") for d in (25, 46, 67)]
    st = breeding.compute_status(_cow(), ins, TODAY)
    assert st.repeat_breeder is True


def test_calf_is_not_applicable():
    st = breeding.compute_status(_cow(status="calf", last_calving_date=None), [], TODAY)
    assert st.state == "not_applicable"


# ------------------------------------------------------------------ vaccines
def test_vaccine_plan_overdue_and_done():
    a = _cow(date_of_birth=TODAY - timedelta(days=4 * 365))
    hist = [Vaccination(animal_id=1, vaccine_code="FMD", kind="vaccine", date_given=TODAY - timedelta(days=200)),
            Vaccination(animal_id=1, vaccine_code="LSD", kind="vaccine", date_given=TODAY - timedelta(days=30))]
    plan = {d.code: d for d in vaccines.plan_for_animal(a, hist, TODAY)}
    assert plan["FMD"].status == "overdue"
    assert plan["LSD"].status in ("upcoming", "done")
    assert "BRU" in plan and plan["BRU"].status == "not_applicable"  # adult cow is outside the 4-8 month window


def test_young_calf_first_doses():
    calf = _cow(status="calf", date_of_birth=TODAY - timedelta(days=100), lactation_number=0, last_calving_date=None)
    plan = {d.code: d for d in vaccines.plan_for_animal(calf, [], TODAY)}
    assert plan["FMD"].due_date == vaccines.add_months(calf.date_of_birth, 4)
    assert plan["FMD"].status in ("due_soon", "upcoming")
    assert plan["DEWORM"].status == "due_soon" and plan["DEWORM"].due_date == TODAY  # never given: due now


def test_brucellosis_only_for_female_calves():
    male = _cow(sex="M", status="calf", date_of_birth=TODAY - timedelta(days=150), lactation_number=0, last_calving_date=None)
    plan = {d.code: d for d in vaccines.plan_for_animal(male, [], TODAY)}
    assert plan.get("BRU") is None or plan["BRU"].status == "not_applicable"


def test_schedule_marked_as_demo():
    sched = vaccines.load_schedule()
    assert "demo" in sched["status"].lower()


# ------------------------------------------------------------------ ration
def _plan(**kw):
    return ration.solve(ration.RationInput(**{"weight_kg": 400, "milk_litres": 10, "fat_pct": 4.0, **kw}))


def test_requirements_increase_with_milk():
    lo = ration.requirements(ration.RationInput(weight_kg=400, milk_litres=5))
    hi = ration.requirements(ration.RationInput(weight_kg=400, milk_litres=15))
    assert hi.tdn_kg > lo.tdn_kg and hi.cp_kg > lo.cp_kg and hi.dmi_kg >= lo.dmi_kg


def test_least_cost_ration_meets_constraints():
    p = _plan()
    assert p["feasible"]
    req, sup = p["requirements"], p["supplied"]
    assert sup["cp_kg"] >= req["cp_kg"] * 0.999
    assert sup["tdn_kg"] >= req["tdn_kg"] * 0.999
    assert abs(sup["dm_kg"] - req["dmi_kg"]) <= req["dmi_kg"] * 0.051
    assert p["balance"]["roughage_dm_pct"] >= 49.9
    assert p["daily_cost"] > 0
    assert any(s["code"] == "mineral_mixture" for s in p["supplements"])


def test_cheaper_feed_price_changes_plan_cost():
    base = _plan()
    cheap = _plan(prices={"cattle_feed": 10.0, "mustard_cake": 15.0})
    assert cheap["daily_cost"] <= base["daily_cost"]


def test_restricted_feeds_can_be_infeasible():
    p = _plan(milk_litres=25, available_feeds=["paddy_straw"])
    assert p["feasible"] is False


@pytest.mark.parametrize("kw", [{"weight_kg": 50}, {"milk_litres": 80}, {"fat_pct": 20}])
def test_ration_rejects_bad_input(kw):
    with pytest.raises(ValueError):
        _plan(**kw)


# ------------------------------------------------------------------ yield monitor
def _series(days=30, level=10.0, drop_last=0, factor=1.0, noise=0.0):
    out = []
    for i in range(days, 0, -1):
        d = TODAY - timedelta(days=i)
        v = level * (1 + noise * ((i * 7919) % 11 - 5) / 5)
        if i <= drop_last:
            v *= factor
        out.append((d, v))
    return out


def test_drop_detected_on_injected_30pct_drop():
    res = yield_monitor.detect_drop(_series(drop_last=2, factor=0.7, noise=0.04), TODAY)
    assert res.flagged and res.severity in ("medium", "high")
    assert 0.25 <= res.drop_pct <= 0.35


def test_normal_noise_not_flagged():
    assert not yield_monitor.detect_drop(_series(noise=0.06), TODAY).flagged


def test_single_low_day_not_flagged():
    s = _series()
    s[-1] = (s[-1][0], 6.0)
    assert not yield_monitor.detect_drop(s, TODAY).flagged


def test_not_enough_data():
    assert yield_monitor.detect_drop(_series(days=5), TODAY).reason == "not_enough_data"


def test_seeded_gauri_drop_and_forecast(db, animal):
    g = animal("Gauri")
    res = yield_monitor.check_animal(db, g, TODAY)
    assert res.flagged
    fc = yield_monitor.forecast_animal(db, g, TODAY - timedelta(days=1))
    assert fc["method"] in ("wood", "holt") and len(fc["points"]) == 7
    assert all(p["litres"] >= 0 for p in fc["points"])
    assert not yield_monitor.check_animal(db, animal("Bhuri"), TODAY).flagged


def test_holt_forecast_trend():
    out = yield_monitor.holt_forecast([10, 10.2, 10.4, 10.6, 10.8, 11.0], 3)
    assert out[0] < out[-1]


# ------------------------------------------------------------------ weather
def test_thi_formula_known_values():
    assert weather.thi(35, 40) == pytest.approx(82.79, abs=0.01)  # 95 - 0.33 * 37
    assert weather.stress_level(70) == "none"
    assert weather.stress_level(75) == "mild"
    assert weather.stress_level(80) == "moderate"
    assert weather.stress_level(90) == "severe"


def test_mock_forecast_deterministic_and_heatwave():
    a = weather.mock_forecast(21.9, 77.9, TODAY, 3)
    b = weather.mock_forecast(21.9, 77.9, TODAY, 3)
    assert a == b and len(a["days"]) == 3 and a["is_mock"]
    hw = weather.mock_forecast(21.9, 77.9, TODAY, 3, scenario="heatwave")
    assert weather.heat_stress_assessment(hw)["level"] in ("moderate", "severe")


def test_forecast_falls_back_to_mock_when_live_fails(monkeypatch):
    import httpx

    monkeypatch.setattr(weather, "get_settings", lambda: type("S", (), {"weather_provider": "auto", "weather_timeout_s": 1})())
    monkeypatch.setattr(weather, "open_meteo_forecast", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("blocked")))
    weather._cache.clear()
    fc = weather.forecast(21.0, 77.0, TODAY)
    assert fc["is_mock"] and "fallback_reason" in fc
    weather._cache.clear()


# ------------------------------------------------------------------ earnings
def test_milk_rate_two_axis_pricing(farmer):
    rate_cow = earnings.milk_rate(farmer, "cow", 4.0, 8.5)
    expected = 1.03 * (0.04 * 400 + 0.085 * 250)
    assert rate_cow == pytest.approx(expected, rel=0.01)
    assert earnings.milk_rate(farmer, "buffalo", 7.0, 9.0) > rate_cow


def test_flat_pricing(farmer):
    farmer.milk_price_mode = "flat"
    farmer.flat_price_per_litre = 42
    assert earnings.milk_rate(farmer, "cow", None, None) == 42


def test_earnings_summary_has_profit_per_animal(db, farmer):
    s = earnings.summary(db, farmer, TODAY - timedelta(days=7), TODAY - timedelta(days=1))
    assert s["totals"]["litres"] > 0 and s["totals"]["income"] > 0
    names = {r["animal_name"] for r in s["animals"]}
    assert {"Gauri", "Bhuri"} <= names
    row = next(r for r in s["animals"] if r["animal_name"] == "Bhuri")
    assert row["profit"] == pytest.approx(row["income"] - row["feed_cost"], abs=1.0)  # each value is rounded
