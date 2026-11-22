import asyncio
import json
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import httpx
import respx
import time_machine
from hypothesis import given, settings
from hypothesis import strategies as st

from app.context import ToolContext
from app.money import quantize_money
from app.tools.datetime.business_days.schemas import BusinessDaysInput
from app.tools.datetime.business_days.tool import business_days
from app.tools.energy.carbon_footprint.schemas import CarbonInput
from app.tools.energy.carbon_footprint.tool import calculate_carbon_footprint
from app.tools.energy.cheapest_hours.schemas import CheapestHoursInput
from app.tools.energy.cheapest_hours.tool import cheapest_hours
from app.tools.energy.omie.schemas import OmieInput
from app.tools.energy.omie.series import OMIE_URL
from app.tools.energy.omie.tool import omie_prices
from app.tools.energy.pvpc_hourly.schemas import PvpcInput
from app.tools.energy.pvpc_hourly.series import ESIOS_URL
from app.tools.energy.pvpc_hourly.tool import pvpc_hourly
from app.tools.energy.self_consumption_payback.schemas import SelfConsumptionInput
from app.tools.energy.self_consumption_payback.tool import calculate_self_consumption_payback
from app.tools.energy.tariff_simulator.schemas import TariffSimulatorInput
from app.tools.energy.tariff_simulator.tool import simulate_tariffs
from app.tools.finance.break_even.schemas import BreakEvenInput
from app.tools.finance.break_even.tool import calculate_break_even
from app.tools.finance.budget_variance.schemas import BudgetVarianceInput
from app.tools.finance.budget_variance.tool import budget_variance
from app.tools.finance.business_kpi.schemas import BusinessKpiInput
from app.tools.finance.business_kpi.tool import calculate_business_kpi
from app.tools.finance.cashflow_13w.schemas import Cashflow13wInput
from app.tools.finance.cashflow_13w.tool import cashflow_13w
from app.tools.finance.discounts.schemas import DiscountsInput
from app.tools.finance.discounts.tool import calculate_discounts
from app.tools.finance.ebitda.schemas import EbitdaInput
from app.tools.finance.ebitda.tool import calculate_ebitda
from app.tools.finance.factoring_simulation.schemas import FactoringSimulationInput
from app.tools.finance.factoring_simulation.tool import factoring_simulation
from app.tools.finance.invoice_aging.schemas import InvoiceAgingInput
from app.tools.finance.invoice_aging.tool import invoice_aging
from app.tools.finance.kpi_status.schemas import KpiStatusInput
from app.tools.finance.kpi_status.tool import kpi_status
from app.tools.finance.loan_schedule.schemas import LoanInput
from app.tools.finance.loan_schedule.tool import loan_schedule
from app.tools.finance.vat.schemas import VatInput
from app.tools.finance.vat.tool import calculate_vat
from app.tools.legal.collective_agreement.schemas import CollectiveAgreementInput
from app.tools.legal.collective_agreement.tool import collective_agreement
from app.tools.legal.company_risk.schemas import CompanyRiskInput
from app.tools.legal.company_risk.tool import company_risk
from app.tools.legal.severance_calc.schemas import DismissalType, SeveranceInput
from app.tools.legal.severance_calc.tool import calculate_severance
from app.tools.procurement.detect_price_increase.schemas import PriceIncreaseInput
from app.tools.procurement.detect_price_increase.tool import detect_price_increase
from app.tools.sim.hiring_simulator.schemas import HiringSimulatorInput
from app.tools.sim.hiring_simulator.tool import hiring_simulator
from app.tools.sim.solar_payback.schemas import SolarPaybackInput
from app.tools.sim.solar_payback.tool import solar_payback
from app.tools.units.convert.schemas import UnitsConvertInput
from app.tools.units.convert.tool import convert

CTX = ToolContext(request_id="property")


@settings(max_examples=40, deadline=None)
@given(
    amount=st.decimals(min_value=Decimal("0"), max_value=Decimal("1000000"), places=2),
    rate=st.decimals(min_value=Decimal("0"), max_value=Decimal("100"), places=2),
)
def test_vat_add_keeps_base_and_total_consistent(amount: Decimal, rate: Decimal) -> None:
    output = asyncio.run(
        calculate_vat(VatInput.model_validate({"amount": amount, "rate": rate}), CTX)
    ).data

    assert output.base_amount == amount.quantize(Decimal("0.01"))
    assert output.vat_amount >= 0
    assert output.total_amount == output.base_amount + output.vat_amount


@settings(max_examples=40, deadline=None)
@given(
    amount=st.decimals(min_value=Decimal("0"), max_value=Decimal("1000000"), places=2),
    discounts=st.lists(
        st.decimals(min_value=Decimal("0"), max_value=Decimal("100"), places=2),
        min_size=1,
        max_size=4,
    ),
)
def test_discounts_are_bounded(amount: Decimal, discounts: list[Decimal]) -> None:
    output = asyncio.run(
        calculate_discounts(
            DiscountsInput.model_validate({"amount": amount, "discounts": discounts}),
            CTX,
        )
    ).data

    assert output.final_amount <= output.original_amount
    assert output.discount_amount >= 0
    assert output.final_amount == output.original_amount - output.discount_amount
    assert Decimal("0") <= output.effective_discount_pct <= Decimal("100")


@settings(max_examples=25, deadline=None)
@given(
    principal=st.decimals(min_value=Decimal("1"), max_value=Decimal("1000000"), places=2),
    rate=st.decimals(min_value=Decimal("0"), max_value=Decimal("30"), places=2),
    term=st.integers(min_value=1, max_value=120),
    loan_type=st.sampled_from(["french", "italian"]),
)
def test_loan_schedule_closes_at_zero(
    principal: Decimal, rate: Decimal, term: int, loan_type: str
) -> None:
    output = asyncio.run(
        loan_schedule(
            LoanInput.model_validate(
                {
                    "principal": principal,
                    "annual_rate": rate,
                    "term_months": term,
                    "type": loan_type,
                }
            ),
            CTX,
        )
    ).data

    assert len(output.schedule) == term
    assert output.schedule[-1].balance == Decimal("0.00")
    assert sum((item.principal for item in output.schedule), Decimal("0.00")) == output.principal
    assert output.total_paid == output.principal + output.total_interest


@settings(max_examples=30, deadline=None)
@given(start=st.dates(date(2026, 1, 1), date(2026, 12, 1)))
def test_business_days_are_bounded_by_calendar_days(start: date) -> None:
    end = start + timedelta(days=60)
    output = asyncio.run(
        business_days(
            BusinessDaysInput.model_validate({"start": start, "end": end}),
            CTX,
        )
    ).data

    assert output.calendar_days == 60
    assert 0 <= output.business_days <= output.calendar_days


@settings(max_examples=30, deadline=None)
@given(
    value=st.decimals(min_value=Decimal("-10000"), max_value=Decimal("10000"), places=2),
    precision=st.integers(min_value=0, max_value=8),
)
def test_units_identity_conversion(value: Decimal, precision: int) -> None:
    output = asyncio.run(
        convert(
            UnitsConvertInput.model_validate(
                {"value": value, "from_unit": "km", "to_unit": "km", "precision": precision}
            ),
            CTX,
        )
    ).data

    quantum = Decimal(1).scaleb(-precision)
    assert output.factor == Decimal("1")
    assert output.value == value.quantize(quantum, rounding=ROUND_HALF_UP)


@settings(max_examples=30, deadline=None)
@given(
    revenue=st.decimals(min_value=Decimal("0.01"), max_value=Decimal("1000000"), places=2),
    cogs=st.decimals(min_value=Decimal("0"), max_value=Decimal("1000000"), places=2),
    opex=st.decimals(min_value=Decimal("0"), max_value=Decimal("100000"), places=2),
    depreciation=st.decimals(min_value=Decimal("0"), max_value=Decimal("10000"), places=2),
)
def test_business_kpi_identities(
    revenue: Decimal, cogs: Decimal, opex: Decimal, depreciation: Decimal
) -> None:
    output = asyncio.run(
        calculate_business_kpi(
            BusinessKpiInput.model_validate(
                {
                    "revenue": revenue,
                    "cogs": cogs,
                    "operating_expenses": opex,
                    "depreciation_amortization": depreciation,
                }
            ),
            CTX,
        )
    ).data

    assert output.ebit == output.gross_profit - opex
    assert output.ebitda == output.ebit + depreciation
    assert output.working_capital == Decimal("0.00")


@settings(max_examples=30, deadline=None)
@given(
    revenue=st.decimals(min_value=Decimal("0"), max_value=Decimal("1000000"), places=2),
    cogs=st.decimals(min_value=Decimal("0"), max_value=Decimal("1000000"), places=2),
    opex=st.decimals(min_value=Decimal("0"), max_value=Decimal("100000"), places=2),
    depreciation=st.decimals(min_value=Decimal("0"), max_value=Decimal("10000"), places=2),
)
def test_ebitda_identity(
    revenue: Decimal, cogs: Decimal, opex: Decimal, depreciation: Decimal
) -> None:
    output = asyncio.run(
        calculate_ebitda(
            EbitdaInput.model_validate(
                {
                    "revenue": revenue,
                    "cogs": cogs,
                    "operating_expenses": opex,
                    "depreciation_amortization": depreciation,
                }
            ),
            CTX,
        )
    ).data

    assert output.ebit == output.ebitda - depreciation


@settings(max_examples=30, deadline=None)
@given(
    fixed_costs=st.decimals(min_value=Decimal("0"), max_value=Decimal("1000000"), places=2),
    variable_cost=st.decimals(min_value=Decimal("0"), max_value=Decimal("1000"), places=2),
    margin=st.decimals(min_value=Decimal("0.01"), max_value=Decimal("1000"), places=2),
    target_profit=st.decimals(min_value=Decimal("0"), max_value=Decimal("100000"), places=2),
)
def test_break_even_units_cover_costs(
    fixed_costs: Decimal, variable_cost: Decimal, margin: Decimal, target_profit: Decimal
) -> None:
    price = variable_cost + margin
    output = asyncio.run(
        calculate_break_even(
            BreakEvenInput.model_validate(
                {
                    "fixed_costs": fixed_costs,
                    "variable_cost_per_unit": variable_cost,
                    "price_per_unit": price,
                    "target_profit": target_profit,
                }
            ),
            CTX,
        )
    ).data

    assert Decimal(output.break_even_units) * price >= fixed_costs
    assert output.units_for_target_profit >= output.break_even_units


@settings(max_examples=25, deadline=None)
@given(
    opening=st.decimals(min_value=Decimal("-10000"), max_value=Decimal("10000"), places=2),
    inflows=st.lists(
        st.decimals(min_value=Decimal("0"), max_value=Decimal("10000"), places=2),
        min_size=13,
        max_size=13,
    ),
    outflows=st.lists(
        st.decimals(min_value=Decimal("0"), max_value=Decimal("10000"), places=2),
        min_size=13,
        max_size=13,
    ),
)
def test_cashflow_closing_balance_chain(
    opening: Decimal, inflows: list[Decimal], outflows: list[Decimal]
) -> None:
    output = asyncio.run(
        cashflow_13w(
            Cashflow13wInput.model_validate(
                {
                    "opening_balance": opening,
                    "weekly_inflows": inflows,
                    "weekly_outflows": outflows,
                }
            ),
            CTX,
        )
    ).data
    expected_end = opening + sum(
        (inflow - outflow for inflow, outflow in zip(inflows, outflows, strict=True)),
        Decimal("0.00"),
    )

    assert output.end_balance == expected_end
    assert output.min_balance <= output.end_balance
    assert output.weeks_with_negative_balance == sum(
        week.closing_balance < 0 for week in output.weeks
    )


@settings(max_examples=40, deadline=None)
@given(
    electricity=st.decimals(min_value=0, max_value=10000, places=2),
    gas=st.decimals(min_value=0, max_value=10000, places=2),
)
def test_carbon_scopes_are_additive(electricity: Decimal, gas: Decimal) -> None:
    output = asyncio.run(
        calculate_carbon_footprint(
            CarbonInput.model_validate({"electricity_kwh": electricity, "gas_kwh": gas}),
            CTX,
        )
    ).data

    assert output.total_kgco2e == (
        output.scope1_kgco2e + output.scope2_kgco2e + output.scope3_kgco2e
    )
    assert sum(item.emissions_kgco2e for item in output.by_source) == output.total_kgco2e


@settings(max_examples=40, deadline=None)
@given(
    consumption=st.decimals(min_value=0, max_value=10000, places=2),
    peak_share=st.decimals(min_value=0, max_value=100, places=2),
)
def test_tariff_ranking_is_consistent(consumption: Decimal, peak_share: Decimal) -> None:
    output = asyncio.run(
        simulate_tariffs(
            TariffSimulatorInput.model_validate(
                {
                    "annual_consumption_kwh": consumption,
                    "peak_share_pct": peak_share,
                    "contracted_power_kw": "4.6",
                    "tariffs": [
                        {
                            "name": "A",
                            "power_price_eur_kw_year": "40",
                            "energy_price_peak_eur_kwh": "0.22",
                            "energy_price_valley_eur_kwh": "0.14",
                            "standing_charge_eur_month": "2",
                        },
                        {
                            "name": "B",
                            "power_price_eur_kw_year": "35",
                            "energy_price_peak_eur_kwh": "0.19",
                            "energy_price_valley_eur_kwh": "0.12",
                            "standing_charge_eur_month": "3",
                        },
                    ],
                }
            ),
            CTX,
        )
    ).data
    costs = [item.annual_cost for item in output.ranking]

    assert costs == sorted(costs)
    assert [item.rank for item in output.ranking] == list(range(1, len(costs) + 1))
    assert [item.is_cheapest for item in output.ranking] == [
        item.rank == 1 for item in output.ranking
    ]
    assert all(
        item.savings_vs_most_expensive == max(costs) - item.annual_cost for item in output.ranking
    )


@settings(max_examples=20, deadline=None)
@given(price=st.decimals(min_value=Decimal("0.10"), max_value=Decimal("0.50"), places=2))
def test_payback_is_not_earlier_than_simple_payback(price: Decimal) -> None:
    output = asyncio.run(
        calculate_self_consumption_payback(
            SelfConsumptionInput.model_validate(
                {
                    "installation_kwp": "5",
                    "annual_production_kwh": "7000",
                    "self_consumption_pct": "60",
                    "capex": "5000",
                    "electricity_price_eur_kwh": price,
                    "export_price_eur_kwh": "0.06",
                    "annual_opex": "50",
                    "degradation_pct": "0.5",
                    "years": 25,
                }
            ),
            CTX,
        )
    ).data

    assert output.simple_payback_years is not None
    assert output.payback_years is not None
    assert output.payback_years >= output.simple_payback_years - Decimal("0.01")


@settings(max_examples=40, deadline=None)
@given(
    previous=st.decimals(min_value=Decimal("0"), max_value=Decimal("1000"), places=2),
    current=st.decimals(min_value=Decimal("0"), max_value=Decimal("1000"), places=2),
)
def test_detect_price_increase_change_is_consistent(previous: Decimal, current: Decimal) -> None:
    output = asyncio.run(
        detect_price_increase(
            PriceIncreaseInput.model_validate(
                {
                    "items": [
                        {
                            "supplier": "Proveedor",
                            "description": "Producto",
                            "previous_unit_price": previous,
                            "current_unit_price": current,
                        }
                    ]
                }
            ),
            CTX,
        )
    ).data
    alert = output.alerts[0]

    assert alert.change_amount == quantize_money(current - previous)
    assert alert.is_new_price is (previous == 0)
    assert (alert.change_pct is None) is alert.is_new_price
    assert output.anomalous_count == sum(item.is_anomalous for item in output.alerts)


_FIXTURES = Path(__file__).parent / "fixtures"
_ESIOS_PAYLOAD = json.loads((_FIXTURES / "esios-pvpc-2026-11-13.json").read_text(encoding="utf-8"))
_OMIE_PAYLOAD = (_FIXTURES / "marginalpdbc_20261113.1").read_text(encoding="latin-1")


@settings(max_examples=15, deadline=None)
@given(component=st.sampled_from(["total", "energy"]), zone=st.sampled_from(["peninsula", "ceuta"]))
def test_pvpc_prices_are_bounded_by_extremes(component: str, zone: str) -> None:
    with respx.mock, time_machine.travel("2026-11-13T12:00:00Z", tick=False):
        respx.get(ESIOS_URL).mock(return_value=httpx.Response(200, json=_ESIOS_PAYLOAD))
        output = asyncio.run(
            pvpc_hourly(
                PvpcInput.model_validate(
                    {"date": "2026-11-13", "zone": zone, "component": component}
                ),
                CTX,
            )
        ).data

    prices = [item.price_eur_kwh for item in output.hours]
    assert [item.hour for item in output.hours] == list(range(24))
    assert output.min_price == min(prices)
    assert output.max_price == max(prices)
    assert output.min_price <= output.avg_price <= output.max_price


@settings(max_examples=15, deadline=None)
@given(
    hours_needed=st.integers(min_value=1, max_value=24),
    contiguous=st.booleans(),
    consumption=st.one_of(
        st.none(), st.decimals(min_value=Decimal("0.01"), max_value=1000, places=2)
    ),
)
def test_cheapest_hours_are_ordered_and_bounded(
    hours_needed: int, contiguous: bool, consumption: Decimal | None
) -> None:
    with respx.mock, time_machine.travel("2026-11-13T12:00:00Z", tick=False):
        respx.get(ESIOS_URL).mock(return_value=httpx.Response(200, json=_ESIOS_PAYLOAD))
        output = asyncio.run(
            cheapest_hours(
                CheapestHoursInput.model_validate(
                    {
                        "date": "2026-11-13",
                        "hours_needed": hours_needed,
                        "contiguous": contiguous,
                        "consumption_kwh": consumption,
                    }
                ),
                CTX,
            )
        ).data

    hours = [item.hour for item in output.selected_hours]
    prices = [item.price_eur_kwh for item in output.selected_hours]
    assert hours == sorted(hours)
    assert len(hours) == hours_needed
    assert output.end_hour - output.start_hour >= hours_needed
    if contiguous:
        assert output.end_hour - output.start_hour == hours_needed
    assert min(prices) <= output.avg_price <= max(prices)
    if consumption is not None:
        assert output.estimated_cost == quantize_money(consumption * output.avg_price)


@settings(max_examples=10, deadline=None)
@given(zone=st.sampled_from(["es", "pt"]))
def test_omie_series_is_bounded(zone: str) -> None:
    with respx.mock, time_machine.travel("2026-11-13T14:00:00Z", tick=False):
        respx.get(OMIE_URL).mock(return_value=httpx.Response(200, text=_OMIE_PAYLOAD))
        output = asyncio.run(
            omie_prices(OmieInput.model_validate({"date": "2026-11-13", "zone": zone}), CTX)
        ).data

    prices = [item.price_eur_kwh for item in output.periods]
    assert output.period_count == len(prices) == 96
    assert [item.period for item in output.periods] == list(range(1, 97))
    assert output.min_price == min(prices)
    assert output.max_price == max(prices)
    assert output.min_price <= output.avg_price <= output.max_price


@settings(max_examples=15, deadline=None)
@given(
    start=st.dates(min_value=date(2005, 1, 1), max_value=date(2020, 12, 31)),
    days=st.integers(min_value=1, max_value=7000),
    salary=st.decimals(min_value=Decimal("1000"), max_value=Decimal("100000"), places=2),
    kind=st.sampled_from(list(DismissalType)),
)
def test_severance_is_bounded(start: date, days: int, salary: Decimal, kind: DismissalType) -> None:
    output = asyncio.run(
        calculate_severance(
            SeveranceInput.model_validate(
                {
                    "start_date": start.isoformat(),
                    "end_date": (start + timedelta(days=days)).isoformat(),
                    "gross_annual_salary": salary,
                    "dismissal_type": kind.value,
                }
            ),
            CTX,
        )
    ).data

    assert output.days_of_service == days
    assert output.amount >= 0
    assert output.indemnity_days > 0
    if output.cap_applied:
        assert output.indemnity_days in {
            Decimal("360.00"),
            Decimal("720.00"),
            Decimal("1260.00"),
        }


@settings(max_examples=15, deadline=None)
@given(
    cnae=st.sampled_from(["5610", "5611", "5621", "9999"]),
    province=st.sampled_from(["Madrid", "Valencia"]),
    year=st.integers(min_value=2025, max_value=2027),
)
def test_collective_agreement_confidence_ladder(cnae: str, province: str, year: int) -> None:
    output = asyncio.run(
        collective_agreement(
            CollectiveAgreementInput.model_validate(
                {"cnae": cnae, "province": province, "year": year}
            ),
            CTX,
        )
    ).data

    assert output.confidence in {
        Decimal("0.00"),
        Decimal("0.55"),
        Decimal("0.70"),
        Decimal("0.95"),
    }
    assert output.cnae == cnae
    assert output.province == province
    if output.agreement_name is None:
        assert output.minimum_annual_salary is None
        assert output.needs_review is True


@settings(max_examples=15, deadline=None)
@given(
    headcount=st.integers(min_value=1, max_value=10),
    salary=st.decimals(min_value=Decimal("1000"), max_value=Decimal("100000"), places=2),
    rate=st.decimals(min_value=0, max_value=60, places=2),
    hiring_cost=st.decimals(min_value=0, max_value=1000, places=2),
)
def test_hiring_costs_are_consistent(
    headcount: int, salary: Decimal, rate: Decimal, hiring_cost: Decimal
) -> None:
    output = asyncio.run(
        hiring_simulator(
            HiringSimulatorInput.model_validate(
                {
                    "role_title": "Puesto",
                    "headcount": headcount,
                    "gross_annual_salary": salary,
                    "employer_contribution_rate_pct": rate,
                    "recruitment_cost_per_hire": hiring_cost,
                }
            ),
            CTX,
        )
    ).data

    assert output.total_annual_employer_cost == quantize_money(
        output.employer_cost_per_employee * Decimal(headcount)
    )
    assert output.one_off_costs == quantize_money(hiring_cost * Decimal(headcount))
    assert output.first_year_total_cost == quantize_money(
        output.total_annual_employer_cost + output.one_off_costs
    )
    assert output.payback_months is None


@settings(max_examples=10, deadline=None)
@given(
    consumption=st.decimals(min_value=Decimal("1000"), max_value=20000, places=2),
    pv_kwp=st.decimals(min_value=Decimal("1"), max_value=20, places=2),
    capex=st.decimals(min_value=Decimal("100"), max_value=50000, places=2),
    years=st.integers(min_value=1, max_value=10),
)
def test_solar_cashflows_are_monotonic(
    consumption: Decimal, pv_kwp: Decimal, capex: Decimal, years: int
) -> None:
    output = asyncio.run(
        solar_payback(
            SolarPaybackInput.model_validate(
                {
                    "annual_consumption_kwh": consumption,
                    "pv_kwp": pv_kwp,
                    "capex": capex,
                    "years": years,
                    "include_cashflows": True,
                }
            ),
            CTX,
        )
    ).data

    cashflows = output.cashflows or []
    assert len(cashflows) == years
    assert [item.year for item in cashflows] == list(range(1, years + 1))
    assert all(
        cashflows[index].cumulative <= cashflows[index + 1].cumulative
        for index in range(len(cashflows) - 1)
    )
    assert output.lifetime_savings >= cashflows[0].savings
    assert Decimal("0") < output.payback_years <= Decimal(years)


@settings(max_examples=10, deadline=None)
@given(
    company_name=st.sampled_from(
        [
            "Construcciones Ejemplo S.L.",
            "Empresa Sana S.L.",
            "Inversiones Delta S.L.",
            "Empresa Desconocida S.L.",
        ]
    ),
    include_borme=st.booleans(),
    include_concursal=st.booleans(),
    include_delinquency=st.booleans(),
)
def test_company_risk_levels_and_signal_order(
    company_name: str, include_borme: bool, include_concursal: bool, include_delinquency: bool
) -> None:
    output = asyncio.run(
        company_risk(
            CompanyRiskInput.model_validate(
                {
                    "company_name": company_name,
                    "include_borme": include_borme,
                    "include_concursal": include_concursal,
                    "include_delinquency": include_delinquency,
                }
            ),
            CTX,
        )
    ).data

    expected_sources: list[str] = []
    if include_borme:
        expected_sources.append("borme")
    if include_concursal:
        expected_sources.append("registro_concursal")
    assert output.sources_checked == expected_sources
    assert all(signal.source in output.sources_checked for signal in output.signals)

    if output.score is None:
        assert output.risk_level == "unknown"
    else:
        assert 0 <= output.score <= 100
        expected_level = "high" if output.score >= 60 else "medium" if output.score >= 30 else "low"
        assert output.risk_level == expected_level

    ranks = {"high": 0, "medium": 1, "low": 2}
    assert [
        (ranks.get(signal.severity, 3), -signal.date.toordinal()) for signal in output.signals
    ] == sorted(
        (ranks.get(signal.severity, 3), -signal.date.toordinal()) for signal in output.signals
    )


@settings(max_examples=25, deadline=None)
@given(
    pairs=st.lists(
        st.tuples(
            st.decimals(min_value=Decimal("0"), max_value=Decimal("10000"), places=2),
            st.decimals(min_value=Decimal("0"), max_value=Decimal("10000"), places=2),
        ),
        min_size=1,
        max_size=10,
    )
)
def test_budget_variance_totals_and_counts(
    pairs: list[tuple[Decimal, Decimal]],
) -> None:
    output = asyncio.run(
        budget_variance(
            BudgetVarianceInput.model_validate(
                {
                    "lines": [
                        {"item": f"L{i}", "planned": planned, "actual": actual}
                        for i, (planned, actual) in enumerate(pairs, start=1)
                    ]
                }
            ),
            CTX,
        )
    ).data

    planned_total = quantize_money(sum((planned for planned, _ in pairs), Decimal("0")))
    actual_total = quantize_money(sum((actual for _, actual in pairs), Decimal("0")))
    assert output.planned_total == planned_total
    assert output.actual_total == actual_total
    assert output.variance_total == quantize_money(actual_total - planned_total)
    counts = output.count_over_budget + output.count_under_budget + output.count_on_track
    assert counts == len(pairs)
    assert sum(line.variance for line in output.lines) == output.variance_total


@settings(max_examples=25, deadline=None)
@given(
    kpis=st.lists(
        st.tuples(
            st.decimals(min_value=Decimal("-1000"), max_value=Decimal("1000"), places=2),
            st.decimals(min_value=Decimal("-1000"), max_value=Decimal("1000"), places=2),
            st.booleans(),
        ),
        min_size=1,
        max_size=10,
    )
)
def test_kpi_status_counts_and_gap_sign(
    kpis: list[tuple[Decimal, Decimal, bool]],
) -> None:
    output = asyncio.run(
        kpi_status(
            KpiStatusInput.model_validate(
                {
                    "kpis": [
                        {
                            "name": f"kpi_{index}",
                            "value": value,
                            "target": target,
                            "direction": ("higher_is_better" if higher else "lower_is_better"),
                        }
                        for index, (value, target, higher) in enumerate(kpis, start=1)
                    ]
                }
            ),
            CTX,
        )
    ).data

    counts = output.green_count + output.yellow_count + output.red_count + output.unclassified_count
    assert counts == len(kpis)
    assert all(item.signal in {"green", "yellow", "red"} for item in output.kpis)
    for item in output.kpis:
        assert item.gap_to_target is not None
        if item.signal == "green":
            assert item.gap_to_target >= 0
        else:
            assert item.gap_to_target < 0


@settings(max_examples=25, deadline=None)
@given(
    invoices=st.lists(
        st.tuples(
            st.decimals(min_value=Decimal("0"), max_value=Decimal("10000"), places=2),
            st.integers(min_value=-100, max_value=200),
        ),
        min_size=1,
        max_size=10,
    )
)
def test_invoice_aging_bucket_totals_and_dso(
    invoices: list[tuple[Decimal, int]],
) -> None:
    reference_date = date(2026, 11, 13)
    output = asyncio.run(
        invoice_aging(
            InvoiceAgingInput.model_validate(
                {
                    "reference_date": reference_date,
                    "invoices": [
                        {
                            "invoice_id": f"F{index}",
                            "amount": amount,
                            "issue_date": reference_date + timedelta(days=offset - 30),
                            "due_date": reference_date + timedelta(days=offset),
                        }
                        for index, (amount, offset) in enumerate(invoices, start=1)
                    ],
                }
            ),
            CTX,
        )
    ).data

    assert sum(bucket.count for bucket in output.buckets) == len(invoices)
    bucket_total = sum((bucket.total for bucket in output.buckets), Decimal("0"))
    assert bucket_total == output.outstanding_total
    assert output.paid_count == 0
    total = quantize_money(sum((amount for amount, _ in invoices), Decimal("0")))
    assert output.total_invoiced == total
    expected_dso = None if total == 0 else quantize_money(output.outstanding_total / total * 365)
    assert output.dso_estimate == expected_dso


@settings(max_examples=25, deadline=None)
@given(
    invoice_amount=st.decimals(min_value=Decimal("1"), max_value=Decimal("10000"), places=2),
    advance_pct=st.decimals(min_value=Decimal("1"), max_value=Decimal("100"), places=2),
    fee_pct=st.decimals(min_value=Decimal("0"), max_value=Decimal("100"), places=2),
    term_days=st.integers(min_value=1, max_value=365),
    monthly_fee=st.decimals(min_value=Decimal("0"), max_value=Decimal("100"), places=2),
)
def test_factoring_proceeds_reconcile_with_cost(
    invoice_amount: Decimal,
    advance_pct: Decimal,
    fee_pct: Decimal,
    term_days: int,
    monthly_fee: Decimal,
) -> None:
    output = asyncio.run(
        factoring_simulation(
            FactoringSimulationInput.model_validate(
                {
                    "invoice_amount": invoice_amount,
                    "advance_pct": advance_pct,
                    "fee_pct": fee_pct,
                    "term_days": term_days,
                    "monthly_fee": monthly_fee,
                }
            ),
            CTX,
        )
    ).data

    assert output.final_proceeds == quantize_money(output.invoice_amount - output.total_cost)
    reconcilied = output.day0_proceeds + output.reserve_amount - output.monthly_fee_total
    assert reconcilied == output.final_proceeds
    assert output.cost_pct >= 0
    assert output.effective_annual_cost_pct >= 0
    assert output.months_billed == (term_days + 29) // 30
