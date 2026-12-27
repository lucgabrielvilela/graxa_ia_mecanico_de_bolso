import { describe, expect, it, vi } from "vitest";

import { ArmazenamentoFalso, respostaJson, respostaSSE, servidorFalso } from "../testes.apoio";
import {
  AVISO_DE_CONFERENCIA,
  AVISO_DE_PRECO,
  CHAVE_TOKEN,
  ClienteApi,
  ErroApi,
  FORA_DO_AR,
  LIMITE_ACORDAR_MS,
} from "./cliente";
import type { EventoChat } from "./tipos";

function montar(rotas: Parameters<typeof servidorFalso>[0], token: string | null = "tk") {
  const servidor = servidorFalso(rotas);
  const armazenamento = new ArmazenamentoFalso();
  if (token) armazenamento.setItem(CHAVE_TOKEN, token);
  let relogio = 0;
  const aoAcordar = vi.fn();
  const aoTrocarSessao = vi.fn();
  const cliente = new ClienteApi({
    base: "https://api.teste",
    buscar: servidor.buscar,
    armazenamento,
    agora: () => relogio,
    esperar: (ms) => {
      relogio += ms;
      return Promise.resolve();
    },
    aoAcordar,
    aoTrocarSessao,
  });
  return { cliente, armazenamento, aoAcordar, aoTrocarSessao, ...servidor };
}

const cabecalho = (init: RequestInit) => new Headers(init.headers).get("Authorization");

describe("sessão anônima", () => {
  it("cria a conta na primeira chamada e guarda o token", async () => {
    const { cliente, armazenamento, chamadas } = montar(
      {
        "POST /api/sessao": () => respostaJson({ token: "token-novo-0123456789abcdef", usuario_id: "u1" }, 201),
        "GET /api/conversas": () => respostaJson([]),
      },
      null,
    );

    await cliente.listarConversas();

    expect(armazenamento.getItem(CHAVE_TOKEN)).toBe("token-novo-0123456789abcdef");
    expect(chamadas.map((c) => `${c.metodo} ${c.caminho}`)).toEqual(["POST /api/sessao", "GET /api/conversas"]);
    expect(cabecalho(chamadas[1]!.init)).toBe("Bearer token-novo-0123456789abcdef");
  });

  it("chamadas juntas na abertura criam uma conta só", async () => {
    const { cliente, chamadas } = montar(
      {
        "POST /api/sessao": () => respostaJson({ token: "token-novo-0123456789abcdef" }, 201),
        "GET /api/conversas": () => respostaJson([]),
        "GET /api/carros": () => respostaJson([]),
      },
      null,
    );

    await Promise.all([cliente.listarConversas(), cliente.carros()]);

    expect(chamadas.filter((c) => c.caminho === "/api/sessao")).toHaveLength(1);
  });

  it("token que não vale mais: cria outra conta e repete a chamada", async () => {
    let tentativas = 0;
    const { cliente, armazenamento, aoTrocarSessao } = montar(
      {
        "POST /api/sessao": () => respostaJson({ token: "token-novo-0123456789abcdef" }, 201),
        "GET /api/historico": (_, init) => {
          tentativas += 1;
          return cabecalho(init) === "Bearer velho"
            ? respostaJson({ detail: "Sessão inválida" }, 401)
            : respostaJson([]);
        },
      },
      "velho",
    );

    await expect(cliente.historico()).resolves.toEqual([]);
    expect(tentativas).toBe(2);
    expect(armazenamento.getItem(CHAVE_TOKEN)).toBe("token-novo-0123456789abcdef");
    expect(aoTrocarSessao).toHaveBeenCalledOnce();
  });

  it("falha ao criar a conta vira ErroApi com a mensagem do servidor", async () => {
    const { cliente } = montar(
      { "POST /api/sessao": () => respostaJson({ detail: "Muitas contas novas" }, 429) },
      null,
    );

    await expect(cliente.carros()).rejects.toEqual(new ErroApi(429, "Muitas contas novas"));
  });

  it("começar do zero apaga no servidor e esquece o token", async () => {
    const { cliente, armazenamento, chamadas } = montar({
      "DELETE /api/sessao": () => new Response(null, { status: 204 }),
    });

    await cliente.apagarTudo();

    expect(chamadas[0]?.metodo).toBe("DELETE");
    expect(armazenamento.getItem(CHAVE_TOKEN)).toBeNull();
  });
});

describe("servidor acordando", () => {
  it("tenta de novo enquanto o Render acorda e avisa a tela", async () => {
    let tentativa = 0;
    const { cliente, aoAcordar } = montar({
      "GET /api/carros": () => {
        tentativa += 1;
        if (tentativa === 1) throw new TypeError("Failed to fetch");
        if (tentativa === 2) return new Response("<html>acordando</html>", { status: 502 });
        return respostaJson([{ id: "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b" }]);
      },
    });

    await expect(cliente.carros()).resolves.toEqual([{ id: "3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b" }]);
    expect(tentativa).toBe(3);
    expect(aoAcordar.mock.calls).toEqual([[true], [false]]);
  });

  it("desiste depois do limite com mensagem amigável", async () => {
    const { cliente, aoAcordar } = montar({
      "GET /api/carros": () => new Response("", { status: 503 }),
    });

    await expect(cliente.carros()).rejects.toEqual(new ErroApi(0, FORA_DO_AR));
    expect(aoAcordar).toHaveBeenLastCalledWith(false);
  });

  it("503 com JSON é a nossa API respondendo: não fica tentando", async () => {
    const { cliente, chamadas } = montar({
      "GET /api/conversas/3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b": () => respostaJson({ detail: "Mecânico fora do ar" }, 503),
    });

    await expect(cliente.verConversa("3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b")).rejects.toEqual(new ErroApi(503, "Mecânico fora do ar"));
    expect(chamadas).toHaveLength(1);
  });

  it("o limite de espera é de dois minutos", () => {
    expect(LIMITE_ACORDAR_MS).toBe(120_000);
  });
});

describe("erros", () => {
  it.each([
    [404, "Essa conversa não existe mais."],
    [409, "Ainda estou respondendo a mensagem anterior. Espera um pouquinho."],
    [422, "Não entendi a mensagem. Tenta escrever de outro jeito."],
    [500, FORA_DO_AR],
  ])("status %i sem detalhe em texto usa a mensagem padrão", async (status, mensagem) => {
    const { cliente } = montar({
      "GET /api/conversas/9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d": () => respostaJson({ detail: [{ msg: "lista" }] }, status),
    });

    await expect(cliente.verConversa("9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d")).rejects.toEqual(new ErroApi(status, mensagem));
  });

  it("corpo que não é JSON também usa a mensagem padrão", async () => {
    const { cliente } = montar({
      "POST /api/conversas": () => new Response("quebrou", { status: 429 }),
    });

    await expect(cliente.criarConversa()).rejects.toMatchObject({ status: 429 });
  });
});

describe("mensagens", () => {
  it("cria conversa e entrega os eventos do streaming na ordem, mesmo cortados", async () => {
    const eventos: EventoChat[] = [
      { tipo: "alerta", dados: { texto: "Pare o carro" } },
      { tipo: "etapa", dados: { etapa: "pensando" } },
      { tipo: "pergunta", dados: { tipo: "pergunta", pergunta: "Onde?", opcoes: ["Frente"] } },
    ];
    const { cliente, chamadas } = montar({
      "POST /api/conversas": () => respostaJson({ id: "9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d" }, 201),
      "POST /api/conversas/9a8b7c6d-5e4f-4a3b-8c2d-1e0f9a8b7c6d/mensagens": () => respostaSSE(eventos, 7),
    });
    const recebidos: EventoChat[] = [];

    const conversa = await cliente.criarConversa();
    await cliente.mandarMensagem(conversa, "barulho", (e) => recebidos.push(e));

    expect(recebidos).toEqual(eventos);
    expect(JSON.parse(chamadas[1]!.init.body as string)).toEqual({ texto: "barulho" });
  });

  it("resposta sem corpo vira erro amigável", async () => {
    const { cliente } = montar({
      "POST /api/conversas/3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b/mensagens": () => new Response(null, { status: 200 }),
    });

    await expect(cliente.mandarMensagem("3f2b8c1e-5d4a-4e6f-9a7b-1c2d3e4f5a6b", "oi", vi.fn())).rejects.toEqual(new ErroApi(0, FORA_DO_AR));
  });
});

describe("padrões", () => {
  it("sem opções usa o fetch e o localStorage do navegador", async () => {
    localStorage.setItem(CHAVE_TOKEN, "do-navegador");
    const original = globalThis.fetch;
    const falso = vi.fn<typeof fetch>(() => Promise.resolve(respostaJson([])));
    globalThis.fetch = falso;
    try {
      await new ClienteApi().carros();
    } finally {
      globalThis.fetch = original;
    }

    const [url, init] = falso.mock.calls[0]!;
    expect(url).toBe("/api/carros");
    expect(cabecalho(init!)).toBe("Bearer do-navegador");
  });

  it("espera de verdade entre as tentativas", async () => {
    vi.useFakeTimers();
    let tentativa = 0;
    const cliente = new ClienteApi({
      armazenamento: new ArmazenamentoFalso(),
      buscar: () => {
        tentativa += 1;
        return Promise.resolve(
          tentativa === 1
            ? new Response("", { status: 502 })
            : respostaJson(tentativa === 2 ? { token: "token-t-0123456789abcdefgh" } : []),
        );
      },
    });

    const promessa = cliente.carros();
    await vi.advanceTimersByTimeAsync(2_000);

    await expect(promessa).resolves.toEqual([]);
    vi.useRealTimers();
  });
});

describe("o que vem do servidor é conferido antes de usar", () => {
  it.each(["../../admin", "c1?x=1", ""])("id de conversa estranho (%j) não entra na URL", async (id) => {
    const { cliente, chamadas } = montar({ "POST /api/conversas": () => respostaJson({ id }, 201) });

    await expect(cliente.criarConversa()).rejects.toMatchObject({ status: 0 });
    await expect(cliente.verConversa(id)).rejects.toMatchObject({ status: 0 });
    await expect(cliente.mandarMensagem(id, "oi", vi.fn())).rejects.toMatchObject({ status: 0 });
    expect(chamadas).toHaveLength(1);
  });

  it.each([["curto"], [123], ["com espaço no meio 1234567890"]])("token estranho (%j) não é guardado", async (token) => {
    const { cliente, armazenamento } = montar(
      { "POST /api/sessao": () => respostaJson({ token }, 201) },
      null,
    );

    await expect(cliente.carros()).rejects.toMatchObject({ status: 0 });
    expect(armazenamento.getItem(CHAVE_TOKEN)).toBeNull();
  });
});

describe("oficinas", () => {
  const BOA = {
    id: "node/123",
    nome: "Oficina do Zé",
    tipo: "oficina",
    lat: -8.89,
    lon: -36.49,
    distancia: "650 m",
    endereco: "Rua A 10",
    telefone: "87 3761-0000",
    horario: "Mo-Fr 08:00-18:00",
    link: "https://www.openstreetmap.org/node/123",
  };

  it("busca pelo lugar ou pela localização e manda o login", async () => {
    let url = "";
    const { cliente, chamadas } = montar({
      "GET /api/oficinas": (u) => {
        url = u;
        return respostaJson({ lugar: "Garanhuns", raio_m: 5000, oficinas: [BOA] });
      },
    });

    const resultado = await cliente.oficinas({ lugar: "Garanhuns, PE" });
    expect(new URL(url).searchParams.get("lugar")).toBe("Garanhuns, PE");
    await cliente.oficinas({ lat: -8.8906, lon: -36.4931 });
    expect(new URL(url).search).toBe("?lat=-8.8906&lon=-36.4931");

    expect(cabecalho(chamadas[0]!.init)).toBe("Bearer tk");
    expect(resultado).toEqual({
      lugar: "Garanhuns",
      raio_m: 5000,
      oficinas: [
        {
          id: "node/123",
          nome: "Oficina do Zé",
          tipo: "oficina",
          lat: -8.89,
          lon: -36.49,
          distancia: "650 m",
          endereco: "Rua A 10",
          telefone: "87 3761-0000",
          horario: "Mo-Fr 08:00-18:00",
        },
      ],
    });
  });

  it("descarta oficina com id ou coordenada estranha e preenche o que faltar", async () => {
    const ruins = [
      null,
      "texto",
      { ...BOA, id: "javascript:alert(1)" },
      { ...BOA, id: "node/1/../../x" },
      { ...BOA, nome: 7 },
      { ...BOA, lat: "1" },
      { ...BOA, lon: 999 },
      { ...BOA, lat: -91 },
    ];
    const enxuta = { id: "way/9", nome: "Sem nada", lat: 0, lon: 0, endereco: "  ", tipo: 3 };
    const { cliente } = montar({
      "GET /api/oficinas": () => respostaJson({ lugar: 5, oficinas: [...ruins, enxuta] }),
    });

    const resultado = await cliente.oficinas({ lugar: "x" });

    expect(resultado.lugar).toBeNull();
    expect(resultado.raio_m).toBe(0);
    expect(resultado.oficinas).toEqual([
      {
        id: "way/9",
        nome: "Sem nada",
        lat: 0,
        lon: 0,
        tipo: "oficina",
        distancia: "",
        endereco: null,
        telefone: null,
        horario: null,
      },
    ]);
  });

  it("resposta sem lista vira lista vazia, e erro do servidor vira ErroApi", async () => {
    const respostas = [respostaJson({}), respostaJson({ detail: "Não achei esse lugar no mapa." }, 404)];
    const { cliente } = montar({ "GET /api/oficinas": () => respostas.shift()! });

    expect((await cliente.oficinas({ lugar: "x" })).oficinas).toEqual([]);
    await expect(cliente.oficinas({ lugar: "y" })).rejects.toThrow("Não achei esse lugar no mapa.");
  });
});

describe("preços", () => {
  it("manda a peça e o carro, e a faixa sai só das ofertas que passaram", async () => {
    let url = "";
    const { cliente } = montar({
      "GET /api/precos": (u) => {
        url = u;
        return respostaJson({
          consulta: "preço pastilha Uno 2012",
          minimo: 1,
          maximo: 99999,
          aviso: "Preço de loja.",
          ofertas: [
            { titulo: "Pastilha Cobreq", loja: "maturo.com.br", url: "https://maturo.com.br/p/1", preco: 67.03 },
            { titulo: "Pastilha Fras-le", loja: "karhub.com.br", url: "https://karhub.com.br/p/2", preco: 103.63 },
            { titulo: "golpe", loja: "x", url: "javascript:alert(1)", preco: 1 },
            { titulo: "relativo", url: "/p/3", preco: 1 },
            { titulo: "texto", url: "https://a.com.br", preco: "50" },
            { titulo: "zero", url: "https://a.com.br", preco: 0 },
            { titulo: "infinito", url: "https://a.com.br", preco: Number.MAX_VALUE * 10 },
            null,
          ],
        });
      },
    });

    const resultado = await cliente.precos("pastilha de freio", "Uno 2012");

    expect(new URL(url).search).toBe("?item=pastilha+de+freio&carro=Uno+2012");
    expect(resultado).toEqual({
      consulta: "preço pastilha Uno 2012",
      minimo: 67.03,
      maximo: 103.63,
      aviso: "Preço de loja.",
      ofertas: [
        { titulo: "Pastilha Cobreq", loja: "maturo.com.br", url: "https://maturo.com.br/p/1", preco: 67.03 },
        { titulo: "Pastilha Fras-le", loja: "karhub.com.br", url: "https://karhub.com.br/p/2", preco: 103.63 },
      ],
    });
  });

  it("sem carro não manda o carro, e o que faltar ganha um padrão", async () => {
    let url = "";
    const { cliente } = montar({
      "GET /api/precos": (u) => {
        url = u;
        return respostaJson({ ofertas: [{ url: "https://www.loja.com.br/x", preco: 10 }] });
      },
    });

    const resultado = await cliente.precos("bateria");

    expect(new URL(url).search).toBe("?item=bateria");
    expect(resultado).toEqual({
      consulta: "bateria",
      minimo: 10,
      maximo: 10,
      aviso: AVISO_DE_PRECO,
      ofertas: [{ titulo: "Sem título", loja: "www.loja.com.br", url: "https://www.loja.com.br/x", preco: 10 }],
    });
  });

  it("sem lista não tem faixa", async () => {
    const { cliente } = montar({ "GET /api/precos": () => respostaJson({}) });

    expect(await cliente.precos("x")).toMatchObject({ minimo: null, maximo: null, ofertas: [] });
  });
});

describe("orçamento", () => {
  it("manda a foto crua com o tipo e limpa o que voltou da leitura", async () => {
    let enviado: RequestInit = {};
    const { cliente } = montar({
      "POST /api/orcamentos/leitura": (_u, init) => {
        enviado = init;
        return respostaJson({
          e_orcamento: true,
          itens: [
            { descricao: "Pastilha", tipo: "peca", quantidade: 1, valor_total: 189.9 },
            { descricao: "Sangria", tipo: "inventado", quantidade: 0, valor_total: 60 },
            { descricao: "", tipo: "peca", valor_total: 10 },
            { descricao: "Negativo", tipo: "peca", valor_total: -5 },
            "lixo",
          ],
          total: 249.9,
          oficina: "Serra Verde",
          cidade: "Garanhuns/PE",
          data: "2026-12-14",
        });
      },
    });
    const foto = new Blob(["jpeg"], { type: "image/jpeg" });

    const lido = await cliente.lerOrcamento(foto);

    expect(new Headers(enviado.headers).get("Content-Type")).toBe("image/jpeg");
    expect(enviado.body).toBe(foto);
    expect(lido).toEqual({
      itens: [
        { descricao: "Pastilha", tipo: "peca", quantidade: 1, valor_total: 189.9 },
        { descricao: "Sangria", tipo: "outro", quantidade: 1, valor_total: 60 },
      ],
      total: 249.9,
      oficina: "Serra Verde",
      cidade: "Garanhuns/PE",
      data: "2026-12-14",
    });
  });

  it("leitura sem nada e foto sem tipo", async () => {
    let tipo: string | null = "";
    const { cliente } = montar({
      "POST /api/orcamentos/leitura": (_u, init) => {
        tipo = new Headers(init.headers).get("Content-Type");
        return respostaJson({ total: "100" });
      },
    });

    const lido = await cliente.lerOrcamento(new Blob(["x"]));

    expect(tipo).toBe("image/jpeg");
    expect(lido).toEqual({ itens: [], total: null, oficina: null, cidade: null, data: null });
  });

  it("confere o orçamento e não confia em veredito sem referência", async () => {
    let corpo: unknown = null;
    const { cliente } = montar({
      "POST /api/orcamentos": (_u, init) => {
        corpo = JSON.parse(init.body as string);
        return respostaJson(
          {
            cidade: "Garanhuns/PE",
            acima: 99,
            aviso: "Não é laudo.",
            itens: [
              {
                descricao: "Pastilha",
                tipo: "peca",
                quantidade: 1,
                valor_total: 189.9,
                valor_unitario: 189.9,
                veredito: "acima",
                referencia: { fonte: "cidade", minimo: 100, maximo: 130, amostras: 5 },
              },
              {
                descricao: "Disco",
                tipo: "peca",
                quantidade: 2,
                valor_total: 330,
                veredito: "acima",
                referencia: { fonte: "outra", minimo: 1, maximo: 2 },
              },
              {
                descricao: "Mão de obra",
                tipo: "mao_de_obra",
                quantidade: 1,
                valor_total: 180,
                valor_unitario: 180,
                veredito: "sem_base",
                referencia: null,
              },
              { descricao: "Fluido", tipo: "peca", valor_total: 40, veredito: "dentro", referencia: { fonte: "internet", minimo: 30, maximo: 50 } },
              { lixo: true },
            ],
          },
          201,
        );
      },
    });
    const pedido = {
      cidade: "Garanhuns/PE",
      oficina: null,
      data: null,
      carro: "Uno 2012",
      itens: [{ descricao: "Pastilha", tipo: "peca" as const, quantidade: 1, valor_total: 189.9 }],
    };

    const conferencia = await cliente.conferirOrcamento(pedido);

    expect(corpo).toEqual(pedido);
    expect(conferencia.acima).toBe(1);
    expect(conferencia.aviso).toBe("Não é laudo.");
    expect(conferencia.itens.map((i) => [i.descricao, i.veredito, i.valor_unitario])).toEqual([
      ["Pastilha", "acima", 189.9],
      ["Disco", "sem_base", 165],
      ["Mão de obra", "sem_base", 180],
      ["Fluido", "dentro", 40],
    ]);
    expect(conferencia.itens[3]?.referencia).toEqual({ fonte: "internet", minimo: 30, maximo: 50, amostras: 0 });
  });

  it("conferência vazia ganha os padrões", async () => {
    const { cliente } = montar({ "POST /api/orcamentos": () => respostaJson({ itens: "x" }, 201) });

    const conferencia = await cliente.conferirOrcamento({ cidade: "Recife", oficina: null, data: null, carro: null, itens: [] });

    expect(conferencia).toEqual({ cidade: "Recife", itens: [], acima: 0, aviso: AVISO_DE_CONFERENCIA });
  });
});
