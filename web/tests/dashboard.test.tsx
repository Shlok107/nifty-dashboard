import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import snapshot from "@/fixtures/snapshot.json";
import type { Snapshot } from "@/lib/types";

const snap = snapshot as unknown as Snapshot;

async function open() {
  vi.resetModules();
  vi.stubEnv("NEXT_PUBLIC_DATA_MODE", "fixtures");
  const { Dashboard } = await import("@/components/Dashboard");
  render(<Dashboard />);
  await screen.findByRole("heading", { level: 1 });
}

beforeEach(() => {
  document.documentElement.dataset.theme = "dark";
});

describe("modules render from the fixture", () => {
  it.each(snap.modules.map((m) => [m.id, m.title] as const))("module %i: %s", async (id, title) => {
    await open();
    const card = within(document.getElementById(`m${id}`)!);
    expect(card.getByRole("heading", { level: 2 }).getAttribute("title")).toBe(title); // short label shown, full title kept
    expect(card.getByText(/as of/).textContent).toContain("IST");
    expect(card.getAllByText("Simulated/Seeded").length).toBeGreaterThan(0);
    expect(card.queryByText(/could not be drawn/)).toBeNull();
  });
});

describe("keyboard", () => {
  it("jumps, switches theme and opens panels", async () => {
    await open();
    fireEvent.keyDown(window, { key: "5" });
    expect(document.getElementById("m5")!.className).toContain("active");
    fireEvent.keyDown(window, { key: "0" });
    expect(document.getElementById("m10")!.className).toContain("active");
    fireEvent.keyDown(window, { key: "t" });
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(localStorage.getItem("nmi:v1:theme")).toBe('"light"');
    fireEvent.keyDown(window, { key: "/" });
    expect(document.activeElement).toBe(screen.getByRole("searchbox"));
    (document.activeElement as HTMLElement).blur();
    fireEvent.keyDown(window, { key: "h" });
    expect(screen.getByRole("dialog", { name: "Nifty heavyweights" }).textContent).toContain("HDFC Bank");
  });
});

describe("search and alerts", () => {
  it("filters headlines", async () => {
    await open();
    fireEvent.change(screen.getByRole("searchbox"), { target: { value: "gst council" } });
    expect(within(document.getElementById("m9")!).getAllByRole("listitem")).toHaveLength(1);
    expect(document.getElementById("m8")!.textContent).toContain("No headlines match");
  });
  it("an alert fires once, shows a toast and is saved as fired", async () => {
    await open();
    fireEvent.keyDown(window, { key: "w" });
    fireEvent.change(screen.getByLabelText("Level"), { target: { value: "25000" } });
    act(() => screen.getByRole("button", { name: "Add alert" }).click());
    await waitFor(() => expect(screen.getByRole("status").textContent).toContain("Nifty 50 is above 25,000.00"));
    expect(screen.getByRole("status").children).toHaveLength(1);
    expect(JSON.parse(localStorage.getItem("nmi:v1:alerts")!)[0].armed).toBe(false);
  });
});
