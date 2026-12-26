/**
 * A viagem do menu até o chat, em função do tempo: o carro arranca, a câmera vai junto,
 * a página passa e ele freia na página nova. Só contas; quem desenha é o componente Viagem.
 */

/** Quanto dura a arrancada (até trocar de página) e a freada, em ms. */
export const ARRANCADA = 1000;
export const FREADA = 1250;

/** Distância que cada página corre, em larguras de tela. Passa de 1 pra sair inteira. */
const PAGINA = 1.12;
/** Quanto o carro avança na tela, em larguras de tela, antes de a câmera alcançar. */
const AVANCO = 0.17;
/** Parte da arrancada em que o carro só senta e a roda patina. */
const PATINADA = 0.24;

export interface Quadro {
  /** Deslocamento da página que está na tela (menu antes da troca, chat depois). */
  pagina: number;
  /** Deslocamento do carro em relação ao lugar dele. */
  carro: number;
  /** Chão percorrido até aqui; só cresce. */
  percurso: number;
  /** Inclinação em graus: negativa levanta a frente (arrancando), positiva afunda (freando). */
  inclinacao: number;
  /** 0 = farol normal, 1 = farol alto. */
  farol: number;
  /** 0 = parado no lugar, 1 = o caminho todo até o lugar novo. */
  chegada: number;
}

const limitar = (x: number) => Math.min(1, Math.max(0, x));
const suave = (x: number) => {
  const t = limitar(x);
  return t * t * (3 - 2 * t);
};

export function quadro(ms: number): Quadro {
  if (ms < ARRANCADA) {
    const t = limitar(ms / ARRANCADA);
    const solto = limitar((t - PATINADA) / (1 - PATINADA));
    const pagina = -PAGINA * solto ** 2.5;
    const carro = AVANCO * solto ** 1.5;
    return {
      pagina,
      carro,
      percurso: carro - pagina,
      inclinacao: -1.3 * suave(t / 0.3) * (1 - 0.6 * suave((t - 0.55) / 0.45)),
      farol: suave(t / 0.2),
      chegada: 0,
    };
  }
  const t = limitar((ms - ARRANCADA) / FREADA);
  const falta = (1 - t) ** 3;
  const freando = suave(t / 0.25) * (1 - suave((t - 0.62) / 0.26));
  const volta = Math.sin(Math.PI * limitar((t - 0.8) / 0.2));
  return {
    pagina: PAGINA * falta,
    carro: AVANCO * falta,
    percurso: PAGINA + AVANCO + (PAGINA - AVANCO) * (1 - falta),
    inclinacao: -0.52 * (1 - suave(t / 0.2)) + 1.1 * freando - 0.3 * volta,
    farol: 1 - suave((t - 0.55) / 0.45),
    chegada: 1 - falta,
  };
}
