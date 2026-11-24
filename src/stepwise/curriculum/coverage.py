"""How much of each learning component (Achievement Network, via Learning Commons) Stepwise actually observes.

Authored for this project, one entry per learning component that supports a core standard:

    checked   Stepwise asks for this written method and judges every step (a range limit is noted)
    partly    the component allows any strategy and Stepwise checks one written method, or Stepwise
              offers only some of its cases
    not       not observed: models, explanations, recognising, recall on its own, or numbers and
              operations Stepwise does not offer

Ranges offered: addition and subtraction up to 9,999; multiplication up to 999 x 99; long division of
2- to 4-digit numbers by one-digit divisors; decimals to hundredths (add, subtract); fractions (add, subtract,
multiply; no mixed numbers).
"""

from __future__ import annotations

from typing import Dict, Optional, Tuple

ONE_METHOD = "any strategy counts; Stepwise checks the standard written method only"

COVERAGE: Dict[str, Tuple[str, Optional[str], str]] = {
    # 2.NBT.B.5, 3.NBT.A.2
    "39d56ac9": ("partly", "addition", ONE_METHOD),
    "41093be0": ("partly", "subtraction", ONE_METHOD),
    "18fca54d": ("partly", "subtraction", ONE_METHOD),
    "f7731421": ("partly", "addition", ONE_METHOD),
    # 3.OA.C.7
    "5a0a81bb": ("not", None, "division facts are not asked on their own"),
    "dd8b4c11": ("partly", "multiplication", "products are checked as steps inside multiplication and division"),
    "ee3360f2": ("partly", "multiplication", "products are checked as steps; recall from memory is not timed or isolated"),
    # 4.NBT.A.1
    "10c7a285": ("not", None, "place-value reasoning is not asked"),
    "cb2cec73": ("not", None, "place-value reasoning is not asked"),
    # 4.NBT.B.4
    "7d5e2ea9": ("checked", "subtraction", "numbers up to 9,999"),
    "bd0c4c17": ("checked", "addition", "numbers up to 9,999"),
    # 4.NBT.B.5
    "095babd2": ("not", None, "models and explanations are not observed"),
    "30ca2946": ("not", None, "models and explanations are not observed"),
    "cb82dee4": ("not", None, "models and explanations are not observed"),
    "17023c31": ("partly", "multiplication", ONE_METHOD),
    "1e8857da": ("partly", "multiplication", ONE_METHOD),
    "4e8bd7bf": ("partly", "multiplication", ONE_METHOD),
    "9a93208c": ("partly", "multiplication", ONE_METHOD),
    "a0cdda07": ("partly", "multiplication", ONE_METHOD),
    "bb6ce866": ("partly", "multiplication", ONE_METHOD),
    "57a1b686": ("not", None, "four-digit factors are not offered"),
    # 4.NBT.B.6
    "437e6968": ("partly", "long_division", ONE_METHOD),
    "47171d80": ("partly", "long_division", ONE_METHOD),
    "81aefb08": ("partly", "long_division", ONE_METHOD),
    "d5bcfb8d": ("partly", "long_division", ONE_METHOD),
    "f6809045": ("partly", "long_division", ONE_METHOD),
    "f7db0623": ("partly", "long_division", ONE_METHOD),
    "6e0b8067": ("not", None, "models and explanations are not observed"),
    "9d81bd35": ("not", None, "models and explanations are not observed"),
    "d98ddefd": ("not", None, "models and explanations are not observed"),
    # 4.NF.A.1
    "13498e57": ("checked", "fraction_addsub", "the convert steps of adding and subtracting fractions"),
    "c3b684c1": ("checked", "fraction_addsub", "the convert steps of adding and subtracting fractions"),
    "5f61cb2a": ("not", None, "recognising equivalent fractions is not asked"),
    "df5f3fb2": ("not", None, "recognising equivalent fractions is not asked"),
    "74de8dae": ("not", None, "models and explanations are not observed"),
    # 4.NF.B.3
    "28d45152": ("not", None, "decomposing into unit fractions is not asked"),
    # 5.NBT.B.5
    "c944c44a": ("checked", "multiplication", "up to 999 x 99"),
    "f71f6845": ("not", None, "3-digit multipliers are not offered"),
    "39c3502c": ("not", None, "4-digit factors are not offered"),
    "39865eff": ("not", None, "4-digit factors are not offered"),
    # 5.NBT.B.6
    "05283aa2": ("not", None, "two-digit divisors are not offered"),
    "e8d8c43a": ("not", None, "two-digit divisors are not offered"),
    "3e1d35e9": ("not", None, "models and explanations are not observed"),
    "5a571ee0": ("not", None, "models and explanations are not observed"),
    # 5.NBT.B.7
    "425dce77": ("partly", "decimals", ONE_METHOD),
    "445dd0dd": ("partly", "decimals", ONE_METHOD),
    "a42d73b8": ("partly", "decimals", "the written method is checked; relating strategies to it is not"),
    "9965bcb5": ("partly", "decimals", "the written method is checked; relating strategies to it is not"),
    "486045b7": ("not", None, "multiplying decimals is not offered"),
    "bb674a90": ("not", None, "multiplying decimals is not offered"),
    "90b36ead": ("not", None, "dividing decimals is not offered"),
    "c2ad2555": ("not", None, "dividing decimals is not offered"),
    # 5.NF.A.1
    "089c550e": ("checked", "fraction_addsub", "every step, including the common denominator"),
    "d022d8d2": ("checked", "fraction_addsub", "every step, including the common denominator"),
    "3f8f80e7": ("not", None, "mixed numbers are not offered"),
    "d2565c2d": ("not", None, "mixed numbers are not offered"),
    # 5.NF.B.4
    "4aeee2dd": ("partly", "fraction_multiply", "fraction x fraction only; a whole number x fraction is not offered"),
    # 6.NS.B.2
    "019a93e7": ("partly", "long_division", "one-digit divisors only"),
    "fa745fbb": ("partly", "long_division", "4-digit dividends, one-digit divisors only"),
}
