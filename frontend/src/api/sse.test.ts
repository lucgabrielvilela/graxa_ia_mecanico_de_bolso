import { describe, expect, it } from "vitest";

import { LeitorSSE } from "./sse";

describe("LeitorSSE", () => {
  it("lê vários eventos de um pedaço só", () => {
    const leitor = new LeitorSSE();

    const eventos = leitor.empurrar(
      'event: etapa\ndata: {"dados":{"etapa":"pensando"}}\n\n' +
        'event: alerta\ndata: {"dados":{"texto":"Pare"}}\n\n',
    );

    expect(eventos).toEqual([
      { tipo: "etapa", dados: { etapa: "pensando" } },
      { tipo: "alerta", dados: { texto: "Pare" } },
    ]);
  });

  it("junta um evento que chegou cortado no meio", () => {
    const leitor = new LeitorSSE();

    expect(leitor.empurrar('event: erro\ndata: {"dados":{"mens')).toEqual([]);
    expect(leitor.empurrar('agem":"ops"}}\n')).toEqual([]);
    expect(leitor.empurrar("\n")).toEqual([{ tipo: "erro", dados: { mensagem: "ops" } }]);
  });

  it("aceita quebra de linha do Windows", () => {
    const leitor = new LeitorSSE();

    expect(leitor.empurrar('event: etapa\r\ndata: {"dados":{"etapa":"revisando"}}\r\n\r\n')).toEqual([
      { tipo: "etapa", dados: { etapa: "revisando" } },
    ]);
  });

  it.each([
    ["tipo desconhecido", 'event: outro\ndata: {"dados":{}}\n\n'],
    ["sem dados", "event: etapa\n\n"],
    ["JSON quebrado", "event: etapa\ndata: {quebrado\n\n"],
    ["dados que não são objeto", 'event: etapa\ndata: {"dados":"texto"}\n\n'],
    ["comentário de keep-alive", ": ping\n\n"],
  ])("ignora %s", (_, bruto) => {
    expect(new LeitorSSE().empurrar(bruto)).toEqual([]);
  });
});
