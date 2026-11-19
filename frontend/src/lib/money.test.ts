import { describe, expect, it } from "vitest";

import { formatMoney } from "./money";

describe("formatMoney", () => {
  it("formats decimal strings without floating point", () => {
    expect(formatMoney("12.00", "USD")).toBe("12.00 USD");
    expect(formatMoney("1234567.5", "USD")).toBe("1,234,567.50 USD");
    expect(formatMoney("0.10", "EUR")).toBe("0.10 EUR");
    expect(formatMoney("999", "KHR")).toBe("999.00 KHR");
    // 0.1 + 0.2 style errors cannot happen: the string is never parsed as a number.
    expect(formatMoney("90071992547409.93", "USD")).toBe("90,071,992,547,409.93 USD");
  });
});
