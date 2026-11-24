from collections.abc import Mapping
from typing import Any

from app.sim.pipeline import PipelineSpec, PipelineStep


def _carbon_params(
    payload: dict[str, Any], outputs: Mapping[str, dict[str, Any]]
) -> dict[str, Any]:
    params: dict[str, Any] = {"electricity_kwh": outputs["payback"]["self_consumed_kwh"]}
    factor = payload.get("carbon_factor_kg_per_kwh")
    if factor is not None:
        params["factor_overrides"] = {"electricity": factor}
    return params


SOLAR_INVESTMENT = PipelineSpec(
    name="sim.solar_investment",
    version="0.1.0",
    steps=(
        PipelineStep(
            name="payback",
            tool="sim.solar_payback",
            params=lambda payload, _: {
                "annual_consumption_kwh": payload["annual_consumption_kwh"],
                "pv_kwp": payload["pv_kwp"],
                "self_consumption_ratio": payload["self_consumption_ratio"],
                "specific_yield_kwh_per_kwp": payload["specific_yield_kwh_per_kwp"],
                "capex": payload["capex"],
                "electricity_price_eur_kwh": payload["electricity_price_eur_kwh"],
                "export_price_eur_kwh": payload["export_price_eur_kwh"],
                "degradation_pct": payload["degradation_pct"],
                "years": payload["years"],
                "discount_rate_pct": payload["discount_rate_pct"],
                "include_cashflows": False,
                "currency": payload["currency"],
            },
        ),
        PipelineStep(
            name="carbon",
            tool="energy.carbon_footprint",
            params=_carbon_params,
        ),
    ),
)
