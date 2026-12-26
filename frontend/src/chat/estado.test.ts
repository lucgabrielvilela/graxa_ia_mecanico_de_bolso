import { describe, expect, it } from "vitest";

import type { EventoChat, RespostaFinal, Transcricao } from "../api/tipos";
import { type Acao, bolhasDaTranscricao, type EstadoChat, INICIAL, reduzir } from "./estado";

const CONVERSA = "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b";
const OUTRA = "9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d";

const RESPOSTA: RespostaFinal = {
  texto: "Pastilha gasta. Rode com cuidado.",
  tipo: "diagnostico",
  origem: "agente",
  nivel_risco: "rode_com_cuidado",
  alerta: null,
};

const PERGUNTA: EventoChat = {
  tipo: "pergunta",
  dados: { tipo: "pergunta", pergunta: "Onde?", opcoes: ["Capô"] },
};

const VAZIA: Transcricao = { mensagens: [], pergunta_pendente: null, ultima_resposta: null };

const evento = (e: EventoChat, conversa = CONVERSA): Acao => ({ tipo: "evento", conversa, evento: e });

/** Roda as ações a partir da conversa CONVERSA aberta. */
function rodar(...acoes: Acao[]): EstadoChat {
  return acoes.reduce(reduzir, { ...INICIAL, conversa: CONVERSA });
}

describe("reduzir", () => {
  it("mensagem: bolha do usuário, ocupado e já pensando", () => {
    const estado = rodar({ tipo: "enviar", texto: "chiado" });

    expect(estado.bolhas).toEqual([{ id: `${CONVERSA}-0`, autor: "usuario", texto: "chiado" }]);
    expect(estado).toMatchObject({ ocupado: true, etapa: "pensando" });
  });

  it("conversa nova ganha o id quando é criada", () => {
    const estado = [{ tipo: "enviar", texto: "fumaça" } as const, { tipo: "conversa_criada", conversa: OUTRA } as const].reduce(
      reduzir,
      INICIAL,
    );

    expect(estado.conversa).toBe(OUTRA);
    expect(estado.bolhas[0]?.id).toBe("nova-0");
  });

  it("alerta, etapa, pergunta, resposta e fim", () => {
    const estado = rodar(
      { tipo: "enviar", texto: "fumaça" },
      evento({ tipo: "alerta", dados: { texto: "Pare!" } }),
      evento({ tipo: "etapa", dados: { etapa: "diagnosticando" } }),
      evento(PERGUNTA),
    );

    expect(estado.etapa).toBeNull();
    expect(estado.pergunta?.opcoes).toEqual(["Capô"]);
    expect(estado.bolhas.map((b) => b.autor)).toEqual(["usuario", "alerta", "graxa"]);

    const fim = rodar(
      { tipo: "enviar", texto: "x" },
      evento({ tipo: "resposta", dados: RESPOSTA }),
      { tipo: "fim", conversa: CONVERSA },
    );

    expect(fim.bolhas.at(-1)).toMatchObject({ autor: "graxa", risco: "rode_com_cuidado" });
    expect(fim).toMatchObject({ ocupado: false, etapa: null, pergunta: null });
  });

  it("o que chega de outra conversa não entra na tela", () => {
    const antes = rodar({ tipo: "enviar", texto: "oi" });

    for (const acao of [
      evento({ tipo: "resposta", dados: RESPOSTA }, OUTRA),
      evento({ tipo: "etapa", dados: { etapa: "revisando" } }, OUTRA),
      { tipo: "falha", conversa: OUTRA, mensagem: "x" } as const,
      { tipo: "fim", conversa: OUTRA } as const,
      { tipo: "aberta", conversa: OUTRA, transcricao: VAZIA, respondendo: false } as const,
    ]) {
      expect(reduzir(antes, acao)).toBe(antes);
    }
  });

  it("responder tira as opções da tela", () => {
    expect(rodar(evento(PERGUNTA), { tipo: "enviar", texto: "Capô" }).pergunta).toBeNull();
  });

  it("erro do agente e falha de rede viram bolhas de erro", () => {
    const estado = rodar(
      evento({ tipo: "erro", dados: { mensagem: "Deu ruim" } }),
      { tipo: "falha", conversa: CONVERSA, mensagem: "Sem internet" },
    );

    expect(estado.bolhas.map((b) => [b.autor, b.texto])).toEqual([
      ["erro", "Deu ruim"],
      ["erro", "Sem internet"],
    ]);
  });

  it("abrir conversa: carrega e depois mostra a transcrição", () => {
    const transcricao: Transcricao = { ...VAZIA, mensagens: [{ autor: "usuario", texto: "oi" }] };
    const carregando = reduzir(INICIAL, { tipo: "carregando", conversa: CONVERSA });

    expect(carregando).toMatchObject({ conversa: CONVERSA, carregando: true, bolhas: [] });
    const aberta = reduzir(carregando, { tipo: "aberta", conversa: CONVERSA, transcricao, respondendo: false });
    expect(aberta).toMatchObject({ carregando: false, ocupado: false, etapa: null });
    expect(aberta.bolhas).toHaveLength(1);
  });

  it("voltar pra uma conversa que ainda responde: continua esperando a resposta", () => {
    const carregando = reduzir(INICIAL, { tipo: "carregando", conversa: CONVERSA });

    const aberta = reduzir(carregando, { tipo: "aberta", conversa: CONVERSA, transcricao: VAZIA, respondendo: true });

    expect(aberta).toMatchObject({ ocupado: true, etapa: "pensando" });
    expect(reduzir(aberta, evento({ tipo: "resposta", dados: RESPOSTA })).bolhas).toHaveLength(1);
  });

  it("nova conversa zera tudo", () => {
    expect(rodar({ tipo: "enviar", texto: "x" }, { tipo: "nova" })).toEqual(INICIAL);
  });
});

describe("bolhasDaTranscricao", () => {
  it("a última resposta ganha o selo e a pergunta pendente aparece no fim", () => {
    const bolhas = bolhasDaTranscricao(CONVERSA, {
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
    const bolhas = bolhasDaTranscricao(CONVERSA, {
      mensagens: [{ autor: "graxa", texto: "Oi!" }],
      pergunta_pendente: null,
      ultima_resposta: RESPOSTA,
    });

    expect(bolhas[0]?.risco).toBeUndefined();
  });
});
