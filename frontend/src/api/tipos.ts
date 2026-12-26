/** O que a API do Graxa.ia devolve (espelha os modelos do backend). */

export type NivelRisco = "pode_rodar" | "rode_com_cuidado" | "pare_o_carro";

export type Etapa =
  | "pensando"
  | "diagnosticando"
  | "consultando_base"
  | "avaliando_risco"
  | "salvando_carro"
  | "buscando_oficinas"
  | "buscando_preco"
  | "revisando";

export interface RespostaFinal {
  texto: string;
  tipo: string;
  origem: "agente" | "segura" | "erro";
  nivel_risco: NivelRisco | null;
  alerta: string | null;
}

export interface Pergunta {
  tipo: "pergunta";
  pergunta: string;
  opcoes: string[];
}

export type EventoChat =
  | { tipo: "alerta"; dados: { texto: string } }
  | { tipo: "etapa"; dados: { etapa: Etapa } }
  | { tipo: "pergunta"; dados: Pergunta }
  | { tipo: "resposta"; dados: RespostaFinal }
  | { tipo: "erro"; dados: { mensagem: string } };

export interface ResumoConversa {
  id: string;
  titulo: string | null;
  criada_em: string;
  atualizada_em: string;
}

export interface MensagemSalva {
  autor: "usuario" | "graxa";
  texto: string;
}

export interface Transcricao {
  mensagens: MensagemSalva[];
  pergunta_pendente: Pergunta | null;
  ultima_resposta: RespostaFinal | null;
}

export interface Carro {
  id: string;
  marca: string;
  modelo: string;
  ano: number;
  km: number | null;
}

export interface Causa {
  nome: string;
  explicacao: string;
  confianca: string;
  o_que_o_mecanico_verifica: string;
}

export interface Diagnostico {
  id: string;
  carro_id: string;
  carro: string;
  sintoma: string;
  nivel_risco: NivelRisco;
  causas: Causa[];
  conversa_id: string | null;
  criado_em: string;
}

export interface Oficina {
  id: string;
  nome: string;
  tipo: string;
  lat: number;
  lon: number;
  distancia: string;
  endereco: string | null;
  telefone: string | null;
  horario: string | null;
}

export interface ResultadoOficinas {
  lugar: string | null;
  raio_m: number;
  oficinas: Oficina[];
}

/** Onde procurar: a localização do navegador ou um lugar digitado. */
export type Onde = { lat: number; lon: number } | { lugar: string };

/** Um preço achado numa loja da internet, com o link de onde veio. */
export interface Oferta {
  titulo: string;
  loja: string;
  url: string;
  preco: number;
}

export interface ResultadoPrecos {
  consulta: string;
  minimo: number | null;
  maximo: number | null;
  ofertas: Oferta[];
  aviso: string;
}
