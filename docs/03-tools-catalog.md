---
estado: MVP
version: 0.1.0
---

# Catálogo de herramientas

Este documento describe las **55 herramientas implementadas** (21 MVP y 34 v2). La definición canónica vive en código (decorador `@tool`); este catálogo es su reflejo navegable. El índice de las 55 specs (21 MVP, 34 v2 —34 implementadas— y 0 backlog) está en [`tools/README.md`](tools/README.md).

## Convenciones

- **Nombre:** `<dominio>.<accion>` en inglés (`finance.vat`).
- **Versión:** SemVer por herramienta (ver [`17-versioning.md`](17-versioning.md)).
- **Sobre de respuesta:** `{ success, tool, tool_version, data, metadata }` (ver [`01-architecture.md`](01-architecture.md)).
- **Clasificación de datos:** `public | business | personal | sensitive`.
- **Flags:** `read_only`, `idempotent`, `requires_confirmation`.
- **Importes:** `Decimal` serializado como string; nunca `float`.
- **Permisos:** scopes del tipo `dominio.accion`.

## Resumen de tools implementadas

Cada nombre enlaza a su spec detallada en [`docs/tools/`](tools/README.md).

| Dominio | Tools |
|---|---|
| Fechas | [`datetime.calc`](tools/datetime/calc.md), [`datetime.business_days`](tools/datetime/business_days.md), [`calendar.deadline_remaining`](tools/calendar/deadline_remaining.md) |
| Finanzas | [`finance.vat`](tools/finance/vat.md), [`finance.margin`](tools/finance/margin.md), [`finance.loan_schedule`](tools/finance/loan_schedule.md), [`finance.discounts`](tools/finance/discounts.md), [`finance.business_kpi`](tools/finance/business_kpi.md), [`finance.ebitda`](tools/finance/ebitda.md), [`finance.break_even`](tools/finance/break_even.md), [`finance.cashflow_13w`](tools/finance/cashflow_13w.md), [`finance.budget_variance`](tools/finance/budget_variance.md), [`finance.kpi_status`](tools/finance/kpi_status.md), [`finance.invoice_aging`](tools/finance/invoice_aging.md), [`finance.factoring_simulation`](tools/finance/factoring_simulation.md), [`finance.bank_transactions`](tools/finance/bank_transactions.md), [`finance.accounting_snapshot`](tools/finance/accounting_snapshot.md) |
| Validación | [`validate.spanish_id`](tools/validate/spanish_id.md), [`validate.iban`](tools/validate/iban.md), [`validate.email_phone`](tools/validate/email_phone.md), [`units.convert`](tools/units/convert.md) |
| Datos externos | [`currency.convert`](tools/currency/convert.md), [`weather.forecast`](tools/weather/forecast.md), [`geo.geocode`](tools/geo/geocode.md) |
| Compras | [`procurement.tpv_savings`](tools/procurement/tpv_savings.md), [`procurement.compare_offers`](tools/procurement/compare_offers.md), [`procurement.detect_price_increase`](tools/procurement/detect_price_increase.md), [`procurement.savings_ledger`](tools/procurement/savings_ledger.md), [`procurement.renewal_calendar`](tools/procurement/renewal_calendar.md), [`procurement.rfp_generation`](tools/procurement/rfp_generation.md) |
| Energía | [`energy.carbon_footprint`](tools/energy/carbon_footprint.md), [`energy.tariff_simulator`](tools/energy/tariff_simulator.md), [`energy.self_consumption_payback`](tools/energy/self_consumption_payback.md), [`energy.pvpc_hourly`](tools/energy/pvpc_hourly.md), [`energy.cheapest_hours`](tools/energy/cheapest_hours.md), [`energy.omie`](tools/energy/omie.md) |
| Agenda | [`calendar.list_events`](tools/calendar/list_events.md), [`calendar.create_event`](tools/calendar/create_event.md) |
| Documentos | [`documents.extract_invoice`](tools/documents/extract_invoice.md), [`documents.generate_invoice`](tools/documents/generate_invoice.md), [`qr.generate`](tools/qr/generate.md) |
| Alertas | [`alerts.contract_renewal`](tools/alerts/contract_renewal.md) |
| Legal | [`legal.severance_calc`](tools/legal/severance_calc.md), [`legal.collective_agreement`](tools/legal/collective_agreement.md), [`legal.company_risk`](tools/legal/company_risk.md) |
| Simuladores | [`sim.hiring_simulator`](tools/sim/hiring_simulator.md), [`sim.solar_payback`](tools/sim/solar_payback.md), [`sim.solar_investment`](tools/sim/solar_investment.md), [`sim.hiring_decision`](tools/sim/hiring_decision.md) |
| Diseño | [`design.palette`](tools/design/palette.md), [`design.typography`](tools/design/typography.md), [`design.layout`](tools/design/layout.md), [`design.system`](tools/design/system.md) |
| Subvenciones | [`grants.search_bdns`](tools/grants/search_bdns.md) |
| Auditoría web | [`audit.web_basic`](tools/audit/web_basic.md) |

---

## Fechas

### `datetime.calc` — v1.0.0

Cálculos de fecha deterministas: hoy, sumar/restar días, diferencias, día de la semana, semana ISO, trimestre y semestre.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`
- Permiso: `datetime.read` · Clasificación: `public`
- Proveedor: determinista · Caché: n/a

| Entrada | Tipo | Notas |
|---|---|---|
| `operation` | enum | `today`, `add_days`, `diff_days`, `weekday`, `week_info` |
| `date` | date | Opcional según operación |
| `date_b` | date | Para `diff_days` |
| `days` | int | Para `add_days` |
| `timezone` | str | Por defecto `Europe/Madrid` |

Salida: `{ operation, date, days_diff, weekday, weekday_name, iso_week, iso_year, quarter, semester, day_of_year }` según operación.

### `datetime.business_days` — v1.0.0

Días hábiles entre dos fechas excluyendo festivos nacionales, autonómicos y locales.

- `read_only: true`, `idempotent: true`
- Permiso: `datetime.read` · Clasificación: `public`
- Proveedor: dataset versionado `app/data/holidays_es.json` (generado por `scripts/generate_holidays.py`) · Caché: n/a

| Entrada | Tipo | Notas |
|---|---|---|
| `start` | date | Inclusivo |
| `end` | date | Exclusivo salvo `include_end=true` |
| `municipality_code` | str | Código INE, opcional para festivos locales |
| `community` | str | CCAA, opcional |
| `include_end` | bool | Por defecto `false` |

Salida: `{ business_days, calendar_days, holidays_applied: [...] }`. Los avisos de cobertura (p. ej. `local_holidays_unavailable`) van en `metadata.warnings`.

### `calendar.deadline_remaining` — v1.0.0

Días restantes para cierre de mes, trimestre o año.

- `read_only: true`, `idempotent: true`
- Permiso: `datetime.read` · Clasificación: `public`
- Proveedor: determinista

| Entrada | Tipo |
|---|---|
| `period` | enum: `month`, `quarter`, `year` |
| `reference_date` | date (opcional) |
| `community` | str (opcional) |
| `municipality_code` | str (opcional) |
| `timezone` | str (por defecto `Europe/Madrid`) |

Salida: `{ period, period_start, deadline, days_remaining, business_days_remaining, holidays_applied }`.

---

## Finanzas

### `finance.vat` — v1.0.0

Sumar, extraer o restar IVA de un importe.

- `read_only: true`, `idempotent: true`
- Permiso: `finance.calculate` · Clasificación: `business`
- Proveedor: determinista

| Entrada | Tipo | Notas |
|---|---|---|
| `amount` | Decimal (string) | |
| `rate` | Decimal | Por defecto 21 |
| `operation` | enum | `add`, `extract`, `remove` |

Salida: `{ base_amount, vat_rate, vat_amount, total_amount, currency }`. Redondeo `ROUND_HALF_UP` a 2 decimales.

### `finance.margin` — v1.0.0

Margen comercial y markup.

- `read_only: true`, `idempotent: true`
- Permiso: `finance.calculate` · Clasificación: `business`

| Entrada | Tipo | Notas |
|---|---|---|
| `cost` | Decimal | Opcional si se da `price` |
| `price` | Decimal | Opcional si se da `cost` |
| `margin_pct` | Decimal | Opcional para calcular precio |

Salida: `{ cost, price, margin_amount, margin_pct, markup_pct, currency }`; `margin_pct`/`markup_pct` pueden ser `null` con warning.

### `finance.loan_schedule` — v1.0.0

Cuota y cuadro de amortización.

- `read_only: true`, `idempotent: true`
- Permiso: `finance.calculate` · Clasificación: `business`

| Entrada | Tipo |
|---|---|
| `principal` | Decimal |
| `annual_rate` | Decimal (por defecto 0) |
| `term_months` | int |
| `type` | enum: `french`, `italian` |

Salida: `{ principal, annual_rate, term_months, type, monthly_payment, first_payment, last_payment, total_interest, total_paid, schedule: [{period, payment, interest, principal, balance}], currency }`. En `italian`, `monthly_payment` es `null`.

### `finance.discounts` — v1.0.0

Descuentos sucesivos y cálculo del precio original.

- `read_only: true`, `idempotent: true`
- Permiso: `finance.calculate` · Clasificación: `business`

| Entrada | Tipo |
|---|---|
| `amount` | Decimal |
| `discounts` | list[Decimal] (1–10 elementos) |
| `operation` | enum: `apply`, `reverse` |

Salida: `{ original_amount, final_amount, discount_amount, effective_discount_pct, currency }`.

### `finance.business_kpi` — v0.1.0 (v2)

Márgenes, rentabilidad, ciclo de caja y liquidez desde un estado financiero resumido.

- `read_only: true`, `idempotent: true` · Permiso: `finance.read` · Clasificación: `business`
- Entradas no negativas y `period_days` 30–366; ver [spec](tools/finance/business_kpi.md).
- Salida: márgenes, EBIT/EBITDA, DSO/DPO/DIO, CCC, `current_ratio` y `working_capital`; ratios `null` con `undefined_ratio`.

### `finance.ebitda` — v0.1.0 (v2)

EBITDA, EBITDA ajustado y EBIT con márgenes.

- `read_only: true`, `idempotent: true` · Permiso: `finance.read` · Clasificación: `business`
- Partidas no recurrentes: ingresos se restan y gastos se suman; ver [spec](tools/finance/ebitda.md).
- Salida: `{ ebitda, adjusted_ebitda, ebit, ebitda_margin_pct, adjusted_ebitda_margin_pct, ebit_margin_pct, currency }`.

### `finance.break_even` — v0.1.0 (v2)

Punto de equilibrio unitario, objetivo de beneficio y margen de seguridad.

- `read_only: true`, `idempotent: true` · Permiso: `finance.read` · Clasificación: `business`
- `contribution_margin_per_unit <= 0` devuelve `invalid_params`; ver [spec](tools/finance/break_even.md).
- Salida: margen de contribución, unidades e ingresos de equilibrio, unidades para objetivo y margen de seguridad.

### `finance.cashflow_13w` — v0.1.0 (v2)

Previsión de tesorería a 13 semanas a partir de flujos agregados.

- `read_only: true`, `idempotent: true` · Permiso: `finance.read` · Clasificación: `business`
- Listas de exactamente 13 importes no negativos; `opening_balance` puede ser negativo; ver [spec](tools/finance/cashflow_13w.md).
- Salida: saldo semanal, `end_balance`, `min_balance`, `min_week` y `weeks_with_negative_balance`.

### `finance.budget_variance` — v0.1.0 (v2)

Desviación de partidas presupuestadas frente a importes reales.

- `read_only: true`, `idempotent: true` · Permiso: `finance.read` · Clasificación: `business`
- `variance = actual - planned`; positivo es sobrepresupuesto; ver [spec](tools/finance/budget_variance.md).
- Salida: desviación, ratio y estado por partida, totales y conteo de avisos (`undefined_ratio` si `planned = 0`).

### `finance.kpi_status` — v0.1.0 (v2)

Semáforo de KPIs con umbrales explícitos o banda implícita alrededor del objetivo.

- `read_only: true`, `idempotent: true` · Permiso: `finance.read` · Clasificación: `business`
- `direction` define si el valor alto es mejor; `gap_to_target` positivo significa mejor que el objetivo; ver [spec](tools/finance/kpi_status.md).
- Salida: estado por KPI y `signal` global; sin umbrales ni target, `signal = null`.

### `finance.invoice_aging` — v0.1.0 (v2)

Aging de facturas, cobros esperados y DSO estimado desde fechas aportadas.

- `read_only: true`, `idempotent: true` · Permiso: `finance.read` · Clasificación: `business`
- Pagada solo si `paid_date <= reference_date`; buckets `current`, `1-30`, `31-60`, `61-90` y `90+`; ver [spec](tools/finance/invoice_aging.md).
- Salida: importes y recuentos por bucket, `dso_estimate`, totales y avisos.

### `finance.factoring_simulation` — v0.1.0 (v2)

Simulación determinista de cesión de facturas con anticipo, reserva y coste anualizado.

- `read_only: true`, `idempotent: true` · Permiso: `finance.read` · Clasificación: `business`
- Comisión sobre el importe total; cuota mensual por meses iniciados; ver [spec](tools/finance/factoring_simulation.md).
- Salida: `day0_proceeds`, `reserve_amount`, `final_proceeds`, `cost_pct`, `effective_annual_cost_pct` y avisos.

### `finance.bank_transactions` — v0.1.0 (v2)

Movimientos bancarios contabilizados de una cuenta de GoCardless en modo sandbox.

- `read_only: true`, `idempotent: true` · Permiso: `finance.read` · Clasificación: `sensitive`
- Solo `booked`; caché de 5 min por tenant, cuenta y rango; ver [spec](tools/finance/bank_transactions.md).
- Salida: movimientos, totales de entrada/salida, saldo neto, `last_updated` y avisos.

### `finance.accounting_snapshot` — v0.1.0 (v2)

Instantánea del plan de cuentas y los apuntes de Holded para un periodo.

- `read_only: true`, `idempotent: true` · Permiso: `finance.read` · Clasificación: `business`
- Paginación por `cursor` con `limit=200`; ver [spec](tools/finance/accounting_snapshot.md).
- Salida: cuentas, apuntes, totales debe/haber, saldo neto y estado de paginación.

---

## Validación

### `validate.spanish_id` — v1.0.0

Valida NIF, NIE y CIF con `python-stdnum`. Un checksum válido **no** prueba que la empresa exista o esté activa.

- `read_only: true`, `idempotent: true`
- Permiso: `validation.check` · Clasificación: `personal`

| Entrada | Tipo |
|---|---|
| `value` | str |
| `type` | enum: `auto`, `nif`, `nie`, `cif` |

Salida: `{ valid, id_type, normalized, checksum_ok, reason, warning }`.

### `validate.iban` — v1.0.0

Valida IBAN (y opcionalmente BIC) con `python-stdnum`. No verifica que la cuenta esté operativa.

- Permiso: `validation.check` · Clasificación: `personal`

Salida: `{ valid, normalized, country, bban, bic_valid, reason, warning }`.

### `validate.email_phone` — v1.0.0

Valida formato de email (`email-validator`) y teléfono (`phonenumbers`). No verifica buzón ni titularidad.

- Permiso: `validation.check` · Clasificación: `personal`

Salida: `{ email_valid, email_normalized, email_reason, phone_valid, phone_e164, phone_international, phone_type, phone_country, phone_reason }`.

### `units.convert` — v1.0.0

Conversión de unidades con `pint`.

- `read_only: true`, `idempotent: true`
- Permiso: `units.convert` · Clasificación: `public`

| Entrada | Tipo |
|---|---|
| `value` | Decimal |
| `from_unit` | str |
| `to_unit` | str |
| `precision` | int (0–12, por defecto 6) |

Salida: `{ value, from_unit, to_unit, dimension, factor }`.

---

## Datos externos

Todas las tools externas incluyen `metadata.source`, `retrieved_at`, `valid_until` y política de caché. Fichas de proveedor en [`06-external-apis.md`](06-external-apis.md).

### `currency.convert` — v1.0.0

Conversión de divisas con tipos de referencia del BCE.

- `read_only: true`, `idempotent: true`
- Permiso: `currency.read` · Clasificación: `public`
- Proveedor: BCE · Caché: 12 h

| Entrada | Tipo |
|---|---|
| `amount` | Decimal |
| `from_currency` | str (ISO 4217) |
| `to_currency` | str |
| `date` | date (opcional) |

Salida: `{ amount, converted_amount, rate, rate_date, from_currency, to_currency }`. BTC no está cubierto por el BCE: devuelve `unsupported_currency`.

### `weather.forecast` — v1.0.0

Previsión meteorológica con Open-Meteo (temperatura, sensación, lluvia, viento, humedad, radiación, nubosidad, UV).

- `read_only: true`, `idempotent: true`
- Permiso: `weather.read` · Clasificación: `public`
- Proveedor: Open-Meteo · Caché: 30 min

| Entrada | Tipo |
|---|---|
| `latitude` | float |
| `longitude` | float |
| `days` | int (1-7, por defecto 3) |
| `granularity` | enum: `daily`, `hourly` |
| `variables` | list[str] (opcional) |
| `timezone` | str (por defecto `Europe/Madrid`) |

Salida: `{ location: { latitude, longitude, elevation, timezone }, granularity, points: [{ time, values }] }`. Unidades en `metadata.units`.

### `geo.geocode` — v1.0.0

Geocoding y reverse geocoding con CartoCiudad (IGN) y fallback Nominatim.

- `read_only: true`, `idempotent: true`
- Permiso: `geo.read` · Clasificación: `public`
- Proveedor: CartoCiudad · Fallback: Nominatim · Caché: 7 días

| Entrada | Tipo |
|---|---|
| `address` | str (para forward) |
| `latitude` / `longitude` | float (para reverse) |
| `municipality_code` | str (opcional) |
| `limit` | int (1-5, por defecto 1) |

Salida: `{ mode, results: [{ latitude, longitude, normalized_address, ine_code, municipality, province, postal_code, confidence, source }] }`.

---

## Compras

### `procurement.tpv_savings` — v1.0.0

Calcula el ahorro anual al cambiar de comisión de TPV.

- `read_only: true`, `idempotent: true`
- Permiso: `procurement.calculate` · Clasificación: `business`
- Perfil: `asociacion`

| Entrada | Tipo |
|---|---|
| `annual_card_turnover` | Decimal |
| `current_rate_pct` | Decimal |
| `new_rate_pct` | Decimal |
| `average_ticket` | Decimal (opcional) |

Salida: `{ current_cost, new_cost, annual_savings, monthly_savings, savings_pct, savings_per_ticket, currency }`.

### `procurement.compare_offers` — v1.0.0

Normaliza 2-5 presupuestos (PDF o datos estructurados) en una tabla comparable por coste total.

- `read_only: true`, `idempotent: true`
- Permiso: `procurement.calculate` · Clasificación: `business`
- Perfil: `asociacion`
- Depende de `documents.extract_invoice` para PDFs.

| Entrada | Tipo |
|---|---|
| `offers` | list[OfferInput] |
| `years` | int (por defecto 5) |
| `normalize_by` | enum: `total_cost`, `monthly`, `annual` |

`OfferInput`: `{ supplier, monthly_price, permanence_months, cancellation_cost, year2_price, year3_price, upfront_cost, vat_included, vat_rate, currency }`.

Salida: `{ years, normalize_by, currency, ranking, normalized_table }`. La tabla incluye coste recurrente, costes puntuales, total, anual, mensual, ranking y ahorro frente a la oferta más cara.

### `procurement.detect_price_increase` — v0.1.0

Detecta subidas de precio anómalas en precios unitarios aportados por el usuario.

- `read_only: true`, `idempotent: true`
- Permiso: `procurement.read` · Clasificación: `business`
- Perfil: `asociacion`

| Entrada | Tipo |
|---|---|
| `items` | list[PriceItem] (1-500) |
| `threshold_pct` | Decimal (0-100, por defecto `10`) |

Salida: `{ alerts, anomalous_count, high_count, medium_count, new_price_count, currency }`. Cada alerta incluye `change_amount`, `change_pct` (nulo si el precio anterior era 0), `annual_impact`, `severity` e `is_new_price`.

### `procurement.savings_ledger` — v0.1.0

Agrega el registro de ahorros del tenant desde `savings_entries` (protegidas por RLS).

- `read_only: true`, `idempotent: true`
- Permiso: `procurement.read` · Clasificación: `business`
- Perfil: `asociacion`
- Proveedor: `PRAXIS_SAVINGS_REPOSITORY=sql`; sin proveedor devuelve `provider_unavailable`.

| Entrada | Tipo |
|---|---|
| `period_start` | date (opcional, con `period_end`) |
| `period_end` | date (opcional, con `period_start`) |
| `category` | enum: `tpv`, `supplies`, `energy`, `other` (opcional) |
| `status` | enum: `realized`, `projected`, `all` (por defecto `all`) |
| `currency` | str (por defecto `EUR`) |

Salida: `{ period_start, period_end, entries, total_savings, total_annualized, by_category, count, currency }`.

### `procurement.renewal_calendar` — v0.1.0

Consulta renovaciones de contratos y avisos a 60/30/15 días desde contratos, reglas y eventos persistidos.

- `read_only: true`, `idempotent: true`
- Permiso: `procurement.read` · Clasificación: `business`
- Perfil: `asociacion`
- Proveedor: `PRAXIS_RENEWAL_REPOSITORY=sql`; sin proveedor devuelve `provider_unavailable`.

| Entrada | Tipo |
|---|---|
| `reference_date` | date (opcional) |
| `horizon_days` | int (1-365, por defecto `90`) |
| `include_expired` | bool (por defecto `false`) |
| `category` | str (opcional) |
| `currency` | str (por defecto `EUR`) |

Salida: `{ reference_date, horizon_end, renewals, count, notice_due_count, next_renewal, currency }`. Cada renovación incluye `days_remaining`, `notice_days`, `status` y `estimated_annual_cost` cuando está disponible.

### `procurement.rfp_generation` — v0.1.0

Genera un pliego RFP en Markdown o PDF y lo guarda como artefacto del tenant.

- `read_only: false`, `idempotent: true`, `requires_confirmation: true`
- Permiso: `procurement.write` · Clasificación: `business`
- Perfil: `asociacion`
- Proveedor: `ArtifactStore` inyectable (`PRAXIS_DOCUMENTS_ADAPTER=local`).

| Entrada | Tipo |
|---|---|
| `title` | str (1-200) |
| `category` | str (1-80) |
| `scope_description` | str (1-5000) |
| `requirements` | list[str] (1-100) |
| `evaluation_criteria` | list[Criterion] (1-20, pesos 100) |
| `deadline` | date |
| `budget_max` | Decimal (opcional) |
| `contact_email` | EmailStr |
| `suppliers` | list[SupplierRef] (0-50) |
| `document_format` | enum: `md`, `pdf` (por defecto `md`) |
| `idempotency_key` | str (8-64) |

Salida: `{ document_id, path, title, deadline, criteria_count, suppliers_count, format, checksum_sha256, deduplicated }`. No envía invitaciones: esa funcionalidad queda para v3.

---

## Energía

Las tres primeras tools son deterministas y trabajan con datos aportados por el usuario; `energy.pvpc_hourly`, `energy.cheapest_hours` y `energy.omie` consultan fuentes públicas (ESIOS y OMIE) con caché y metadatos de procedencia. Todas usan `catalog_key=general`.

### `energy.carbon_footprint` — v0.1.0

Convierte consumos de electricidad, gas, diesel, gasolina, residuos y transporte en emisiones `kgCO₂e` por alcance y fuente.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`
- Permiso: `energy.read` · Clasificación: `business`
- Perfil: `all`
- Factores `2026.1`; `factor_overrides` permite seis claves y valores `>= 0`.

| Entrada | Tipo |
|---|---|
| `electricity_kwh`, `gas_kwh`, `diesel_liters`, `gasoline_liters`, `waste_kg`, `transport_km` | Decimal `>= 0` (por defecto `0`) |
| `period_start`, `period_end` | date (opcionales, obligatorios juntos y ordenados) |
| `factor_overrides` | dict[str, Decimal] o null |

Salida: `{ period_start, period_end, scope1_kgco2e, scope2_kgco2e, scope3_kgco2e, total_kgco2e, intensity_kgco2e_per_kwh, by_source }`. Avisos: `custom_factors` y `possible_double_counting`.

### `energy.tariff_simulator` — v0.1.0

Compara 2-5 tarifas eléctricas con un único tramo punta/valle y potencia contratada.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`
- Permiso: `energy.read` · Clasificación: `business`
- Perfil: `all`

| Entrada | Tipo |
|---|---|
| `annual_consumption_kwh` | Decimal `>= 0` |
| `peak_share_pct` | Decimal 0-100 (por defecto `40`) |
| `contracted_power_kw` | Decimal `> 0` |
| `tariffs` | list[TariffInput] (2-5, nombres únicos) |

Salida: `{ annual_consumption_kwh, peak_kwh, valley_kwh, currency, ranking, savings_pct_best }`. Cada resultado incluye desglose de potencia, energía y cargo fijo, `rank`, `savings_vs_most_expensive` e `is_cheapest`.

### `energy.self_consumption_payback` — v0.1.0

Simula 1-40 anualidades de una instalación fotovoltaica con degradación, autoconsumo, excedentes y OPEX.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`
- Permiso: `energy.read` · Clasificación: `business`
- Perfil: `all`

| Entrada | Tipo |
|---|---|
| `installation_kwp`, `annual_production_kwh` | Decimal `> 0` |
| `self_consumption_pct`, `degradation_pct`, `discount_rate_pct` | Decimal con rangos 0-100, 0-10 y 0-30 |
| `capex`, `electricity_price_eur_kwh`, `export_price_eur_kwh`, `annual_opex` | Decimal `>= 0` |
| `years`, `currency` | int 1-40 (por defecto `25`), str de 3 letras (por defecto `EUR`) |

Salida: `{ year1_savings, simple_payback_years, payback_years, npv, irr_pct, cashflows, currency }`. `irr_pct` es `null` sin cambio de signo y `payback_years` es `null` si no se alcanza dentro del horizonte.

### `energy.pvpc_hourly` — v0.1.0

Precio horario del PVPC del archivo público 70 de ESIOS para hoy, mañana o fechas pasadas.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`, `open_world: true`
- Permiso: `energy.read` · Clasificación: `public`
- Perfil: `all`

| Entrada | Tipo |
|---|---|
| `date` | date (no posterior a mañana) |
| `zone` | `peninsula` (por defecto), `canarias`, `baleares`, `ceuta`, `melilla` |
| `component` | `total` (por defecto) o `energy` (`PCB − TEU`) |

Salida: `{ date, zone, component, hours, min_price, min_hour, max_price, max_hour, avg_price }`. Precios en EUR/kWh con 5 decimales; zona horaria `Atlantic/Canary` para Canarias. Avisos: `provisional_prices` (mañana) y `stale_data` (caché previa tras fallo). Errores: `invalid_params`, `data_not_available` y `provider_unavailable`. Token opcional `PRAXIS_ESIOS_API_KEY`.

### `energy.cheapest_hours` — v0.1.0

Selecciona las horas más baratas de la serie de `energy.pvpc_hourly`, cuya caché y avisos hereda.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`, `open_world: true`
- Permiso: `energy.read` · Clasificación: `public`
- Perfil: `all`

| Entrada | Tipo |
|---|---|
| `date` | date (no posterior a mañana) |
| `hours_needed` | int 1-24 |
| `zone`, `component` | str, valores de `energy.pvpc_hourly` |
| `contiguous` | bool (por defecto `true`) |
| `consumption_kwh` | Decimal `> 0` opcional |

Salida: `{ date, hours_needed, contiguous, start_hour, end_hour, selected_hours, avg_price, max_price, estimated_cost }`. `start_hour` inclusivo y `end_hour` exclusivo; `estimated_cost` en EUR con 2 decimales.

### `energy.omie` — v0.1.0

Precio marginal de la subasta diaria de OMIE para España o Portugal en periodos de 15 minutos.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`, `open_world: true`
- Permiso: `energy.read` · Clasificación: `public`
- Perfil: `all`

| Entrada | Tipo |
|---|---|
| `date` | date (no posterior a mañana) |
| `zone` | `es` (por defecto) o `pt` |

Salida: `{ date, zone, periods, period_count, min_price, min_period, max_price, max_period, avg_price }`. `period_count` es 96 normalmente, 92 en el cambio a horario de verano y 100 en el de invierno; precios en EUR/kWh con 5 decimales. Mismos avisos y errores que `energy.pvpc_hourly`.

---

## Agenda

OAuth de Google **por usuario**: cada persona conecta su cuenta. Los eventos de empresa y personales viven en calendarios separados; la escritura también persiste un espejo en `calendar_events`. Ver [`13-connectors.md`](13-connectors.md).

### `calendar.list_events` — v1.0.0

Lista eventos de la agenda del usuario en un rango.

- `read_only: true`, `idempotent: true`
- Permiso: `calendar.read` · Clasificación: `personal`
- Proveedor: Google Calendar · Caché: 60 s

| Entrada | Tipo |
|---|---|
| `start` | datetime |
| `end` | datetime |
| `calendar_id` | str (opcional) |
| `max_results` | int (1-250, por defecto 50) |
| `timezone` | str (por defecto `Europe/Madrid`) |

Salida: `{ events: [{id, title, start, end, location, attendees, status, is_all_day, html_link}], next_page_token, timezone }`.

### `calendar.create_event` — v1.0.0

Crea una cita en el calendario del usuario.

- `read_only: false`, `idempotent: true` (con `idempotency_key`), `requires_confirmation: true`
- Permiso: `calendar.write` · Clasificación: `personal`
- Efectos: escritura en Google Calendar.

| Entrada | Tipo |
|---|---|
| `title` | str |
| `start` | datetime |
| `end` | datetime |
| `calendar_id` | str (opcional) |
| `description` / `location` | str (opcional) |
| `attendees` | list[email] (opcional) |
| `all_day` | bool |
| `timezone` | str |
| `send_notifications` | bool |
| `recurrence_rrule` | str (opcional) |
| `idempotency_key` | str |

Salida: `{ event_id, html_link, status, start, end, created, deduplicated }`.

---

## Documentos

Almacenamiento en el VPS en el MVP (S3/MinIO en v2). Validación de tipo en el adaptador inyectable; `python-magic` no está incluido en el MVP. Ver [`07-security.md`](07-security.md).

### `documents.extract_invoice` — v1.0.0

Extrae datos estructurados de una factura o albarán en PDF.

- `read_only: true`, `idempotent: true`
- Permiso: `documents.read` · Clasificación: `business`
- Procesador: `pdfplumber`, con OCR `Tesseract` opcional cuando se activa `PRAXIS_OCR_ADAPTER=tesseract`; `markitdown` no está incluido.
- Si la confianza es baja, `needs_review: true`.

| Entrada | Tipo |
|---|---|
| `document_id` | UUID (subido previamente) |
| `document_type` | enum: `invoice`, `delivery_note`, `budget` |
| `language` | str (opcional) |

Salida: `{ issuer, issuer_cif, number, date, due_date, lines: [...], base, vat, total, currency, needs_review, confidence }` + `metadata.processor`.

### `documents.generate_invoice` — v1.0.0

Genera una factura o albarán en PDF mediante un renderizador HTML → PDF inyectable.

- `read_only: false`, `idempotent: true` (con `idempotency_key`), `requires_confirmation: true`
- Permiso: `documents.write` · Clasificación: `business`
- Efectos: calcula totales, reserva número y guarda el PDF a través de `DocumentStore`.

| Entrada | Tipo |
|---|---|
| `client` | ClientInput |
| `lines` | list[LineInput] |
| `number` | str (opcional; si falta, se propone) |
| `series` | str (opcional) |
| `date` / `due_date` | date |
| `vat_rate` | Decimal |
| `document_type` | enum: `invoice`, `delivery_note` |
| `currency` | str |
| `notes` / `payment_terms` | str (opcional) |
| `idempotency_key` | str |

Salida: `{ document_id, invoice_id, pdf_path, number, date, due_date, base, vat, total, currency, document_type, deduplicated }`.

### `qr.generate` — v1.0.0

Codifica texto o una URL en un QR determinista (`segno` + `Pillow`) y lo guarda como documento del tenant.

- `read_only: false`, `idempotent: true` (dedupe por hash de contenido y parámetros), `requires_confirmation: false`
- Permiso: `documents.write` · Clasificación: `public`
- PNG de `size_px × size_px` exactos (`image/png`) o SVG escalable (`image/svg+xml`); `checksum_sha256` sobre los bytes guardados, nombre de fichero UUID.
- `track_scans=true` valida la caducidad y devuelve `provider_unavailable` (fail-closed) hasta que exista el servicio de enlaces (v3); `tracking_url`/`slug` son `null`.

| Entrada | Tipo |
|---|---|
| `content` | str (1–2.000 caracteres) |
| `size_px` | int (64–2.000, por defecto 512) |
| `error_correction` | enum: `L`, `M` (por defecto), `Q`, `H` |
| `format` | enum: `png` (por defecto), `svg` |
| `margin_modules` | int (0–10, por defecto 4) |
| `track_scans` | bool (por defecto `false`) |
| `expires_at` | datetime (solo con `track_scans`) |

Salida: `{ document_id, path, format, size_px, mime_type, checksum_sha256, deduplicated, tracking_url, slug }`.

---

## Alertas

### `alerts.contract_renewal` — v1.0.0

Programa recordatorios de renovación de contratos a 60/30/15 días.

- `read_only: false`, `idempotent: true` (con `idempotency_key`), `requires_confirmation: true`
- Permiso: `alerts.write` · Clasificación: `business`
- Efectos: crea `AlertRule`; no envía notificaciones en el MVP (solo registra eventos).

| Entrada | Tipo |
|---|---|
| `contract_id` | UUID |
| `renewal_date` | date (hoy o futura) |
| `notice_days` | list[int] (1-365, por defecto `[60, 30, 15]`) |
| `channel` | enum: `none`, `email`, `whatsapp` (declarativo; PRAXIS no envía a mensajería) |
| `idempotency_key` | str |

Salida: `{ alert_rule_id, renewal_date, next_trigger_at, schedule: [{days_before, trigger_at, channel, status}], deduplicated }`.

---

## Legal

### `legal.severance_calc` — v0.1.0

Indemnización orientativa por despido objetivo, improcedente o temporal con doble tramo anterior al 12/02/2012.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`
- Permiso: `legal.read` · Clasificación: `business`
- Proveedor: determinista · Caché: n/a

| Entrada | Tipo | Notas |
|---|---|---|
| `start_date` / `end_date` | date | `end_date > start_date` |
| `gross_annual_salary` | Decimal | Salario bruto anual |
| `dismissal_type` | enum | `objective`, `improper`, `temporary` |

Salida: `{ days_of_service, years_of_service, indemnity_days, amount, cap_applied, breakdown, legal_reference, currency }`. Topes: 360/720/1260 días.

### `legal.collective_agreement` — v0.1.0

Determina el convenio aplicable por CNAE, provincia y año desde el snapshot local de REGCON `2026.1`.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`
- Permiso: `legal.read` · Clasificación: `business`
- Proveedor: dataset versionado · Caché: snapshot en memoria

| Entrada | Tipo | Notas |
|---|---|---|
| `cnae` | str | 4 dígitos, admite punto (`56.10`) |
| `province` / `year` | str / int | Provincia y año de referencia |
| `activity_description` | str (opcional) | Desempata coincidencias por similitud |

Salida: `{ agreement_name, code, scope, cnae, province, year, minimum_annual_salary, annual_working_hours, vacation_days, valid_from, valid_to, confidence, alternatives, needs_review }`. Avisos: `cnae_prefix_match`, `province_match`, `outdated_agreement`, `no_match`.

### `legal.company_risk` — v0.1.0

Evalúa señales públicas de riesgo de una empresa desde un snapshot local de BORME y Registro Concursal.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`
- Permiso: `legal.read` · Clasificación: `business`
- Proveedor: dataset versionado (scraping pendiente) · Caché: snapshot en memoria

| Entrada | Tipo | Notas |
|---|---|---|
| `company_name` | str | 2-200 caracteres |
| `cif` | str (opcional) | Validado con `validate.spanish_id`; inválido → `invalid_tax_id` |
| `include_borme` / `include_concursal` | bool | Fuentes a consultar, ambas `true` por defecto |
| `include_delinquency` | bool | `false` por defecto; sin base legal → aviso |

Salida: `{ company_name, cif, risk_level, score, signals, sources_checked, checked_at }`. Pesos: concurso 60, disolución/morosidad 40, reducción de capital 10, cambio de administrador 5, otros 5; nivel `high` ≥ 60, `medium` ≥ 30, `low` < 30 y `unknown` sin fuentes. Avisos: `no_match`, `no_sources_available`, `delinquency_unavailable`.

---


## Subvenciones

### `grants.search_bdns` — v0.1.0

Busca convocatorias en la BDNS (SNPSAP) con filtros y paginación determinista.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`
- Permiso: `grants.read` · Clasificación: `business`
- Proveedor: BDNS/SNPSAP (API pública JSON) · Caché: 12 h
- Filtros locales acotados (cnae/provincia/importes) con warning `partial_results` si la ventana se agota.

| Entrada | Tipo | Notas |
|---|---|---|
| `query` | str (opcional) | Texto libre, min 2 |
| `cnae` / `province` | str (opcionales) | CNAE 2-4 dígitos; provincia |
| `min_amount` / `max_amount` | Decimal (opcionales) | Solapamiento de importes |
| `deadline_after` / `sort` / `page` / `page_size` | date/enum/int | Paginación 1-50, orden relevance/deadline/amount |

Salida: `{ grants[], total, page, page_size, retrieved_at }`. Warnings: `no_deadline`, `partial_results`, `items_missing_fields`.

## Auditoría web

### `audit.web_basic` — v0.1.0

Auditoría web básica (cabeceras, TLS, scoring 0-100) con cliente HTTP endurecido anti-SSRF.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`
- Permiso: `audit.read` · Clasificación: `public`
- Proveedor: HTTP directo endurecido · Caché: 24 h por `(url, check_tls)`

| Entrada | Tipo | Notas |
|---|---|---|
| `url` | str | http/https, puertos 80/443, sin credenciales |
| `timeout_ms` | int | 1000-20000, defecto 8000 |
| `check_tls` | bool | Defecto true |

Salida: `{ url, status_code, response_time_ms, tls, headers_present, score, issues[], checked_at }`. Rechaza destinos privados/metadata por SSRF (`invalid_params`).
## Simuladores

### `sim.hiring_simulator` — v0.1.0

Estima coste anual y de primer año de una contratación, con retorno y payback opcionales.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`
- Permiso: `sim.read` · Clasificación: `business`
- Proveedor: determinista · Caché: n/a

| Entrada | Tipo | Notas |
|---|---|---|
| `headcount` / `gross_annual_salary` | int / Decimal | 1-100 y salario > 0 |
| `employer_contribution_rate_pct` | Decimal | Por defecto 31 |
| `expected_annual_revenue_per_employee` / `gross_margin_pct` | Decimal (opcionales) | Deben aportarse juntos |
| `ramp_up_months` | int | 0-12; reduce ingresos, no costes |

Salida: `{ employer_cost_per_employee, total_annual_employer_cost, monthly_cost_per_employee, monthly_total_cost, one_off_costs, first_year_total_cost, annual_revenue_total, annual_gross_profit_total, net_annual_impact, payback_months, currency }`. El payback sigue los golden cases: `one_off_costs / ((net_annual_impact / headcount) / 12)`.

## Diseño (v2)

### `design.palette` — v1.0.0

Devuelve una paleta de diseño por roles desde `design_templates` (BD global). Determinista con seed.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`
- Permisos: `design.read` · Clasificación: `public`
- Proveedor: DB (`PRAXIS_DESIGN_REPOSITORY=sql`) · Caché: n/a

| Entrada | Tipo | Notas |
|---|---|---|
| `seed` | string? | `null` → genera `secrets.token_urlsafe(8)` y lo devuelve en `metadata.seed` |
| `mode` / `mood` | enum? | Filtros opcionales |
| `contrast` | `aa`/`aaa`/`none` | Default `aa` |
| `exclude_ids` | UUID[] | Excluye plantillas |

Salida: `{ template_id, seed, mode, mood, palette{background,text,primary,secondary,tertiary,border,radius,shadow}, contrast_ratio_bg_text }`.

### `design.typography` — v1.0.0

Devuelve pairing tipográfico desde `design_templates`.

- `read_only: true`, `idempotent: true` · Permisos: `design.read` · Clasificación: `public`

Salida: `{ template_id, seed, mood, typography{heading,body,mono,weights,scale_ratio,fallback_stack} }`.

### `design.layout` — v1.0.0

Devuelve estructura de página normalizada (JSON puro, sin HTML).

- `read_only: true`, `idempotent: true` · Permisos: `design.read` · Clasificación: `public`

Salida: `{ template_id, seed, page_type, sections[{kind,purpose,elements}], raw_sections[] }`.

### `design.system` — v1.0.0

Selecciona una misma plantilla y devuelve sistema completo (paleta + tipografía + estructura). Coherencia por `seed` o `brand_key`.

- `read_only: true`, `idempotent: true` · Permisos: `design.read` · Clasificación: `public`

Salida: `{ template_id, seed, brand_key, mode, mood, page_type, palette, typography, sections, raw_sections }`.

---

### `sim.solar_payback` — v0.1.0

Simula autoconsumo fotovoltaico, excedentes, payback, VPN y CO₂ evitado.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`
- Permiso: `sim.read` · Clasificación: `business`
- Proveedor: determinista · Caché: n/a

| Entrada | Tipo | Notas |
|---|---|---|
| `annual_consumption_kwh` / `pv_kwp` / `capex` | Decimal | Todos > 0 |
| `self_consumption_ratio` | Decimal | 0-1, por defecto 0.6 |
| `electricity_price_eur_kwh` / `export_price_eur_kwh` | Decimal | 5 decimales |
| `years` / `discount_rate_pct` | int / Decimal | 1-40 y 0-20 |
| `include_cashflows` | bool | Añade la serie anual |

Salida: `{ annual_generation_kwh, self_consumed_kwh, exported_kwh, first_year_savings, payback_years, npv, lifetime_savings, co2_avoided_kg, cashflows, currency }`. Aviso `payback_not_reached` si no se alcanza en el horizonte.

### `sim.solar_investment` — v0.1.0

Compone `sim.solar_payback` y `energy.carbon_footprint` en un simulador versionado con traza de pasos.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`
- Permisos: `sim.read`, `energy.read` · Clasificación: `business`
- Proveedor: determinista (pipeline) · Caché: n/a

| Entrada | Tipo | Notas |
|---|---|---|
| `annual_consumption_kwh` / `pv_kwp` / `capex` | Decimal | Todos > 0 |
| `electricity_price_eur_kwh` / `export_price_eur_kwh` | Decimal | 5 decimales |
| `years` / `discount_rate_pct` | int / Decimal | 1-40 y 0-20 |
| `carbon_factor_kg_per_kwh` | Decimal (opcional) | Si se aporta, genera aviso `custom_factors` |

Salida: `{ simulator, version, steps, warnings, payback_years, npv, first_year_savings, annual_generation_kwh, self_consumed_kwh, exported_kwh, avoided_kgco2e, currency }`. `steps` conserva herramienta, versión, fuente y avisos de cada paso.

### `sim.hiring_decision` — v0.1.0

Compone `sim.hiring_simulator` y, solo si hay fechas, `legal.severance_calc`.

- `read_only: true`, `idempotent: true`, `requires_confirmation: false`
- Permisos: `sim.read`, `legal.read` · Clasificación: `business`
- Proveedor: determinista (pipeline) · Caché: n/a

| Entrada | Tipo | Notas |
|---|---|---|
| `headcount` / `gross_annual_salary` | int / Decimal | 1-100 y salario > 0 |
| `expected_annual_revenue_per_employee` / `gross_margin_pct` | Decimal (opcionales) | Deben aportarse juntos |
| `severance_start_date` / `severance_end_date` | date (opcionales) | Deben aportarse juntos; activan el paso `severance` |
| `dismissal_type` | enum | `objective`, `improper` o `temporary` |

Salida: `{ simulator, version, steps, warnings, total_annual_employer_cost, first_year_total_cost, net_annual_impact, payback_months, severance_amount, currency }`. Sin fechas, `severance_amount` es `null` y `steps` contiene solo `costs`.

---

## Backlog documentado

Herramientas previstas para la comunidad, con estado `backlog` (sin fecha) o `v2`. Las treinta y dos tools v2 ya implementadas están en el resumen anterior; esta tabla recoge el resto del backlog. Sirven de guía y deben cumplir los criterios de entrada de [`02-mvp-scope.md`](02-mvp-scope.md#criterios-de-entrada-para-herramientas-de-backlog). Las specs completas están en el [índice de herramientas](tools/README.md).

| Categoría | Ejemplos (aspiracionales; solo algunos tienen spec) | Estado |
|---|---|---|
| Energía | optimizador de potencia, agregación horaria de OMIE, precios mayoristas de gas | v2 |
| Tesorería | escenarios de estrés | v2 |
| Finanzas empresa | ratios avanzados, segmentos | v2 |
| Compras | comparación multi-divisa con normalización fiscal avanzada, portal de recepción de ofertas, envío de invitaciones RFP | v2 |
| Legal/regulatorio | lista de morosos, obligaciones por CNAE | v2 (pendiente de fuentes) |
| RR. HH. | vacaciones, absentismo, coste laboral, rotación | backlog |
| ESG | huella de carbono, intensidad energética, residuos, informe ESG | backlog |
| Estadística | media/mediana/moda, desviación, correlación, regresión, CAGR, anomalías | backlog |
| Marketing/ventas | CAC, LTV, churn, MRR/ARR, ROI de campaña, NPS | backlog |
| Operaciones/calidad | OEE, tasa de defectos, rotación de inventario, punto de pedido, stock de seguridad | backlog |
| Utilidades | auditoría web (WHOIS/SSL), subvenciones (BDNS), imágenes de producto | backlog |
| Simuladores | escenarios avanzados de inversión, baterías y financiación → `praxis-sim` | v2 |

Las 55 specs (21 MVP, 34 v2 —34 implementadas— y 0 backlog) se mantienen en el [índice de herramientas](tools/README.md) de este repositorio.
