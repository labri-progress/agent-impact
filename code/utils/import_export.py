import csv
import json
import os
import typing
from dataclasses import MISSING, asdict, is_dataclass, fields
from typing import Any, Type, TypeVar, Union, get_origin, get_args
import types
from pathlib import Path
from datetime import datetime, date, timezone

MAX_FIELD_SIZE = 10 * 1024 * 1024   # 10 MB
csv.field_size_limit(MAX_FIELD_SIZE)

T = TypeVar("T")

# ---------- Helpers ----------
def serialize_value(value: Any) -> Any:
    """Serialize dataclasses and complex objects to JSON, primitives as-is."""
    if isinstance(value, (datetime, date)):
        return value.astimezone(timezone.utc).isoformat()  # always +00:00
    elif is_dataclass(value):
        return json.dumps(asdict(value))
    elif isinstance(value, list):
        return json.dumps([serialize_value(v) for v in value])
    else:
        return value

def deserialize_value(value: Any, target_type: Any) -> Any:
    """Deserialize JSON strings back into dataclasses/lists if needed."""
    if value is None or value == "":
        if target_type == str:
            return ""
        return None

    origin = get_origin(target_type)

    # Handle Optional/Union types (e.g. datetime | None): try each non-None arg
    if origin is Union or origin is types.UnionType:
        for arg in get_args(target_type):
            if arg is type(None):
                continue
            try:
                return deserialize_value(value, arg)
            except Exception:
                continue
        return value

    # Handle datetime types
    if target_type == datetime:
        # check github's datetime format that is not exactly what datetime wants ...
        if value [-1] == 'Z':
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        return datetime.fromisoformat(value)
    elif target_type == date:
        return date.fromisoformat(value)
    elif is_dataclass(target_type):
        return target_type(**json.loads(value))
    elif origin == list:
        inner_type = get_args(target_type)[0]
        return [deserialize_value(v, inner_type) for v in json.loads(value)]
    elif target_type == bool:
        # bool("False") is True, so parse explicitly
        return value in (True, 1, "1", "True", "true", "TRUE", "yes")
    else:
        # Convert to primitive type if needed
        try:
            return target_type(value)
        except Exception:
            return value


def dataclass_to_row(obj: Any) -> dict:
    """Flatten dataclass into a row dict (for CSV)."""
    row = {}
    for f in fields(obj):
        row[f.name] = serialize_value(getattr(obj, f.name))
    return row


def row_to_dataclass(row: dict, cls: Type[T]) -> T:
    """Rebuild dataclass from a row dict (from CSV).

    A column missing from the CSV (e.g. schema added after a previous run)
    falls back to the field's default/default_factory, so old CSVs read with
    the new fields at their defaults instead of None.

    Field types are resolved with get_type_hints because modules using
    `from __future__ import annotations` store them as strings, which
    deserialize_value cannot match otherwise."""
    try:
        hints = typing.get_type_hints(cls)
    except Exception:
        hints = {}
    kwargs = {}
    for f in fields(cls):
        ftype = hints.get(f.name, f.type)
        if f.name in row:
            kwargs[f.name] = deserialize_value(row[f.name], ftype)
        elif f.default is not MISSING:
            kwargs[f.name] = f.default
        elif f.default_factory is not MISSING:  # type: ignore[misc]
            kwargs[f.name] = f.default_factory()  # type: ignore[misc]
        else:
            kwargs[f.name] = deserialize_value(None, ftype)
    return cls(**kwargs)


# ---------- Main API ----------

def write_dataclasses_to_csv(filename: Path, objects: list[Any], cls: type[T]):
    """Write CSV atomically (tmp file + os.replace) so a crash mid-write never
    leaves a truncated file that a later read-old-and-merge would ingest."""
    filename = Path(filename)
    tmp = Path(str(filename) + ".tmp")
    try:
        with open(tmp, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=[f.name for f in fields(cls)])
            writer.writeheader()
            for obj in objects:
                writer.writerow(dataclass_to_row(obj))
        os.replace(tmp, filename)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_dataclasses_from_csv(filename: Path, cls: type[T]) -> list[T]:
    with open(filename, newline="") as f:
        reader = csv.DictReader(f)
        return [row_to_dataclass(row, cls) for row in reader]


def merge_dataclasses_to_csv(filename: Path, new_objects: list[Any], cls: type[T], key_fn) -> None:
    """Read-old + merge by key + atomic write; new objects win on key conflict.

    Used in refresh mode so re-fetching a window (overlap day, conservative
    watermark) stays idempotent. If the old file exists but cannot be parsed,
    it is preserved as <name>.corrupt-<ts> and the merge starts fresh."""
    filename = Path(filename)
    old: list[Any] = []
    if filename.exists():
        try:
            old = read_dataclasses_from_csv(filename, cls)
        except Exception:
            backup = Path(str(filename) + f".corrupt-{int(datetime.now(timezone.utc).timestamp())}")
            os.replace(filename, backup)
            old = []
    merged: dict[Any, Any] = {}
    for obj in old:
        merged[key_fn(obj)] = obj
    for obj in new_objects:
        merged[key_fn(obj)] = obj
    write_dataclasses_to_csv(filename, list(merged.values()), cls)
