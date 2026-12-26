import { describe, expect, it } from "vitest";

import { quando } from "./tempo";

const AGORA = new Date(2026, 11, 26, 15, 0);

describe("quando", () => {
  it.each([
    [new Date(2026, 11, 26, 0, 5), "hoje"],
    [new Date(2026, 11, 26, 18, 0), "hoje"],
    [new Date(2026, 11, 25, 23, 59), "ontem"],
  ])("%s vira %s", (data, esperado) => {
    expect(quando(data.toISOString(), AGORA)).toBe(esperado);
  });

  it("mais antigo vira data curta", () => {
    expect(quando(new Date(2026, 10, 3).toISOString(), AGORA)).toMatch(/03.*nov/);
  });
});
