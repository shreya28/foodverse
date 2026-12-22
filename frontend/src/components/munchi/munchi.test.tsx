import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { greeting, pageKey, streamChat, type MunchiEvent } from "@/lib/munchi";
import { Markdown } from "./markdown";
import { EXPRESSIONS, MunchiMascot } from "./mascot";

describe("Munchi markdown", () => {
  it("renders lists, bold, code and citations", () => {
    const { container } = render(<Markdown text={"**Stack**\n- Next.js [1]\n- FastAPI [2]\n\n```python\ndef hi():\n    return 1\n```"} />);
    expect(container.querySelectorAll("li")).toHaveLength(2);
    expect(container.querySelector("strong")?.textContent).toBe("Stack");
    expect(container.querySelector("pre code")?.textContent).toContain("def hi()");
    expect(container.querySelectorAll("sup")).toHaveLength(2);
  });

  it("never renders raw HTML or unsafe links", () => {
    const { container } = render(<Markdown text={'<img src=x onerror="alert(1)"> [click](javascript:alert(1)) [ok](/discover)'} />);
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain("<img src=x");
    const links = container.querySelectorAll("a");
    expect(links).toHaveLength(1);
    expect(links[0].getAttribute("href")).toBe("/discover");
  });
});

describe("Munchi greetings", () => {
  it("introduces itself and offers a tour on the first visit", () => {
    const g = greeting("/discover", true);
    expect(g.offerTour).toBe(true);
    expect(g.text).toContain("Munchi");
  });

  it("maps nested pages to their module", () => {
    expect(pageKey("/experiences/movie-night")).toBe("/experiences");
    expect(pageKey("/crave-ai/agents")).toBe("/crave-ai/agents");
  });

  it("greets returning visitors by time of day or page", () => {
    vi.spyOn(Math, "random").mockReturnValue(0.99);
    expect(greeting("/pocket", false, 23).text).toMatch(/night/i);
    expect(greeting("/pocket", false, 8).text).toMatch(/morning/i);
  });
});

describe("Munchi mascot", () => {
  it("renders every expression", () => {
    for (const e of EXPRESSIONS) {
      const { container, unmount } = render(<MunchiMascot expression={e} title={`Munchi ${e}`} />);
      expect(container.querySelector("svg")).not.toBeNull();
      expect(screen.getByRole("img", { name: `Munchi ${e}` })).toBeTruthy();
      unmount();
    }
  });
});

describe("streamChat", () => {
  afterEach(() => vi.restoreAllMocks());

  it("parses server-sent events split across chunks", async () => {
    const enc = new TextEncoder();
    const parts = ['data: {"type":"start","conversation_id":"c1"}\n\ndata: {"type":"del', 'ta","value":"Hi"}\n\n', 'data: {"type":"done","message_id":"m","agents":[],"sources":[],"mode":"ai","actions":[]}\n\n'];
    const body = new ReadableStream({
      start(c) {
        parts.forEach((p) => c.enqueue(enc.encode(p)));
        c.close();
      },
    });
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } }));
    const events: MunchiEvent[] = [];
    await streamChat({ message: "hi" }, (e) => events.push(e));
    expect(events.map((e) => e.type)).toEqual(["start", "delta", "done"]);
  });

  it("turns an error response into an ApiError", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ error: { code: "rate_limited", message: "Slow down" } }), { status: 429 }));
    await expect(streamChat({ message: "hi" }, () => {})).rejects.toMatchObject({ status: 429, code: "rate_limited" });
  });
});
