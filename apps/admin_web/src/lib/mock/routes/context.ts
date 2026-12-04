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

export const mockHolds: MockHold[] = [{ ...OPENING_HOLD }];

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
}

export function setMockStaging(on: boolean): void {
  void on;
}
