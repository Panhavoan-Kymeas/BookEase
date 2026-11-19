import { afterEach, describe, expect, it, vi } from "vitest";

import { addDaysISO, localDateKey, localMidnightUTC, mondayOf, todayIn } from "./time";

describe("business-timezone dates", () => {
  afterEach(() => vi.useRealTimers());

  it("groups an instant by the business's local day, not UTC", () => {
    const instant = "2026-11-18T18:00:00Z"; // 01:00 next day in Phnom Penh (UTC+7)
    expect(localDateKey(instant, "Asia/Phnom_Penh")).toBe("2026-11-19");
    expect(localDateKey(instant, "UTC")).toBe("2026-11-18");
    expect(localDateKey(instant, "America/New_York")).toBe("2026-11-18");
  });

  it("finds local midnight as a UTC instant, across DST changes", () => {
    expect(localMidnightUTC("2026-11-19", "Asia/Phnom_Penh")).toBe("2026-11-18T17:00:00.000Z");
    // New York switches to summer time on 2026-03-08 at 02:00.
    expect(localMidnightUTC("2026-03-08", "America/New_York")).toBe("2026-03-08T05:00:00.000Z");
    expect(localMidnightUTC("2026-03-09", "America/New_York")).toBe("2026-03-09T04:00:00.000Z");
    // Berlin switches back to winter time on 2026-10-25 at 03:00; midnight is still summer time.
    expect(localMidnightUTC("2026-10-25", "Europe/Berlin")).toBe("2026-10-24T22:00:00.000Z");
    expect(localMidnightUTC("2026-10-26", "Europe/Berlin")).toBe("2026-10-25T23:00:00.000Z");
  });

  it("knows the business's today, which can differ from the browser's", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-18T20:00:00Z"));
    expect(todayIn("Asia/Phnom_Penh")).toBe("2026-11-19");
    expect(todayIn("UTC")).toBe("2026-11-18");
    expect(todayIn("Pacific/Honolulu")).toBe("2026-11-18");
  });

  it("does calendar arithmetic on plain dates", () => {
    expect(addDaysISO("2028-02-28", 1)).toBe("2028-02-29"); // leap year
    expect(addDaysISO("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDaysISO("2026-03-01", -1)).toBe("2026-02-28");
    expect(mondayOf("2026-11-19")).toBe("2026-11-16"); // Thursday
    expect(mondayOf("2026-11-22")).toBe("2026-11-16"); // Sunday belongs to the week before
    expect(mondayOf("2026-11-16")).toBe("2026-11-16");
  });
});
