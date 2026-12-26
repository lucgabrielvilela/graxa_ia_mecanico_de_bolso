import { describe, expect, it } from "vitest";

import type { RespostaFinal, Transcricao } from "../api/tipos";
import { bolhasDaTranscricao, type EstadoChat, INICIAL, reduzir } from "./estado";

const RESPOSTA: RespostaFinal = {
  texto: "Pastilha gasta. Rode com cuidado.",
  tipo: "diagnostico",
  origem: "agente",
  nivel_risco: "rode_com_cuidado",
  alerta: null,
};

function rodar(...acoes: Parameters<typeof reduzir>[1][]): EstadoChat {
  return acoes.reduce(reduzir, INICIAL);
}

describe("reduzir", () => {
  it("mensagem nova: bolha do usuário, ocupado e já pensando", () => {
    const estado = rodar({ tipo: "enviar", texto: "chiado" });

    expect(estado.bolhas).toEqual([{ id: "nova-0", autor: "usuario", texto: "chiado" }]);
    expect(estado).toMatchObject({ ocupado: true, etapa: "pensando" });
  });

  it("conversa inteira: alerta, etapa, pergunta, resposta e fim", () => {
    const estado = rodar(
      { tipo: "enviar", texto: "fumaça" },
      { tipo: "conversa_criada", conversa: "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b" },
      { tipo: "evento", evento: { tipo: "alerta", dados: { texto: "Pare!" } } },
      { tipo: "evento", evento: { tipo: "etapa", dados: { etapa: "diagnosticando" } } },
      {
        tipo: "evento",
        evento: { tipo: "pergunta", dados: { tipo: "pergunta", pergunta: "Onde?", opcoes: ["Capô"] } },
      },
    );

    expect(estado.conversa).toBe("3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b");
    expect(estado.etapa).toBeNull();
    expect(estado.pergunta?.opcoes).toEqual(["Capô"]);
    expect(estado.bolhas.map((b) => b.autor)).toEqual(["usuario", "alerta", "graxa"]);

    const fim = rodar(
      { tipo: "enviar", texto: "x" },
      { tipo: "evento", evento: { tipo: "resposta", dados: RESPOSTA } },
      { tipo: "fim" },
    );

    expect(fim.bolhas.at(-1)).toMatchObject({ autor: "graxa", risco: "rode_com_cuidado" });
    expect(fim).toMatchObject({ ocupado: false, etapa: null, pergunta: null });
  });

  it("responder tira as opções da tela", () => {
    const estado = rodar(
      {
        tipo: "evento",
        evento: { tipo: "pergunta", dados: { tipo: "pergunta", pergunta: "Onde?", opcoes: ["A"] } },
      },
      { tipo: "enviar", texto: "A" },
    );

    expect(estado.pergunta).toBeNull();
  });

  it("erro do agente e falha de rede viram bolhas de erro", () => {
    const estado = rodar(
      { tipo: "evento", evento: { tipo: "erro", dados: { mensagem: "Deu ruim" } } },
      { tipo: "falha", mensagem: "Sem internet" },
    );

    expect(estado.bolhas.map((b) => [b.autor, b.texto])).toEqual([
      ["erro", "Deu ruim"],
      ["erro", "Sem internet"],
    ]);
  });

  it("abrir conversa: carrega e depois mostra a transcrição", () => {
    const transcricao: Transcricao = {
      mensagens: [{ autor: "usuario", texto: "oi" }],
      pergunta_pendente: null,
      ultima_resposta: null,
    };
    const carregando = rodar({ tipo: "carregando", conversa: "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b" });

    expect(carregando).toMatchObject({ conversa: "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b", carregando: true, bolhas: [] });
    expect(reduzir(carregando, { tipo: "aberta", conversa: "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b", transcricao }).bolhas).toHaveLength(1);
  });

  it("transcrição que chega atrasada de outra conversa é ignorada", () => {
    const transcricao: Transcricao = { mensagens: [], pergunta_pendente: null, ultima_resposta: null };
    const estado = rodar({ tipo: "carregando", conversa: "9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d" });

    expect(reduzir(estado, { tipo: "aberta", conversa: "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b", transcricao })).toBe(estado);
  });

  it("nova conversa zera tudo", () => {
    expect(rodar({ tipo: "enviar", texto: "x" }, { tipo: "nova" })).toEqual(INICIAL);
  });
});

describe("bolhasDaTranscricao", () => {
  it("a última resposta ganha o selo e a pergunta pendente aparece no fim", () => {
    const bolhas = bolhasDaTranscricao("3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b", {
      mensagens: [
        { autor: "usuario", texto: "chiado" },
        { autor: "graxa", texto: RESPOSTA.texto },
        { autor: "usuario", texto: "e agora outro barulho" },
      ],
      pergunta_pendente: { tipo: "pergunta", pergunta: "Desde quando?", opcoes: [] },
      ultima_resposta: RESPOSTA,
    });

    expect(bolhas.map((b) => [b.autor, b.risco])).toEqual([
      ["usuario", undefined],
      ["graxa", "rode_com_cuidado"],
      ["usuario", undefined],
      ["graxa", undefined],
    ]);
    expect(bolhas.at(-1)?.texto).toBe("Desde quando?");
  });

  it("sem resposta final que bata, nenhuma bolha ganha selo", () => {
    const bolhas = bolhasDaTranscricao("3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b", {
      mensagens: [{ autor: "graxa", texto: "Oi!" }],
      pergunta_pendente: null,
      ultima_resposta: RESPOSTA,
    });

    expect(bolhas[0]?.risco).toBeUndefined();
  });
});
