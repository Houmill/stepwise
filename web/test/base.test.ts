// Helpers the fixtures cannot reach: the same cases as tests/test_decimals.py::test_norm_of_decimals.
import { describe, expect, it } from "vitest";
import { PROCEDURES, gcd, lcm, norm, same } from "../src/engine";
import { digitsOnly, fmt } from "../src/engine/decimals";

describe("norm and same", () => {
  it("normalises whole numbers and decimals like Python", () => {
    expect(norm("007")).toBe("7");
    expect(norm("03.50")).toBe("3.5");
    expect(norm("4.0")).toBe("4");
    expect(norm(".5")).toBe("0.5");
    expect(norm("7.")).toBe("7");
    expect(norm("1.2.3")).toBe("1.2.3");
    expect(norm(".")).toBe(".");
    expect(same("2.50", "2.5")).toBe(true);
    expect(same("2.5", "0.25")).toBe(false);
  });
  it("formats and strips decimals", () => {
    expect(fmt(1625, 2)).toBe("16.25");
    expect(fmt(5, 2)).toBe("0.05");
    expect(digitsOnly("03.50")).toBe("35");
    expect(digitsOnly("1.2.3")).toBe(null);
    expect([gcd(12, 18), lcm(4, 6)]).toEqual([6, 12]);
  });
});

describe("typed operands", () => {
  it("parses decimals and fractions", () => {
    expect(PROCEDURES.decimals.parseOperands!("12.5 + 3.75")).toEqual([125, 1, 375, 2, 0]);
    expect(PROCEDURES.decimals.parseOperands!("7 − 2.35")).toEqual([7, 0, 235, 2, 1]);
    expect(PROCEDURES.fraction_addsub.parseOperands!("1/3 + 1/4")).toEqual([1, 3, 1, 4, 0]);
    expect(PROCEDURES.fraction_addsub.parseOperands!("3/4 - 1/6")).toEqual([3, 4, 1, 6, 1]);
    expect(PROCEDURES.fraction_multiply.parseOperands!("2/3 x 3/4")).toEqual([2, 3, 3, 4]);
    expect(PROCEDURES.fraction_multiply.parseOperands!("2/3 + 3/4")).toBe(null);
  });
  it("accepts any common denominator up to 144", () => {
    const p = { procedure: "fraction_addsub", operands: [1, 6, 1, 3, 0] };
    const s = PROCEDURES.fraction_addsub.expectedSteps(p)[0];
    expect(["6", "12", "18", "144"].map((v) => PROCEDURES.fraction_addsub.accepts!(s, v, "6"))).toEqual([true, true, true, true]);
    expect(["9", "150", "x"].map((v) => PROCEDURES.fraction_addsub.accepts!(s, v, "6"))).toEqual([false, false, false]);
  });
});
