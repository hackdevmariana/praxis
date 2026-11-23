from functools import cache
from pathlib import Path
from typing import Any, cast

import yaml

from channels.models import EntityRequirement, IntentDefinition
from channels.schemas import IntentsFile

DEFAULT_INTENTS_PATH = Path(__file__).resolve().parents[1] / "intents.yaml"


@cache
def load_intents(path: str | None = None) -> tuple[IntentDefinition, ...]:
    source = Path(path) if path is not None else DEFAULT_INTENTS_PATH
    loaded: object = yaml.safe_load(source.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError("intents.yaml debe contener un objeto YAML")

    raw = cast("dict[object, object]", loaded)
    domains = {str(key): cast("Any", value) for key, value in raw.items() if key != "version"}
    parsed = IntentsFile.model_validate({"version": raw.get("version", 1), "domains": domains})

    definitions: list[IntentDefinition] = []
    for domain, specs in parsed.domains.items():
        for name, spec in specs.items():
            definitions.append(
                IntentDefinition(
                    key=f"{domain}.{name}",
                    description=spec.description,
                    tool=spec.tool,
                    params=dict(spec.params),
                    requires=tuple(
                        EntityRequirement(
                            name=item.name,
                            param=item.param,
                            kind=item.kind,
                            prompt=item.prompt,
                        )
                        for item in spec.requires
                    ),
                    examples=tuple(spec.examples),
                    patterns=tuple(spec.patterns),
                )
            )
    return tuple(definitions)
