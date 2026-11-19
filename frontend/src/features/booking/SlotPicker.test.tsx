import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { appointmentsApi } from "../../api/appointments";
import type { Availability } from "../../api/types";
import { SlotPicker } from "./SlotPicker";

afterEach(cleanup);

const availability: Availability = {
  service_id: "svc",
  timezone: "Asia/Phnom_Penh", // UTC+7
  date_from: "2026-11-19",
  days: 7,
  slots: [
    // Thursday 19 Nov 09:00 and 16:30 local, Friday 20 Nov 09:00 local.
    { start_at: "2026-11-19T02:00:00Z", end_at: "2026-11-19T02:30:00Z", employee_ids: ["e1"] },
    { start_at: "2026-11-19T09:30:00Z", end_at: "2026-11-19T10:00:00Z", employee_ids: ["e1"] },
    { start_at: "2026-11-20T02:00:00Z", end_at: "2026-11-20T02:30:00Z", employee_ids: ["e2"] },
  ],
};

function renderPicker(props: { staff?: boolean } = {}) {
  const onSelect = vi.fn();
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <SlotPicker businessId="biz" serviceId="svc" selected={null} onSelect={onSelect} {...props} />
    </QueryClientProvider>,
  );
  return onSelect;
}

beforeEach(() => {
  vi.spyOn(appointmentsApi, "availability").mockResolvedValue(availability);
  vi.spyOn(appointmentsApi, "staffAvailability").mockResolvedValue({ ...availability, slots: [] });
});

describe("SlotPicker", () => {
  it("groups slots by day in the business timezone and shows local times", async () => {
    const onSelect = renderPicker();
    const headings = await screen.findAllByRole("heading", { level: 3 });
    expect(headings).toHaveLength(2); // Thu 19 and Fri 20, in Phnom Penh time
    const thursday = headings[0]!.parentElement!;
    expect(within(thursday).getAllByRole("button")).toHaveLength(2);
    expect(screen.getByText(/Asia\/Phnom_Penh/)).toBeTruthy();

    fireEvent.click(within(thursday).getAllByRole("button")[0]!);
    expect(onSelect).toHaveBeenCalledWith(availability.slots[0]);
    expect(within(thursday).getAllByRole("button")[0]!.textContent).toMatch(/09.00/);
  });

  it("uses the staff endpoint (no minimum notice) when booking on behalf", async () => {
    renderPicker({ staff: true });
    expect(await screen.findByText(/No free times this week/)).toBeTruthy();
    expect(appointmentsApi.staffAvailability).toHaveBeenCalledOnce();
    expect(appointmentsApi.availability).not.toHaveBeenCalled();
  });
});
