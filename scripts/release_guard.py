"""Keep D3 identifiers and row-level data out of publishable artefacts."""
from __future__ import annotations

import re

IDENTIFIER = re.compile(r"\b(?:D3-[A-Za-z0-9_.-]+|CRUK[0-9]{3,}[A-Za-z0-9_-]*)\b", re.IGNORECASE)
RECORD_KEYS = {"case_id", "patient_id", "tumour_id", "tumor_id", "region_id", "sample_id",
               "mutation_id", "mutation_a", "mutation_b", "observations", "individual_rows", "per_tumour"}


def verify(value, *, restricted=False):
    if isinstance(value, str) and IDENTIFIER.search(value):
        raise ValueError("release artefact contains a restricted D3 identifier")
    if isinstance(value, dict):
        dataset = str(value.get("dataset", "")).casefold()
        restricted = restricted or dataset in ("d3", "tracerx421") or value.get("restricted") is True
        if restricted and (value.keys() & RECORD_KEYS or value.get("scope", "aggregate") != "aggregate"):
            raise ValueError("release artefact contains non-aggregate D3 data")
        for key, entry in value.items():
            verify(key, restricted=restricted)
            verify(entry, restricted=restricted or str(key).casefold() == "d3")
    elif isinstance(value, (list, tuple)):
        for entry in value:
            verify(entry, restricted=restricted)
