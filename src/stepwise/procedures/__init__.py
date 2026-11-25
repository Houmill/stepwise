"""Procedure registry. Adding a procedure = writing one module and registering it here."""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional

from .base import E_UNCLASSIFIED, ErrorTypeDef, Problem, Procedure, Step  # noqa: F401
from .addition import Addition
from .decimals import Decimals
from .division import LongDivision
from .fractions import FractionAddSub, FractionMultiply
from .multiplication import Multiplication
from .subtraction import Subtraction

_REGISTRY: Dict[str, Procedure] = {}


def register(proc: Procedure) -> Procedure:
    _REGISTRY[proc.id] = proc
    return proc


for _p in (Subtraction(), LongDivision(), Multiplication(), Addition(), Decimals(), FractionAddSub(), FractionMultiply()):
    register(_p)


def get(pid: str, registry: Optional[Dict[str, Procedure]] = None) -> Procedure:
    reg = registry if registry is not None else _REGISTRY
    if pid not in reg:
        raise KeyError(f"unknown procedure '{pid}'")
    return reg[pid]


def all_procedures(registry: Optional[Dict[str, Procedure]] = None) -> List[Procedure]:
    return list((registry if registry is not None else _REGISTRY).values())


def procedure_list(registry: Optional[Dict[str, Procedure]] = None) -> str:
    """Procedure ids for help text, experimental ones marked."""
    return ", ".join(p.id + (" (experimental)" if p.experimental else "") for p in all_procedures(registry))


def default_registry() -> Dict[str, Procedure]:
    return dict(_REGISTRY)


def error_vocabulary(procs: Iterable[Procedure]) -> Dict[str, ErrorTypeDef]:
    """Union of error types; a shared id must mean the same thing everywhere."""
    out: Dict[str, ErrorTypeDef] = {}
    for p in procs:
        for e in p.error_types:
            if e.id in out:
                prev = out[e.id]
                if set(prev.points_to) != set(e.points_to):
                    raise ValueError(f"error type {e.id} points to different skills in different procedures")
            else:
                out[e.id] = e
    return out
