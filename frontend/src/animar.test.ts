import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { animar } from "./animar";

describe("animação num aparelho lento", () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["performance", "requestAnimationFrame", "cancelAnimationFrame"] });
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  /** Trava o aparelho: o próximo quadro só vem depois de `ms`. */
  const travar = (ms: number) => {
    vi.setSystemTime(Date.now() + ms);
    vi.advanceTimersByTime(ms);
  };

  it("avisa quando o relógio passa do limite e para quando o passo devolve false", () => {
    const passos: boolean[] = [];
    animar(1000, (_, estourou) => {
      passos.push(estourou);
      return !estourou;
    });
    travar(900);
    expect(passos).not.toContain(true);
    travar(500);
    expect(passos.filter(Boolean)).toHaveLength(1);
  });

  it("cancelar para na hora", () => {
    const passo = vi.fn(() => true);
    animar(1000, passo)();
    travar(500);
    expect(passo).not.toHaveBeenCalled();
  });
});
