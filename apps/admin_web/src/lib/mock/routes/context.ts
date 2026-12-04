/** In-memory stand-in state for mock mode. */

export type MockHold = {
  holdId: string;
  symbol: string;
  side: string;
  status: string;
  executeAt: string;
  quantity: string;
};

const OPENING_HOLD: MockHold = {
  holdId: "hold-aaa",
  symbol: "AAA",
  side: "buy",
  status: "pending",
  executeAt: "2026-12-07T09:45:00-05:00",
  quantity: "4",
};

const HOLD_STORAGE_KEY = "findingalpha-mock-holds";

function readMockHolds(): MockHold[] {
  if (typeof sessionStorage === "undefined") return [{ ...OPENING_HOLD }];
  const raw = sessionStorage.getItem(HOLD_STORAGE_KEY);
  if (!raw) return [{ ...OPENING_HOLD }];
  try {
    const parsed = JSON.parse(raw) as MockHold[];
    if (Array.isArray(parsed) && parsed.length > 0 && parsed[0]?.holdId) return parsed;
  } catch {
    return [{ ...OPENING_HOLD }];
  }
  return [{ ...OPENING_HOLD }];
}

export const mockHolds: MockHold[] = readMockHolds();

export function rememberMockHolds(): void {
  if (typeof sessionStorage === "undefined") return;
  sessionStorage.setItem(HOLD_STORAGE_KEY, JSON.stringify(mockHolds));
}

export function restoreMockHolds(): void {
  const stored = readMockHolds();
  mockHolds.splice(0, mockHolds.length, ...stored);
}

export function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

export function notFound(path: string): Response {
  return json(404, { message: `No mock route for ${path}` });
}

export function resetAdminMockState(): void {
  mockHolds.splice(0, mockHolds.length, { ...OPENING_HOLD });
  if (typeof sessionStorage !== "undefined") sessionStorage.removeItem(HOLD_STORAGE_KEY);
}

export function setMockStaging(on: boolean): void {
  void on;
}
