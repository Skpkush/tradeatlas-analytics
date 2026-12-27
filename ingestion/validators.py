"""Validation helpers that route invalid records to quarantine."""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel, ValidationError


def validate_records(
    records: list[dict[str, Any]],
    schema: type[BaseModel],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Validate raw records against a Pydantic model, returning (valid, quarantined)."""
    valid: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []

    for rec in records:
        try:
            validated = schema.model_validate(rec)
            valid.append(validated.model_dump())
        except ValidationError as exc:
            quarantined.append(
                {
                    "_raw_payload": json.dumps(rec, default=str),
                    "_quarantine_reason": str(exc),
                }
            )

    return valid, quarantined
