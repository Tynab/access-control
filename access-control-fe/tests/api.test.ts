import { afterEach, describe, expect, it, vi } from "vitest";

import { api, ApiError, detailOf } from "../lib/api";

function respond(status: number, body: unknown) {
  return vi.fn(async () => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
}

afterEach(() => vi.unstubAllGlobals());

describe("detailOf", () => {
  it("reads FastAPI string and validation details", () => {
    expect(detailOf({ detail: "Thiếu token" })).toBe("Thiếu token");
    expect(detailOf({ detail: [{ msg: "Câu hỏi không được để trống" }] })).toBe("Câu hỏi không được để trống");
    expect(detailOf({ other: 1 })).toBeNull();
    expect(detailOf(null)).toBeNull();
  });
});

describe("api", () => {
  it("sends the token as a Bearer header and the question as JSON", async () => {
    const fetchMock = respond(200, { answer: "ok", sources: [], candidates: [], denied_count: 0, audit_event: {} });
    vi.stubGlobal("fetch", fetchMock);
    await api.ask("abc", "Câu hỏi");
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toMatch(/\/ask$/);
    const headers = new Headers(init.headers);
    expect(headers.get("Authorization")).toBe("Bearer abc");
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(JSON.parse(init.body as string)).toEqual({ question: "Câu hỏi" });
  });

  it("turns an error response into ApiError with the backend's message", async () => {
    vi.stubGlobal("fetch", respond(401, { detail: "Sai tài khoản hoặc mật khẩu" }));
    await expect(api.passwordLogin("mai", "x")).rejects.toMatchObject({ status: 401, message: "Sai tài khoản hoặc mật khẩu" });
  });

  it("reports a network failure as status 0", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("fetch failed"); }));
    const error = await api.health().catch((caught: unknown) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(0);
  });
});
