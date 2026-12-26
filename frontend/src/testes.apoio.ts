import type { EventoChat } from "./api/tipos";

/** Resposta em SSE como o backend manda, opcionalmente cortada em pedaços. */
export function respostaSSE(eventos: EventoChat[], tamanhoDoPedaco = 0): Response {
  const texto = eventos
    .map((e) => `event: ${e.tipo}\ndata: ${JSON.stringify({ dados: e.dados })}\n\n`)
    .join("");
  const pedacos =
    tamanhoDoPedaco > 0
      ? (texto.match(new RegExp(`[\\s\\S]{1,${tamanhoDoPedaco}}`, "g")) ?? [])
      : [texto];
  const corpo = new ReadableStream<Uint8Array>({
    start(controle) {
      const codificador = new TextEncoder();
      for (const pedaco of pedacos) controle.enqueue(codificador.encode(pedaco));
      controle.close();
    },
  });
  return new Response(corpo, { headers: { "content-type": "text/event-stream" } });
}

export function respostaJson(corpo: unknown, status = 200): Response {
  return new Response(JSON.stringify(corpo), {
    status,
    headers: { "content-type": "application/json" },
  });
}

export class ArmazenamentoFalso {
  readonly itens = new Map<string, string>();

  getItem(chave: string): string | null {
    return this.itens.get(chave) ?? null;
  }

  setItem(chave: string, valor: string): void {
    this.itens.set(chave, valor);
  }

  removeItem(chave: string): void {
    this.itens.delete(chave);
  }
}

type Rota = (url: string, init: RequestInit) => Response | Promise<Response>;

/** fetch falso que responde por "MÉTODO caminho" e guarda as chamadas. */
export function servidorFalso(rotas: Record<string, Rota>) {
  const chamadas: { metodo: string; caminho: string; init: RequestInit }[] = [];
  const buscar = async (entrada: RequestInfo | URL, init: RequestInit = {}) => {
    const url = entrada instanceof Request ? entrada.url : entrada.toString();
    const caminho = new URL(url, "http://teste").pathname;
    const metodo = init.method ?? "GET";
    chamadas.push({ metodo, caminho, init });
    const rota = rotas[`${metodo} ${caminho}`];
    if (!rota) return respostaJson({ detail: `sem rota ${metodo} ${caminho}` }, 500);
    return rota(url, init);
  };
  return { buscar: buscar satisfies typeof fetch, chamadas };
}

/** SSE que o teste solta aos poucos, pra simular o agente ainda respondendo. */
export function streamControlado() {
  let controle!: ReadableStreamDefaultController<Uint8Array>;
  const corpo = new ReadableStream<Uint8Array>({
    start(c) {
      controle = c;
    },
  });
  const codificador = new TextEncoder();
  return {
    resposta: new Response(corpo, { headers: { "content-type": "text/event-stream" } }),
    soltar(evento: EventoChat) {
      controle.enqueue(codificador.encode(`event: ${evento.tipo}\ndata: ${JSON.stringify({ dados: evento.dados })}\n\n`));
    },
    fechar() {
      controle.close();
    },
  };
}
