---
estado: v2
version: 0.1.0
tool: grants.search_bdns
---

# `grants.search_bdns` — Búsqueda de subvenciones (BDNS)

## 1. Metadatos

| Campo | Valor |
|---|---|
| Permisos | `grants.read` |
| Clasificación | `business` |
| read_only | true |
| idempotent | true |
| requires_confirmation | false |
| Provider | API pública BDNS/SNPSAP (MITES) |
| Caché | 12 h por clave canónica de parámetros |

## 2. Semántica exacta

Busca convocatorias en la Base de Datos Nacional de Subvenciones.

- Filtros combinables: `query` (texto libre, enviado como `descripcion` al proveedor), `cnae` (prefijo 2-4 dígitos), `province`, `min_amount`/`max_amount`, `deadline_after`.
- **Solapamiento de importes:** entra si `amount_max ≥ min_amount` y `amount_min ≤ max_amount`, considerando solo lados aportados. Si hay filtro de importe activo y el item no publica importes, se excluye (warning `items_missing_fields`).
- `status`: `open` si `deadline ≥ hoy` (Europe/Madrid) o `deadline` es `null`; `closed` si ya pasó. `deadline=null` añade warning `no_deadline`.
- Orden: `relevance` (orden del proveedor, por defecto), `deadline` asc (nulls al final, desempate `grant_id`), `amount_asc`/`amount_desc` (nulls al final).
- Paginación determinista: `page` desde 1, `page_size` 1-50 (20 por defecto). Se deduplican por `grant_id`.
- **Filtros locales** (cnae/provincia/importes): ventana acotada a 3 páginas API × `page_size` (≤300 filas). Si quedan páginas (`last=false`) tras el tope, warning `partial_results`.
- `min_amount ≤ max_amount` si ambos se aportan.
- Mapeo defensivo de campos del proveedor; `dataset_version = "snpsap-1.1.0"` en metadata.

## 3. Contrato Pydantic

```python
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class GrantSort(StrEnum):
    relevance = "relevance"
    deadline = "deadline"
    amount_desc = "amount_desc"
    amount_asc = "amount_asc"


class SearchBdnsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str | None = Field(default=None, min_length=2)
    cnae: str | None = Field(default=None, pattern=r"^\d{2,4}$")
    province: str | None = Field(default=None, min_length=2)
    min_amount: Decimal | None = Field(default=None, ge=0)
    max_amount: Decimal | None = Field(default=None, ge=0)
    deadline_after: date | None = None
    sort: GrantSort = GrantSort.relevance
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=50)


class GrantItem(BaseModel):
    grant_id: str
    title: str
    organ: str
    deadline: date | None
    amount_min: Decimal | None
    amount_max: Decimal | None
    status: Literal["open", "closed"]
    url: str


class SearchBdnsOutput(BaseModel):
    grants: list[GrantItem]
    total: int
    page: int
    page_size: int
    retrieved_at: datetime
```

## 4. Matriz de casos

| Caso | Entrada | Resultado |
|---|---|---|
| Búsqueda golden | `query=digitalizacion` | 3 resultados, `status` calculado, warning `no_deadline` |
| Filtros locales | `cnae=5610, province=Madrid, min_amount=500` | solo 123456; warning `items_missing_fields` |
| Orden por importe | `sort=amount_desc` | mayor `amount_max` primero, nulls al final |
| Ventana parcial | filtro local con `last=false` | warning `partial_results`, máx. 3 páginas API |
| Sin resultados | query sin coincidencias | `grants=[]`, `total=0`, sin warnings |
| Rango inválido | `min_amount > max_amount` | `invalid_params` |
| CNAE inválido | `cnae=56A` | `ValidationError` (schema) |
| BDNS caída | 5xx/timeout | `provider_unavailable` |
| Rate limit | 429 | `rate_limited` |

## 5. Decisiones y pendientes

- **Decisión (v2)**: proveedor BDNS REST público sin auth; `dataset_version` constante `snpsap-1.1.0`.
- **Decisión (v2)**: mapeo defensivo de campos (API no verificable desde CI/entorno de desarrollo actual); fixture golden según contrato documentado.
- **Decisión (v2)**: filtros no server-side (cnae/provincia/importes) aplicados localmente sobre ventana acotada (3 páginas).
- **Pendiente**: smoke real contra API BDNS cuando haya red; ajustar mapeo si difiere del contrato documentado.
- **Pendiente**: alertas de nuevas convocatorias por perfil de empresa.
- **Pendiente**: requisitos de elegibilidad y documentación (no solo metadatos).
- **Pendiente**: subvenciones autonómicas/locales fuera de BDNS.
