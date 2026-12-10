import { describe, expect, it } from "vitest";

import { formatBytes, formatMs, titleCase } from "./format";

describe("formatBytes", () => {
  it("renders byte and kilobyte values", () => {
    expect(formatBytes(512)).toBe("512 B");
    expect(formatBytes(2048)).toBe("2.0 KB");
    expect(formatBytes(5 * 1024 * 1024)).toBe("5.0 MB");
  });

  it("rejects invalid input instead of printing NaN", () => {
    expect(formatBytes(-1)).toBe("—");
    expect(formatBytes(Number.NaN)).toBe("—");
  });
});

describe("formatMs", () => {
  it("switches to seconds above one second", () => {
    expect(formatMs(120)).toBe("120 ms");
    expect(formatMs(2500)).toBe("2.50 s");
    expect(formatMs(null)).toBe("—");
  });
});

describe("titleCase", () => {
  it("formats role and status values", () => {
    expect(titleCase("workspace_admin")).toBe("Workspace Admin");
    expect(titleCase("indexed")).toBe("Indexed");
  });
});
