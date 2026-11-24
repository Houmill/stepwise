"""Our error patterns matched to published misconceptions (Eedi Misconceptions Graph v1.0, via Learning Commons).

Authored for this project by reading each misconception's wording against what the bug model writes. A match is
made at the level of a *bug model* (one specific wrong behaviour the simulator produces and the classifier names
with an error type), and only when the published wording describes that behaviour:

    same    the misconception describes exactly what the bug model writes
    close   it describes the same misunderstanding more broadly, or one of the bug model's options

Each entry: (error type, procedures, bug model, Eedi id prefix, strength). The full identifier and the wording are
resolved from the Learning Commons export by ``build-curriculum`` and stored in ``data/curriculum/slice.jsonl``.
Bug models with no published match are listed in ``UNMATCHED`` with the reason, so the coverage is explicit.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

SOURCE = "Eedi Misconceptions Graph v1.0"

MATCHES: List[Tuple[str, Tuple[str, ...], str, str, str]] = [
    # subtraction (also inside long division and decimals)
    ("E_SUB_REGROUP", ("subtraction", "long_division", "decimals"), "smaller_from_larger", "cd60d6c7", "same"),
    ("E_SUB_REGROUP", ("subtraction", "long_division", "decimals"), "borrow_no_decrement", "654b1043", "same"),
    ("E_SUB_REGROUP", ("subtraction", "decimals"), "forgot_lent_digit", "654b1043", "same"),
    ("E_REGROUP_ZERO", ("subtraction", "decimals"), "borrow_across_zero", "733f05ba", "close"),
    ("E_REGROUP_ZERO", ("subtraction", "decimals"), "borrow_across_zero", "7ce246dc", "close"),
    # long division
    ("E_ZERO_OMITTED", ("long_division",), "skipped_zero", "ffd9dcbb", "same"),
    ("E_EST_HIGH", ("long_division",), "quotient_one_high", "251a2a60", "same"),
    ("E_REMAINDER", ("long_division",), "remainder_wrong", "c85adfe4", "close"),
    # multiplication
    ("E_SHIFT", ("multiplication",), "partial_not_shifted", "ccad709f", "same"),
    ("E_SHIFT", ("multiplication",), "partial_not_shifted", "1b2be720", "same"),
    ("E_ADD_CARRY", ("multiplication",), "add_rows_carry", "6c9e4762", "same"),
    # column addition (also inside decimals)
    ("E_ADD_CARRY", ("addition", "decimals"), "ignore_carry_in", "6c9e4762", "same"),
    ("E_ADD_CARRY", ("addition", "decimals"), "ignore_carry_in", "df299583", "close"),
    ("E_ADD_CARRY", ("addition", "decimals"), "whole_column_sum", "66bd366d", "same"),
    ("E_ADD_CARRY", ("addition", "decimals"), "carry_not_written", "6c9e4762", "close"),
    # decimals
    ("E_DEC_ALIGN", ("decimals",), "right_edges_aligned", "004a4d22", "same"),
    ("E_DEC_ALIGN", ("decimals",), "right_edges_aligned", "25d51bf6", "same"),
    ("E_DEC_POINT", ("decimals",), "point_misplaced", "140a459c", "close"),
    # adding and subtracting fractions
    ("E_FRAC_ADD_DEN", ("fraction_addsub",), "add_denominators", "479f001b", "same"),
    ("E_FRAC_ADD_DEN", ("fraction_addsub",), "add_denominators", "b44b2004", "same"),
    ("E_FRAC_ADD_DEN", ("fraction_addsub",), "add_denominators", "de6e6c8b", "same"),
    ("E_FRAC_ADD_DEN", ("fraction_addsub",), "add_denominators", "62b3727b", "same"),
    ("E_FRAC_COMMON_DEN", ("fraction_addsub",), "one_denominator", "b96a117e", "same"),
    ("E_FRAC_COMMON_DEN", ("fraction_addsub",), "one_denominator", "885d791d", "close"),
    ("E_FRAC_EQUIV", ("fraction_addsub",), "added_not_multiplied", "c0cf8c6b", "same"),
    ("E_FRAC_EQUIV", ("fraction_addsub",), "added_not_multiplied", "99a19d3c", "same"),
    ("E_FRAC_SIMPLIFY", ("fraction_addsub", "fraction_multiply"), "partly_simplified", "9b9ade2f", "same"),
    ("E_FRAC_SIMPLIFY", ("fraction_addsub", "fraction_multiply"), "partly_simplified", "75d39db0", "same"),
    ("E_FRAC_SIMPLIFY", ("fraction_addsub", "fraction_multiply"), "not_simplified", "75d39db0", "same"),
    # multiplying fractions
    ("E_FRAC_MUL_ADD", ("fraction_multiply",), "added_not_multiplied", "a8a33830", "same"),
    ("E_FRAC_MUL_ADD", ("fraction_multiply",), "added_not_multiplied", "2260e480", "close"),
    ("E_FRAC_MUL_DEN", ("fraction_multiply",), "kept_common_denominator", "74f4cff9", "same"),
    ("E_FRAC_MUL_DEN", ("fraction_multiply",), "kept_common_denominator", "e1f36936", "close"),
]

# bug models with no published match, and why
UNMATCHED: Dict[str, str] = {
    "misaligned_column": "takes a digit from the neighbouring column; the published alignment misconceptions are about lining up whole numbers",
    "carry_dropped": "a multiplication carry left out; no published wording for multiplication alone",
    "quotient_one_low": "an under-estimated quotient digit; no published wording",
    "wrong_digit_brought_down": "no published wording for bringing down the wrong digit",
    "numerator_unchanged": "denominator converted but numerator kept; no published wording for this step",
    "subtraction_slip": "a slip, not a misconception",
    "addition_slip": "a slip, not a misconception",
    "combine_slip": "a slip, not a misconception",
    "adjacent_fact": "a times-table recall error (a neighbouring fact), not a misconception",
    "fact_error": "a times-table recall error, not a misconception",
    "random": "a random value, not a misconception",
}


def prefixes() -> List[str]:
    out: List[str] = []
    for m in MATCHES:
        if m[3] not in out:
            out.append(m[3])
    return out
