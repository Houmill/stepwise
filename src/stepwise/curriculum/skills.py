"""Authored sub-skills and their strict prerequisites (designed for this project).

These are *not* from Learning Commons. Each sub-skill is attached (PART_OF) to a
real Common Core standard from the imported slice.
"""

from __future__ import annotations

from typing import Dict, List, Tuple

# id -> (name, standard code it is PART_OF)
SUBSKILLS: Dict[str, Tuple[str, str]] = {
    "mult_facts_low": ("Multiplication facts, tables 2 to 5", "3.OA.C.7"),
    "mult_facts_high": ("Multiplication facts, tables 6 to 9", "3.OA.C.7"),
    "sub_no_regroup": ("Subtraction without regrouping", "3.NBT.A.2"),
    "sub_regroup": ("Subtraction with regrouping", "4.NBT.B.4"),
    "place_value": ("Place value and bringing down the next digit", "4.NBT.A.1"),
    "quotient_estimate": ("Choosing the quotient digit", "4.NBT.B.6"),
    "zero_in_quotient": ("Writing a zero when the partial dividend is smaller than the divisor", "4.NBT.B.6"),
    "remainder": ("Stating the remainder", "4.NBT.B.6"),
    "long_division": ("Long division, the whole procedure", "4.NBT.B.6"),
    "add_carry": ("Addition with carrying", "3.NBT.A.2"),
    "mult_carry": ("Carrying within a multiplication row", "4.NBT.B.5"),
    "partial_products": ("Shifting and adding partial products", "4.NBT.B.5"),
    "multi_subtraction": ("Multi-digit subtraction, the whole procedure", "4.NBT.B.4"),
    "multi_multiplication": ("Multi-digit multiplication, the whole procedure", "4.NBT.B.5"),
    "add_no_carry": ("Addition without carrying", "2.NBT.B.5"),
    "multi_addition": ("Multi-digit addition, the whole procedure", "4.NBT.B.4"),
    "dec_align": ("Lining up decimal points (writing a number to more decimal places)", "5.NBT.B.7"),
    "dec_point": ("Placing the decimal point in the answer", "5.NBT.B.7"),
    "dec_addsub": ("Adding and subtracting decimals, the whole procedure", "5.NBT.B.7"),
    "frac_common_den": ("Finding a common denominator", "5.NF.A.1"),
    "frac_equiv": ("Rewriting a fraction with a new denominator", "4.NF.A.1"),
    "frac_addsub_like": ("Adding and subtracting fractions with the same denominator", "4.NF.B.3"),
    "frac_simplify": ("Writing a fraction in lowest terms", "4.NF.A.1"),
    "frac_addsub": ("Adding and subtracting fractions, the whole procedure", "5.NF.A.1"),
    "frac_mul": ("Multiplying numerators and denominators", "5.NF.B.4"),
    "frac_multiplication": ("Multiplying fractions, the whole procedure", "5.NF.B.4"),
}

# (skill, prerequisite): skill REQUIRES prerequisite
REQUIRES: List[Tuple[str, str]] = [
    ("long_division", "quotient_estimate"),
    ("long_division", "sub_regroup"),
    ("long_division", "place_value"),
    ("long_division", "zero_in_quotient"),
    ("long_division", "remainder"),
    ("quotient_estimate", "mult_facts_high"),
    ("mult_facts_high", "mult_facts_low"),
    ("sub_regroup", "sub_no_regroup"),
    ("multi_subtraction", "sub_regroup"),
    ("multi_subtraction", "place_value"),
    ("multi_multiplication", "mult_facts_high"),
    ("multi_multiplication", "mult_carry"),
    ("multi_multiplication", "partial_products"),
    ("mult_carry", "mult_facts_low"),
    ("partial_products", "add_carry"),
    ("partial_products", "place_value"),
    ("add_carry", "add_no_carry"),
    ("multi_addition", "add_carry"),
    ("multi_addition", "place_value"),
    ("dec_addsub", "dec_align"),
    ("dec_addsub", "dec_point"),
    ("dec_addsub", "add_carry"),
    ("dec_addsub", "sub_regroup"),
    ("dec_align", "place_value"),
    ("dec_point", "place_value"),
    ("frac_addsub", "frac_common_den"),
    ("frac_addsub", "frac_equiv"),
    ("frac_addsub", "frac_addsub_like"),
    ("frac_addsub", "frac_simplify"),
    ("frac_common_den", "mult_facts_high"),
    ("frac_equiv", "mult_facts_high"),
    ("frac_simplify", "mult_facts_high"),
    ("frac_multiplication", "frac_mul"),
    ("frac_multiplication", "frac_simplify"),
    ("frac_mul", "mult_facts_high"),
]


def prerequisites(skill: str) -> List[str]:
    return [b for a, b in REQUIRES if a == skill]


def closure(skill: str) -> List[str]:
    """All transitive prerequisites of a skill (excluding itself)."""
    seen: List[str] = []
    stack = prerequisites(skill)
    while stack:
        s = stack.pop()
        if s not in seen:
            seen.append(s)
            stack.extend(prerequisites(s))
    return seen


# Which of the lessons aligned to a sub-skill's standard to suggest first: a case-insensitive regular expression
# matched against "<section>: <lesson name>" of the Illustrative Mathematics 360 lessons in the curriculum slice.
# Authored for this project; lessons that do not match are still listed after the ones that do.
LESSON_HINTS = {
    "mult_facts_low": r"multiplication (table|game|center|strateg)|familiar products",
    "mult_facts_high": r"multiplication (table|game|center|strateg)|familiar products",
    "sub_no_regroup": r"subtract",
    "sub_regroup": r"subtraction algorithm|zeros in the standard algorithm|standard algorithm to add and subtract",
    "place_value": r"place value|ten times|same digit",
    "quotient_estimate": r"multi-digit division|partial quotients|quotient",
    "zero_in_quotient": r"multi-digit division|partial quotients",
    "remainder": r"remainder",
    "long_division": r"multi-digit division|partial quotients",
    "add_carry": r"addition algorithm|add within 1,000",
    "mult_carry": r"multi-digit multiplication|standard algorithm",
    "partial_products": r"partial products",
    "multi_subtraction": r"standard algorithm|within 1,000,000",
    "multi_multiplication": r"multi-digit multiplication|standard algorithm",
    "add_no_carry": r"add within|add and subtract within 100|tens and hundreds",
    "multi_addition": r"standard algorithm|within 1,000,000",
    "dec_align": r"add and subtract decimals|decimal (addition|subtraction)|addition mistakes",
    "dec_point": r"add and subtract decimals|decimal (addition|subtraction)|addition mistakes",
    "dec_addsub": r"add and subtract decimals",
    "frac_common_den": r"unlike denominators|sorts of denominators",
    "frac_equiv": r"equivalent fractions|use (multiples|factors)",
    "frac_addsub_like": r"fractions as sums|add, subtract",
    "frac_simplify": r"use factors to find equivalent|equivalent fractions",
    "frac_addsub": r"unlike denominators",
    "frac_mul": r"fraction multiplication|multiply (more )?fractions",
    "frac_multiplication": r"fraction multiplication|multiply (more )?fractions",
}
