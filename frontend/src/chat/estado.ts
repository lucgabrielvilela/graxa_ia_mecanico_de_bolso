import type { Etapa, EventoChat, NivelRisco, Pergunta, Transcricao } from "../api/tipos";

export interface Bolha {
  id: string;
  autor: "usuario" | "graxa" | "alerta" | "erro";
  texto: string;
  risco?: NivelRisco | null;
}

export interface EstadoChat {
  conversa: string | null;
  bolhas: Bolha[];
  pergunta: Pergunta | null;
  etapa: Etapa | null;
  ocupado: boolean;
  carregando: boolean;
  /** O expert parou (cota do Gemini ou limite do dia): a tela mostra o que ainda funciona. */
  semExpert: boolean;
}

/**
 * Eventos, falhas e o fim de uma resposta dizem de qual conversa são: se o usuário já
 * foi para outra, eles não entram na tela (a conversa certa recarrega do servidor).
 */
export type Acao =
  | { tipo: "nova" }
  | { tipo: "carregando"; conversa: string }
  | { tipo: "aberta"; conversa: string; transcricao: Transcricao; respondendo: boolean }
  | { tipo: "enviar"; texto: string }
  | { tipo: "conversa_criada"; conversa: string }
  | { tipo: "evento"; conversa: string; evento: EventoChat }
  | { tipo: "falha"; conversa: string | null; mensagem: string; limite?: boolean }
  | { tipo: "fim"; conversa: string | null };

export const INICIAL: EstadoChat = {
  conversa: null,
  bolhas: [],
  pergunta: null,
  etapa: null,
  ocupado: false,
  carregando: false,
  semExpert: false,
};

function comBolha(estado: EstadoChat, bolha: Omit<Bolha, "id">): Bolha[] {
  return [...estado.bolhas, { ...bolha, id: `${estado.conversa ?? "nova"}-${estado.bolhas.length}` }];
}

/** A conversa salva no servidor vira bolhas; a última resposta ganha o selo de risco. */
export function bolhasDaTranscricao(conversa: string, transcricao: Transcricao): Bolha[] {
  const ultima = transcricao.ultima_resposta;
  const bolhas: Bolha[] = transcricao.mensagens.map((m, i) => ({
    id: `${conversa}-${i}`,
    autor: m.autor,
    texto: m.texto,
  }));
  const fim = bolhas.findLastIndex((b) => b.autor === "graxa");
  const bolhaFinal = bolhas[fim];
  if (ultima && bolhaFinal?.texto === ultima.texto) bolhaFinal.risco = ultima.nivel_risco;
  if (transcricao.pergunta_pendente) {
    bolhas.push({
      id: `${conversa}-${bolhas.length}`,
      autor: "graxa",
      texto: transcricao.pergunta_pendente.pergunta,
    });
  }
  return bolhas;
}

function aoEvento(estado: EstadoChat, evento: EventoChat): EstadoChat {
  switch (evento.tipo) {
    case "alerta":
      return { ...estado, bolhas: comBolha(estado, { autor: "alerta", texto: evento.dados.texto }) };
    case "etapa":
      return { ...estado, etapa: evento.dados.etapa };
    case "pergunta":
      return {
        ...estado,
        etapa: null,
        pergunta: evento.dados,
        bolhas: comBolha(estado, { autor: "graxa", texto: evento.dados.pergunta }),
      };
    case "resposta":
      return {
        ...estado,
        etapa: null,
        pergunta: null,
        bolhas: comBolha(estado, {
          autor: "graxa",
          texto: evento.dados.texto,
          risco: evento.dados.nivel_risco,
        }),
        semExpert: evento.dados.origem === "erro",
      };
    case "erro":
      return { ...estado, etapa: null, bolhas: comBolha(estado, { autor: "erro", texto: evento.dados.mensagem }) };
  }
}

function daTela(estado: EstadoChat, acao: Acao): boolean {
  return !("conversa" in acao) || acao.conversa === estado.conversa;
}

export function reduzir(estado: EstadoChat, acao: Acao): EstadoChat {
  if (acao.tipo !== "carregando" && acao.tipo !== "conversa_criada" && !daTela(estado, acao)) {
    return estado; // de outra conversa: o usuário já saiu dela
  }
  switch (acao.tipo) {
    case "nova":
      return INICIAL;
    case "carregando":
      return { ...INICIAL, conversa: acao.conversa, carregando: true };
    case "aberta":
      return {
        ...estado,
        carregando: false,
        // Ainda respondendo lá atrás: continua esperando, e a resposta chega aqui
        ocupado: acao.respondendo,
        etapa: acao.respondendo ? "pensando" : null,
        bolhas: bolhasDaTranscricao(acao.conversa, acao.transcricao),
        pergunta: acao.transcricao.pergunta_pendente,
      };
    case "enviar":
      return {
        ...estado,
        ocupado: true,
        pergunta: null,
        etapa: "pensando",
        bolhas: comBolha(estado, { autor: "usuario", texto: acao.texto }),
      };
    case "conversa_criada":
      return { ...estado, conversa: acao.conversa };
    case "evento":
      return aoEvento(estado, acao.evento);
    case "falha":
      return {
        ...estado,
        carregando: false,
        etapa: null,
        bolhas: comBolha(estado, { autor: "erro", texto: acao.mensagem }),
        semExpert: acao.limite === true,
      };
    case "fim":
      return { ...estado, ocupado: false, etapa: null };
  }
}
