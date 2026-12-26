/** Um computador lento atrasa a animação em vez de pular pedaços dela... */
const MAIOR_PULO = 48;

/** Medidas da imagem do carro, pra roda girar o tanto que o chão anda. */
const RAIO_DA_RODA = 0.35 / 5.3;
const QUADROS = 12;
const PASSO = (2 * Math.PI) / 5 / QUADROS;

/** Quem prefere menos movimento (ou um navegador antigo) fica sem as animações do carro. */
export function podeViajar(): boolean {
  return typeof globalThis.matchMedia === "function" && !globalThis.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Chama `passo` a cada quadro até ele devolver false. ...mas só até `limite` ms de relógio:
 * daí `estourou` vem true, e quem anima termina na hora. Ninguém fica preso esperando o carro.
 */
export function animar(limite: number, passo: (dt: number, estourou: boolean) => boolean): () => void {
  const inicio = performance.now();
  let antes = inicio;
  let pedido = 0;
  const quadro = (agora: number) => {
    const dt = Math.min(MAIOR_PULO, Math.max(0, agora - antes));
    antes = agora;
    if (passo(dt, agora - inicio > limite)) pedido = requestAnimationFrame(quadro);
  };
  pedido = requestAnimationFrame(quadro);
  return () => {
    cancelAnimationFrame(pedido);
  };
}

/** Gira as rodas do carro conforme ele anda (em px), com um extra em radianos se patina. */
export function criarRodas(carro: HTMLElement) {
  let giro = 0;
  return (andou: number, largura: number, dt: number, patinando = 0) => {
    const virou = andou / (RAIO_DA_RODA * largura) + patinando;
    giro += virou;
    carro.style.setProperty("--quadro", `${((Math.floor(giro / PASSO) % QUADROS) / QUADROS) * 100}%`);
    carro.style.setProperty("--borrao", String(Math.min(1, Math.max(0, (virou * 16) / Math.max(dt, 1) - 0.12) * 3)));
  };
}
