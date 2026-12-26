import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { ClienteApi, type OpcoesCliente } from "./api/cliente";
import type { Diagnostico, EventoChat, RespostaFinal } from "./api/tipos";
import { App } from "./App";
import { ArmazenamentoFalso, respostaJson, respostaSSE, servidorFalso, streamControlado } from "./testes.apoio";

const RESPOSTA: RespostaFinal = {
  texto: "O mais provável é a **pastilha gasta**.\n\n1. Pastilha\n2. Disco\n\nLeve a um mecânico.",
  tipo: "diagnostico",
  origem: "agente",
  nivel_risco: "rode_com_cuidado",
  alerta: null,
};

const PERGUNTA: EventoChat = {
  tipo: "pergunta",
  dados: { tipo: "pergunta", pergunta: "Desde quando?", opcoes: ["Hoje", "Faz tempo"] },
};

const CONVERSA = {
  id: "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b",
  titulo: "Chiado no freio",
  criada_em: new Date().toISOString(),
  atualizada_em: new Date().toISOString(),
};

const DIAGNOSTICO: Diagnostico = {
  id: "d1",
  carro_id: "k1",
  carro: "Fiat Uno 2012",
  sintoma: "chiado ao frear",
  nivel_risco: "rode_com_cuidado",
  causas: [{ nome: "Pastilha gasta", explicacao: "", confianca: "alta", o_que_o_mecanico_verifica: "" }],
  conversa_id: "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b",
  criado_em: new Date().toISOString(),
};

type Rotas = Parameters<typeof servidorFalso>[0];

function abrirApp(rotas: Rotas, opcoes: Partial<OpcoesCliente> = {}) {
  const servidor = servidorFalso({
    "POST /api/sessao": () => respostaJson({ token: "tk-de-teste-1234567890-abcdefghij" }, 201),
    "GET /api/conversas": () => respostaJson([]),
    ...rotas,
  });
  const usuario = userEvent.setup();
  render(
    <App
      criarCliente={(eventos) =>
        new ClienteApi({
          buscar: servidor.buscar,
          armazenamento: new ArmazenamentoFalso(),
          ...opcoes,
          ...eventos,
        })
      }
    />,
  );
  return { usuario, ...servidor };
}

describe("tela inicial", () => {
  it("abre com o carrinho, os exemplos e as conversas salvas", async () => {
    abrirApp({ "GET /api/conversas": () => respostaJson([CONVERSA]) });

    expect(screen.getByRole("heading", { name: "O que o carro tá fazendo?" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Carrinho andando" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /Chiado no freio/ })).toBeInTheDocument();
    expect(screen.getByText("hoje")).toBeInTheDocument();
  });

  it("sem conversas mostra o aviso na lateral", async () => {
    abrirApp({});

    expect(await screen.findByText("As conversas aparecem aqui.")).toBeInTheDocument();
  });

  it("erro ao listar conversas aparece na lateral", async () => {
    abrirApp({ "GET /api/conversas": () => respostaJson({ detail: "Limite de hoje" }, 429) });

    expect(await screen.findByText("Limite de hoje")).toBeInTheDocument();
  });
});

describe("conversa", () => {
  it("exemplo → pergunta com opções → resposta com o selo de risco", async () => {
    let mensagens = 0;
    const { usuario, chamadas } = abrirApp({
      "POST /api/conversas": () => respostaJson({ id: "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b" }, 201),
      "POST /api/conversas/3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b/mensagens": () => {
        mensagens += 1;
        return mensagens === 1
          ? respostaSSE([{ tipo: "etapa", dados: { etapa: "diagnosticando" } }, PERGUNTA])
          : respostaSSE([{ tipo: "resposta", dados: RESPOSTA }]);
      },
    });

    await usuario.click(screen.getByRole("button", { name: "Tá saindo um chiado quando eu freio" }));

    expect(await screen.findByText("Desde quando?")).toBeInTheDocument();
    expect(screen.getByText("Tá saindo um chiado quando eu freio")).toHaveClass("bolha-usuario");
    expect(screen.getByPlaceholderText("Responde do seu jeito ou escolhe uma opção")).toBeInTheDocument();

    await usuario.click(screen.getByRole("button", { name: "Faz tempo" }));

    const resposta = await screen.findByRole("article");
    expect(within(resposta).getByText("Rode com cuidado")).toBeInTheDocument();
    expect(within(resposta).getByText("pastilha gasta").tagName).toBe("STRONG");
    expect(screen.queryByRole("button", { name: "Hoje" })).not.toBeInTheDocument();
    // A lista de conversas é atualizada depois de cada mensagem (título novo)
    expect(chamadas.filter((c) => c.caminho === "/api/conversas" && c.metodo === "GET").length).toBeGreaterThan(1);
  });

  it("Enter manda, Shift+Enter quebra a linha", async () => {
    let corpo = "";
    const { usuario } = abrirApp({
      "POST /api/conversas": () => respostaJson({ id: "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b" }, 201),
      "POST /api/conversas/3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b/mensagens": (_, init) => {
        corpo = init.body as string;
        return respostaSSE([
          { tipo: "alerta", dados: { texto: "Fumaça: pare o carro." } },
          { tipo: "resposta", dados: { ...RESPOSTA, nivel_risco: "pare_o_carro" } },
        ]);
      },
    });
    const campo = screen.getByLabelText("Mensagem");

    await usuario.type(campo, "saiu fumaça{Shift>}{Enter}{/Shift}do capô");
    expect(screen.getByRole("button", { name: "Enviar" })).toBeEnabled();
    await usuario.keyboard("{Enter}");

    expect(await screen.findByRole("alert")).toHaveTextContent("Fumaça: pare o carro.");
    expect(screen.getByText("Pare o carro")).toBeInTheDocument();
    expect(JSON.parse(corpo)).toEqual({ texto: "saiu fumaça\ndo capô" });
    expect(campo).toHaveValue("");
  });

  it("o botão de enviar também manda", async () => {
    const { usuario, chamadas } = abrirApp({
      "POST /api/conversas": () => respostaJson({ id: "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b" }, 201),
      "POST /api/conversas/3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b/mensagens": () => respostaSSE([{ tipo: "resposta", dados: RESPOSTA }]),
    });

    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled();
    await usuario.type(screen.getByLabelText("Mensagem"), "barulho na roda");
    await usuario.click(screen.getByRole("button", { name: "Enviar" }));

    expect(await screen.findByRole("article")).toBeInTheDocument();
    expect(chamadas.some((c) => c.caminho === "/api/conversas/3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b/mensagens")).toBe(true);
  });

  it("limite de uso vira uma bolha de erro com a mensagem do servidor", async () => {
    const { usuario } = abrirApp({
      "POST /api/conversas": () => respostaJson({ id: "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b" }, 201),
      "POST /api/conversas/3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b/mensagens": () => respostaJson({ detail: "Volta amanhã!" }, 429),
    });

    await usuario.type(screen.getByLabelText("Mensagem"), "oi{Enter}");

    expect(await screen.findByText("Volta amanhã!")).toHaveClass("bolha-erro");
  });

  it("erro inesperado de rede vira o aviso padrão", async () => {
    // Relógio falso: as novas tentativas estouram o limite sem esperar de verdade
    let relogio = 0;
    const { usuario } = abrirApp(
      {
        "POST /api/conversas": () => {
          throw new Error("explodiu");
        },
      },
      {
        agora: () => relogio,
        esperar: (ms) => {
          relogio += ms;
          return Promise.resolve();
        },
      },
    );

    await usuario.type(screen.getByLabelText("Mensagem"), "oi{Enter}");

    expect(await screen.findByText(/Não consegui falar com a oficina/)).toHaveClass("bolha-erro");
  });

  it("abre uma conversa salva e volta para uma nova", async () => {
    const { usuario } = abrirApp({
      "GET /api/conversas": () => respostaJson([CONVERSA]),
      "GET /api/conversas/3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b": () =>
        respostaJson({
          mensagens: [
            { autor: "usuario", texto: "chiado" },
            { autor: "graxa", texto: RESPOSTA.texto },
          ],
          pergunta_pendente: null,
          ultima_resposta: RESPOSTA,
        }),
    });

    await usuario.click(await screen.findByRole("button", { name: /Chiado no freio/ }));

    expect(await screen.findByText("Rode com cuidado")).toBeInTheDocument();
    expect(screen.getByText("Chiado no freio", { selector: ".topo-titulo" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Chiado no freio/ })).toHaveAttribute("aria-current", "page");

    await usuario.click(within(screen.getByRole("navigation")).getByRole("button", { name: "Nova conversa" }));
    expect(screen.getByRole("heading", { name: "O que o carro tá fazendo?" })).toBeInTheDocument();
  });

  it("conversa que sumiu mostra o erro", async () => {
    const { usuario } = abrirApp({
      "GET /api/conversas": () => respostaJson([CONVERSA]),
      "GET /api/conversas/3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b": () => respostaJson({ detail: "Conversa não encontrada." }, 404),
    });

    await usuario.click(await screen.findByRole("button", { name: /Chiado no freio/ }));

    expect(await screen.findByText("Conversa não encontrada.")).toBeInTheDocument();
  });
});

describe("servidor dormindo", () => {
  it("mostra o aviso enquanto o servidor acorda e tira quando ele responde", async () => {
    let liberar: () => void = () => undefined;
    let tentativa = 0;
    abrirApp(
      {
        "GET /api/conversas": () => {
          tentativa += 1;
          return tentativa === 1 ? new Response("", { status: 502 }) : respostaJson([]);
        },
      },
      {
        esperar: () =>
          new Promise<void>((resolve) => {
            liberar = resolve;
          }),
      },
    );

    expect(await screen.findByText("Acordando a oficina…")).toBeInTheDocument();
    act(() => {
      liberar();
    });
    await waitFor(() => {
      expect(screen.queryByText("Acordando a oficina…")).not.toBeInTheDocument();
    });
  });
});

describe("histórico", () => {
  it("mostra carros e diagnósticos e abre a conversa do diagnóstico", async () => {
    const { usuario } = abrirApp({
      "GET /api/carros": () => respostaJson([{ id: "k1", marca: "Fiat", modelo: "Uno", ano: 2012, km: 98000 }]),
      "GET /api/historico": () => respostaJson([DIAGNOSTICO]),
      "GET /api/conversas/3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b": () =>
        respostaJson({ mensagens: [{ autor: "usuario", texto: "chiado ao frear" }], pergunta_pendente: null, ultima_resposta: null }),
    });

    await usuario.click(screen.getByRole("button", { name: "Meus carros e histórico" }));
    const janela = screen.getByRole("dialog", { name: "Meus carros e histórico" });

    expect(await within(janela).findByText(/Fiat Uno 2012 · 98.000 km/)).toBeInTheDocument();
    expect(within(janela).getByText("Pastilha gasta")).toBeInTheDocument();

    await usuario.click(within(janela).getByRole("button", { name: "Abrir a conversa" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(await screen.findByText("chiado ao frear")).toHaveClass("bolha-usuario");
  });

  it("vazio explica o que vai aparecer e fecha com Esc", async () => {
    const { usuario } = abrirApp({
      "GET /api/carros": () => respostaJson([]),
      "GET /api/historico": () => respostaJson([]),
    });

    await usuario.click(screen.getByRole("button", { name: "Meus carros e histórico" }));

    expect(await screen.findByText(/Nenhum carro ainda/)).toBeInTheDocument();
    expect(screen.getByText(/Os diagnósticos que eu fizer/)).toBeInTheDocument();
    await usuario.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("erro ao buscar o histórico aparece na janela", async () => {
    const { usuario } = abrirApp({
      "GET /api/carros": () => respostaJson({ detail: "Fora do ar" }, 500),
      "GET /api/historico": () => respostaJson([]),
    });

    await usuario.click(screen.getByRole("button", { name: "Meus carros e histórico" }));

    expect(await screen.findByText("Fora do ar")).toBeInTheDocument();
  });

  it("carro sem km mostra só marca, modelo e ano", async () => {
    const { usuario } = abrirApp({
      "GET /api/carros": () => respostaJson([{ id: "k1", marca: "VW", modelo: "Gol", ano: 2015, km: null }]),
      "GET /api/historico": () => respostaJson([{ ...DIAGNOSTICO, conversa_id: null }]),
    });

    await usuario.click(screen.getByRole("button", { name: "Meus carros e histórico" }));

    expect(await screen.findByText("VW Gol 2015")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Abrir a conversa" })).not.toBeInTheDocument();
  });
});

describe("começar do zero", () => {
  it("confirma, apaga no servidor e limpa a lateral", async () => {
    const { usuario, chamadas } = abrirApp({
      "GET /api/conversas": () => respostaJson([CONVERSA]),
      "DELETE /api/sessao": () => new Response(null, { status: 204 }),
    });
    await screen.findByRole("button", { name: /Chiado no freio/ });

    await usuario.click(screen.getByRole("button", { name: "Começar do zero" }));
    await usuario.click(screen.getByRole("button", { name: "Apagar tudo" }));

    await waitFor(() => {
      expect(screen.queryByRole("button", { name: /Chiado no freio/ })).not.toBeInTheDocument();
    });
    expect(chamadas.some((c) => c.metodo === "DELETE")).toBe(true);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("cancelar não apaga nada", async () => {
    const { usuario, chamadas } = abrirApp({});

    await usuario.click(screen.getByRole("button", { name: "Começar do zero" }));
    await usuario.click(screen.getByRole("button", { name: "Cancelar" }));

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(chamadas.some((c) => c.metodo === "DELETE")).toBe(false);
  });

  it("falha ao apagar avisa na lateral", async () => {
    const { usuario } = abrirApp({
      "DELETE /api/sessao": () => respostaJson({ detail: "Não deu pra apagar" }, 500),
    });

    await usuario.click(screen.getByRole("button", { name: "Começar do zero" }));
    await usuario.click(screen.getByRole("button", { name: "Apagar tudo" }));

    expect(await screen.findByText("Não deu pra apagar")).toBeInTheDocument();
  });
});

describe("celular", () => {
  it("abre e fecha o menu lateral", async () => {
    const { usuario } = abrirApp({});
    const lateral = screen.getByRole("navigation", { name: "Conversas" });

    await usuario.click(screen.getByRole("button", { name: "Abrir menu" }));
    expect(lateral).toHaveClass("aberta");

    await usuario.click(screen.getAllByRole("button", { name: "Fechar menu" })[1]!);
    expect(lateral).not.toHaveClass("aberta");
  });

  it("a sessão trocada recarrega as conversas", async () => {
    let chamadasConversas = 0;
    abrirApp(
      {
        "GET /api/conversas": (_, init) => {
          chamadasConversas += 1;
          const token = new Headers(init.headers).get("Authorization");
          return token === "Bearer tk-de-teste-1234567890-abcdefghij" && chamadasConversas === 1
            ? respostaJson({ detail: "Sessão inválida" }, 401)
            : respostaJson([]);
        },
      },
    );

    await waitFor(() => {
      expect(chamadasConversas).toBeGreaterThanOrEqual(3);
    });
  });
});

describe("várias conversas e o endereço", () => {
  const B = "9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d";
  const CONVERSA_B = { ...CONVERSA, id: B, titulo: "Luz do óleo" };
  const transcricaoB = {
    mensagens: [{ autor: "usuario", texto: "a luz do óleo acendeu" }],
    pergunta_pendente: null,
    ultima_resposta: null,
  };

  it("dá pra trocar de conversa enquanto outra responde, e a resposta não vaza", async () => {
    const stream = streamControlado();
    let respondida = false;
    const { usuario } = abrirApp({
      "GET /api/conversas": () => respostaJson([CONVERSA_B]),
      "POST /api/conversas": () => respostaJson({ id: CONVERSA.id }, 201),
      [`POST /api/conversas/${CONVERSA.id}/mensagens`]: () => stream.resposta,
      [`GET /api/conversas/${B}`]: () => respostaJson(transcricaoB),
      [`GET /api/conversas/${CONVERSA.id}`]: () =>
        respostaJson({
          mensagens: [
            { autor: "usuario", texto: "saiu fumaça" },
            ...(respondida ? [{ autor: "graxa", texto: RESPOSTA.texto }] : []),
          ],
          pergunta_pendente: null,
          ultima_resposta: respondida ? RESPOSTA : null,
        }),
    });

    await usuario.type(screen.getByLabelText("Mensagem"), "saiu fumaça{Enter}");
    act(() => {
      stream.soltar({ tipo: "alerta", dados: { texto: "Pare o carro agora." } });
    });
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await waitFor(() => {
      expect(globalThis.location.search).toBe(`?conversa=${CONVERSA.id}`);
    });

    // No meio da resposta, vai pra outra conversa: abre e dá pra escrever
    await usuario.click(await screen.findByRole("button", { name: /Luz do óleo/ }));
    expect(await screen.findByText("a luz do óleo acendeu")).toBeInTheDocument();
    expect(globalThis.location.search).toBe(`?conversa=${B}`);
    await usuario.type(screen.getByLabelText("Mensagem"), "oi");
    expect(screen.getByRole("button", { name: "Enviar" })).toBeEnabled();

    // A resposta da primeira chega, mas não aparece na conversa B
    respondida = true;
    act(() => {
      stream.soltar({ tipo: "resposta", dados: RESPOSTA });
      stream.fechar();
    });
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByRole("article")).not.toBeInTheDocument();

    // Voltar do navegador leva de novo pra primeira, já com a resposta
    act(() => {
      globalThis.history.back();
    });
    expect(await screen.findByRole("article")).toHaveTextContent("Rode com cuidado");
  });

  it("voltar pra conversa que ainda responde mostra o pensando e recebe a resposta", async () => {
    const stream = streamControlado();
    const { usuario } = abrirApp({
      "GET /api/conversas": () => respostaJson([CONVERSA, CONVERSA_B]),
      [`GET /api/conversas/${CONVERSA.id}`]: () =>
        respostaJson({ mensagens: [{ autor: "usuario", texto: "chiado" }], pergunta_pendente: null, ultima_resposta: null }),
      [`POST /api/conversas/${CONVERSA.id}/mensagens`]: () => stream.resposta,
      [`GET /api/conversas/${B}`]: () => respostaJson(transcricaoB),
    });

    await usuario.click(await screen.findByRole("button", { name: /Chiado no freio/ }));
    await screen.findByText("chiado");
    await usuario.type(screen.getByLabelText("Mensagem"), "faz tempo{Enter}");
    await usuario.click(screen.getByRole("button", { name: /Luz do óleo/ }));
    await screen.findByText("a luz do óleo acendeu");
    await usuario.click(screen.getByRole("button", { name: /Chiado no freio/ }));

    expect(await screen.findByText("Pensando no que você contou")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled();
    act(() => {
      stream.soltar({ tipo: "resposta", dados: RESPOSTA });
      stream.fechar();
    });
    expect(await screen.findByRole("article")).toBeInTheDocument();
  });

  it("recarregar a página com a conversa no endereço abre ela", async () => {
    globalThis.history.replaceState(null, "", `/?conversa=${B}`);
    abrirApp({ [`GET /api/conversas/${B}`]: () => respostaJson(transcricaoB) });

    expect(await screen.findByText("a luz do óleo acendeu")).toBeInTheDocument();
  });

  it("voltar até o começo leva pra conversa nova", async () => {
    const { usuario } = abrirApp({
      "GET /api/conversas": () => respostaJson([CONVERSA_B]),
      [`GET /api/conversas/${B}`]: () => respostaJson(transcricaoB),
    });

    await usuario.click(await screen.findByRole("button", { name: /Luz do óleo/ }));
    await screen.findByText("a luz do óleo acendeu");
    act(() => {
      globalThis.history.back();
    });

    expect(await screen.findByRole("heading", { name: "O que o carro tá fazendo?" })).toBeInTheDocument();
  });
});
