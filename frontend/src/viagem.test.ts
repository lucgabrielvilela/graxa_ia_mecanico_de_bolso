import { describe, expect, it } from "vitest";

import { ARRANCADA, FREADA, quadro } from "./viagem";

const FIM = ARRANCADA + FREADA;
const quadros = Array.from({ length: FIM / 10 + 1 }, (_, i) => quadro(i * 10));

describe("viagem do menu até o chat", () => {
  it("sai parado e chega parado, bem na vaga", () => {
    expect(quadro(0)).toMatchObject({ pagina: -0, carro: 0, percurso: 0, inclinacao: -0, farol: 0, chegada: 0 });
    const fim = quadro(FIM);
    expect(fim.pagina).toBe(0);
    expect(fim.carro).toBe(0);
    expect(fim.chegada).toBe(1);
    expect(fim.inclinacao).toBeCloseTo(0);
    expect(fim.farol).toBe(0);
  });

  it("o carro nunca anda de ré nem dá pulo", () => {
    for (let i = 1; i < quadros.length; i++) {
      const andou = quadros[i]!.percurso - quadros[i - 1]!.percurso;
      expect(andou).toBeGreaterThanOrEqual(0);
      expect(andou).toBeLessThan(0.06);
      expect(Math.abs(quadros[i]!.carro - quadros[i - 1]!.carro)).toBeLessThan(0.02);
      expect(Math.abs(quadros[i]!.inclinacao - quadros[i - 1]!.inclinacao)).toBeLessThan(0.2);
    }
  });

  it("na troca o menu já saiu inteiro e o chat ainda não entrou", () => {
    expect(quadro(ARRANCADA - 0.01).pagina).toBeLessThan(-1);
    expect(quadro(ARRANCADA).pagina).toBeGreaterThan(1);
  });

  it("levanta a frente arrancando e afunda freando", () => {
    expect(quadro(ARRANCADA * 0.3).inclinacao).toBeLessThan(-1);
    expect(quadro(ARRANCADA + FREADA * 0.5).inclinacao).toBeGreaterThan(0.9);
  });
});
