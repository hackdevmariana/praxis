# Test fixtures

Snapshots usados por los tests; no son datos reales de clientes.

| Archivo | Contenido | Uso |
|---|---|---|
| `ecb-2026-11-13.csv` | Tipos BCE USD/GBP/JPY para 2026-11-12 y 2026-11-13. | `test_currency_convert.py` (respuesta simulada del BCE). |
| `esios-pvpc-2026-11-13.json` | Captura pública del archivo 70 de ESIOS para 2026-11-13 (24 horas, series PCB/CYM y componentes). | `test_energy_pvpc_hourly.py`, `test_energy_cheapest_hours.py`. |
| `marginalpdbc_20261113.1` | Fichero público de OMIE para 2026-11-13 (96 periodos de 15 min, precios ES/PT). | `test_energy_omie.py`. |
| `open-meteo-2026-11-13-madrid.json` | Previsión diaria/horaria sintética para Madrid (40.4168, -3.7038), 2026-11-13. | `test_weather_forecast.py`. |
| `invoice-F-2026-0042.pdf` | Factura PDF mínima: Suministros García S.L., base 165,00, IVA 34,65, total 199,65 EUR. | Extracción y escenarios Hotel/Polígono. |
| `invoice-blank.pdf` | PDF de una página sin texto extraíble. | Caso sin datos / baja confianza. |
| `invoice-mismatch.pdf` | Factura con total inconsistente (subtotal 100,00, IVA 21,00, total 122,00). | Caso de discrepancia y revisión. |
| `gocardless-transactions.json` | Movimientos `booked`/`pending` sintéticos de noviembre 2026 con saldo neto 1554,30 EUR. | `test_finance_bank_transactions.py` (respuesta simulada de GoCardless). |
| `holded-accounting-accounts.json` | Plan de cuentas sintético con cuentas 4300, 4100 y 7000. | `test_finance_accounting_snapshot.py`. |
| `holded-ledger-page-1.json` | Primera página de apuntes Holded con `has_more=true` y cursor `next-page`. | `test_finance_accounting_snapshot.py`. |
| `holded-ledger-page-2.json` | Segunda y última página de apuntes Holded con 5 apuntes acumulados. | `test_finance_accounting_snapshot.py`. |

No hay script generador: estos ficheros se mantienen manualmente.
