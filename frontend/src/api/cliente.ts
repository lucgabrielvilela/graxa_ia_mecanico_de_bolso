import { LeitorSSE } from "./sse";
import type {
  Carro,
  Diagnostico,
  EventoChat,
  Oferta,
  Oficina,
  Onde,
  ResultadoOficinas,
  ResultadoPrecos,
  ResumoConversa,
  Transcricao,
} from "./tipos";

export const CHAVE_TOKEN = "graxa.token";
/** O Render grátis leva cerca de 1 minuto para acordar; damos uma folga. */
export const LIMITE_ACORDAR_MS = 120_000;
export const FORA_DO_AR = "Não consegui falar com a oficina agora. Confere a internet e tenta de novo.";

const PADRAO_POR_STATUS: Record<number, string> = {
  404: "Essa conversa não existe mais.",
  409: "Ainda estou respondendo a mensagem anterior. Espera um pouquinho.",
  422: "Não entendi a mensagem. Tenta escrever de outro jeito.",
  429: "Chegou no limite de uso de hoje. Volta amanhã!",
};

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
// secrets.token_urlsafe(32) do backend: 43 caracteres de base64 para URL
const TOKEN = /^[\w-]{20,200}$/;
const RESPOSTA_ESTRANHA = "A oficina respondeu algo estranho. Tenta de novo.";

export class ErroApi extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ErroApi";
    this.status = status;
  }
}

/** Só um UUID entra na URL: nada de caminho ou parâmetro escondido no id. */
export function idSeguro(id: string): string {
  if (!UUID.test(id)) throw new ErroApi(0, RESPOSTA_ESTRANHA);
  return id;
}

export const AVISO_DE_PRECO =
  "Preços achados em lojas na internet, sem frete nem mão de obra. Peça orçamento em mais de um lugar.";

// Elemento do OpenStreetMap: é com ele que a tela monta o link do mapa
const ID_DO_MAPA = /^(node|way|relation)\/\d{1,15}$/;

function textoOuNulo(valor: unknown): string | null {
  return typeof valor === "string" && valor.trim() ? valor : null;
}

/** Só passa oficina com id do mapa e coordenada de verdade: o resto é descartado. */
function oficinaSegura(bruta: unknown): Oficina | null {
  if (typeof bruta !== "object" || bruta === null) return null;
  const o = bruta as Record<string, unknown>;
  const { id, nome, lat, lon } = o;
  if (typeof id !== "string" || !ID_DO_MAPA.test(id) || typeof nome !== "string") return null;
  if (typeof lat !== "number" || typeof lon !== "number") return null;
  if (Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
  return {
    id,
    nome,
    lat,
    lon,
    tipo: textoOuNulo(o.tipo) ?? "oficina",
    distancia: textoOuNulo(o.distancia) ?? "",
    endereco: textoOuNulo(o.endereco),
    telefone: textoOuNulo(o.telefone),
    horario: textoOuNulo(o.horario),
  };
}

/** Só passa oferta com link http(s) de verdade e preço que é número: o resto é descartado. */
function ofertaSegura(bruta: unknown): Oferta | null {
  if (typeof bruta !== "object" || bruta === null) return null;
  const { titulo, loja, url, preco } = bruta as Record<string, unknown>;
  if (typeof url !== "string" || typeof preco !== "number" || !Number.isFinite(preco) || preco <= 0) return null;
  let endereco: URL;
  try {
    endereco = new URL(url);
  } catch {
    return null;
  }
  if (!["http:", "https:"].includes(endereco.protocol)) return null;
  return {
    titulo: textoOuNulo(titulo) ?? "Sem título",
    loja: textoOuNulo(loja) ?? endereco.hostname,
    url: endereco.href,
    preco,
  };
}

function tokenSeguro(token: unknown): string {
  if (typeof token !== "string" || !TOKEN.test(token)) throw new ErroApi(0, RESPOSTA_ESTRANHA);
  return token;
}

export interface OpcoesCliente {
  base?: string;
  armazenamento?: Pick<Storage, "getItem" | "setItem" | "removeItem">;
  buscar?: typeof fetch;
  esperar?: (ms: number) => Promise<void>;
  agora?: () => number;
  /** Avisa a tela que o servidor está acordando (true) ou acordou (false). */
  aoAcordar?: (acordando: boolean) => void;
  /** A conta anterior sumiu (token inválido) e uma nova foi criada. */
  aoTrocarSessao?: () => void;
}

const esperarDeVerdade = (ms: number) =>
  new Promise<void>((resolve) => {
    setTimeout(resolve, ms);
  });

/** 502/503/504 sem JSON nosso: é o proxy do Render segurando enquanto o servidor sobe. */
function servidorDormindo(resposta: Response): boolean {
  const json = resposta.headers.get("content-type")?.includes("application/json") ?? false;
  return [502, 503, 504].includes(resposta.status) && !json;
}

async function erroDaResposta(resposta: Response): Promise<ErroApi> {
  let mensagem = PADRAO_POR_STATUS[resposta.status] ?? FORA_DO_AR;
  try {
    const corpo = (await resposta.json()) as { detail?: unknown };
    if (typeof corpo.detail === "string") mensagem = corpo.detail;
  } catch {
    // Sem corpo em JSON: fica a mensagem padrão
  }
  return new ErroApi(resposta.status, mensagem);
}

export class ClienteApi {
  private readonly base: string;
  private readonly armazenamento: NonNullable<OpcoesCliente["armazenamento"]>;
  private readonly buscar: typeof fetch;
  private readonly esperar: (ms: number) => Promise<void>;
  private readonly agora: () => number;
  private readonly aoAcordar: (acordando: boolean) => void;
  private readonly aoTrocarSessao: () => void;
  private acordando = false;
  private criandoSessao: Promise<string> | null = null;

  constructor(opcoes: OpcoesCliente = {}) {
    this.base = opcoes.base ?? "";
    this.armazenamento = opcoes.armazenamento ?? localStorage;
    this.buscar = opcoes.buscar ?? ((...args) => fetch(...args));
    this.esperar = opcoes.esperar ?? esperarDeVerdade;
    this.agora = opcoes.agora ?? Date.now;
    this.aoAcordar = opcoes.aoAcordar ?? (() => undefined);
    this.aoTrocarSessao = opcoes.aoTrocarSessao ?? (() => undefined);
  }

  // ------------------------------------------------------------ rotas

  async listarConversas(): Promise<ResumoConversa[]> {
    return this.json<ResumoConversa[]>("/api/conversas");
  }

  async criarConversa(): Promise<string> {
    const { id } = await this.json<{ id: string }>("/api/conversas", { method: "POST" });
    return idSeguro(id);
  }

  async verConversa(id: string): Promise<Transcricao> {
    return this.json<Transcricao>(`/api/conversas/${idSeguro(id)}`);
  }

  async carros(): Promise<Carro[]> {
    return this.json<Carro[]>("/api/carros");
  }

  async historico(): Promise<Diagnostico[]> {
    return this.json<Diagnostico[]>("/api/historico");
  }

  /** Oficinas perto da localização ou de um lugar digitado (OpenStreetMap). */
  async oficinas(onde: Onde): Promise<ResultadoOficinas> {
    const params =
      "lugar" in onde
        ? new URLSearchParams({ lugar: onde.lugar })
        : new URLSearchParams({ lat: String(onde.lat), lon: String(onde.lon) });
    const bruto = await this.json<{ lugar?: unknown; raio_m?: unknown; oficinas?: unknown }>(
      `/api/oficinas?${params.toString()}`,
    );
    const lista = Array.isArray(bruto.oficinas) ? bruto.oficinas : [];
    return {
      lugar: textoOuNulo(bruto.lugar),
      raio_m: typeof bruto.raio_m === "number" ? bruto.raio_m : 0,
      oficinas: lista.map(oficinaSegura).filter((o): o is Oficina => o !== null),
    };
  }

  /** Preço de peça ou serviço achado em lojas na internet (Tavily), com a fonte de cada um. */
  async precos(item: string, carro?: string): Promise<ResultadoPrecos> {
    const params = new URLSearchParams({ item });
    if (carro) params.set("carro", carro);
    const bruto = await this.json<{ consulta?: unknown; ofertas?: unknown; aviso?: unknown }>(
      `/api/precos?${params.toString()}`,
    );
    const lista = Array.isArray(bruto.ofertas) ? bruto.ofertas : [];
    const ofertas = lista.map(ofertaSegura).filter((o): o is Oferta => o !== null);
    // A faixa sai das ofertas que passaram, não do número que veio pronto
    const precos = ofertas.map((o) => o.preco);
    return {
      consulta: textoOuNulo(bruto.consulta) ?? item,
      minimo: precos.length ? Math.min(...precos) : null,
      maximo: precos.length ? Math.max(...precos) : null,
      ofertas,
      aviso: textoOuNulo(bruto.aviso) ?? AVISO_DE_PRECO,
    };
  }

  /** Começar do zero: apaga a conta e tudo dela no servidor, e esquece o token. */
  async apagarTudo(): Promise<void> {
    await this.autenticado("/api/sessao", { method: "DELETE" }, false);
    this.armazenamento.removeItem(CHAVE_TOKEN);
  }

  /** Manda a mensagem e entrega cada evento do agente assim que ele chega. */
  async mandarMensagem(
    conversa: string,
    texto: string,
    aoEvento: (evento: EventoChat) => void,
  ): Promise<void> {
    const resposta = await this.autenticado(
      `/api/conversas/${idSeguro(conversa)}/mensagens`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ texto }),
      },
    );
    if (!resposta.body) throw new ErroApi(0, FORA_DO_AR);
    const leitor = resposta.body.pipeThrough(new TextDecoderStream()).getReader();
    const sse = new LeitorSSE();
    for (;;) {
      const { done, value } = await leitor.read();
      if (done) break;
      sse.empurrar(value).forEach(aoEvento);
    }
  }

  // ------------------------------------------------------------ por baixo

  private async json<T>(caminho: string, init: RequestInit = {}): Promise<T> {
    const resposta = await this.autenticado(caminho, init);
    return (await resposta.json()) as T;
  }

  private async autenticado(caminho: string, init: RequestInit, renovar = true): Promise<Response> {
    const token = await this.token();
    const headers = new Headers(init.headers);
    headers.set("Authorization", `Bearer ${token}`);
    const resposta = await this.comPaciencia(caminho, { ...init, headers });
    if (resposta.status === 401 && renovar) {
      // A conta sumiu (limpeza do banco ou outro aparelho apagou): começa outra
      this.armazenamento.removeItem(CHAVE_TOKEN);
      this.aoTrocarSessao();
      return this.autenticado(caminho, init, false);
    }
    if (!resposta.ok) throw await erroDaResposta(resposta);
    return resposta;
  }

  private async token(): Promise<string> {
    const salvo = this.armazenamento.getItem(CHAVE_TOKEN);
    if (salvo) return salvo;
    // Várias chamadas juntas na abertura do app criam uma conta só
    this.criandoSessao ??= this.novaSessao().finally(() => {
      this.criandoSessao = null;
    });
    return this.criandoSessao;
  }

  private async novaSessao(): Promise<string> {
    const resposta = await this.comPaciencia("/api/sessao", { method: "POST" });
    if (!resposta.ok) throw await erroDaResposta(resposta);
    const corpo = (await resposta.json()) as { token?: unknown };
    const token = tokenSeguro(corpo.token);
    this.armazenamento.setItem(CHAVE_TOKEN, token);
    return token;
  }

  /** Tenta de novo enquanto o servidor acorda (Render e Neon dormem quando ninguém usa). */
  private async comPaciencia(caminho: string, init: RequestInit): Promise<Response> {
    const inicio = this.agora();
    for (let tentativa = 1; ; tentativa++) {
      try {
        const resposta = await this.buscar(`${this.base}${caminho}`, init);
        if (!servidorDormindo(resposta)) {
          this.marcarAcordando(false);
          return resposta;
        }
      } catch {
        // Sem conexão ou servidor subindo: tenta de novo
      }
      if (this.agora() - inicio >= LIMITE_ACORDAR_MS) {
        this.marcarAcordando(false);
        throw new ErroApi(0, FORA_DO_AR);
      }
      this.marcarAcordando(true);
      await this.esperar(Math.min(2_000 * tentativa, 8_000));
    }
  }

  private marcarAcordando(acordando: boolean): void {
    if (this.acordando === acordando) return;
    this.acordando = acordando;
    this.aoAcordar(acordando);
  }
}
