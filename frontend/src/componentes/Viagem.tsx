import { useEffect, useRef } from "react";
import { flushSync } from "react-dom";

import { animar, criarRodas } from "../animar";
import { ARRANCADA, FREADA, quadro } from "../viagem";
import { Cena } from "./Cena";

/** Passou disso no relógio, o aparelho não dá conta: vai direto pro chat. */
const LIMITE = 4000;

interface Props {
  /** Onde o carro estava parado no menu. */
  origem: DOMRect;
  /** Troca o menu pelo chat, no meio do caminho. */
  aoTrocar: () => void;
  aoChegar: () => void;
}

const RISCOS = [0, 1, 2, 3, 4, 5];
const FUMACA = [0, 1, 2, 3, 4];

/** O carro por cima das páginas, do menu até a vaga dele no chat. */
export function Viagem({ origem, aoTrocar, aoChegar }: Readonly<Props>) {
  const camada = useRef<HTMLDivElement>(null);
  // O efeito roda uma vez só: as funções novas de cada renderização entram por aqui
  const acoes = useRef({ aoTrocar, aoChegar });
  useEffect(() => {
    acoes.current = { aoTrocar, aoChegar };
  });

  useEffect(() => {
    const app = camada.current?.closest<HTMLElement>(".app");
    const carro = camada.current?.querySelector<HTMLElement>(".viagem-carro");
    if (!app || !carro) return;
    const largura = globalThis.innerWidth;
    let destino: DOMRect | null = null;
    let ms = 0;
    let percurso = 0;
    const girar = criarRodas(carro);

    const desenhar = (dt: number) => {
      const q = quadro(ms);
      const alvo = destino ?? origem;
      const c = destino ? q.chegada : 0;
      const entre = (a: number, b: number) => a + (b - a) * c;
      const x = entre(origem.x + origem.width / 2, alvo.x + alvo.width / 2) + q.carro * largura;
      // Ele vem um pouco na direção de quem olha: desce e cresce enquanto avança
      const y = entre(origem.y + origem.height / 2, alvo.y + alvo.height / 2) + q.carro * largura * 0.05;
      const tamanho = (entre(origem.width, alvo.width) / origem.width) * (1 + q.carro * 0.5);

      const andou = (q.percurso - percurso) * largura;
      percurso = q.percurso;
      const patinando = ms < ARRANCADA * 0.45 ? 0.016 * dt : 0;
      girar(andou, origem.width, dt, patinando);
      const velocidade = dt > 0 ? andou / dt : 0;

      app.style.setProperty("--pagina", `${q.pagina * largura}px`);
      app.style.setProperty("--some", String(Math.min(1, Math.abs(q.pagina) * 1.2)));
      carro.style.transform = `translate(${x - origem.width / 2}px, ${y - origem.height / 2}px) scale(${tamanho})`;
      carro.style.setProperty("--inclinacao", `${q.inclinacao}deg`);
      carro.style.setProperty("--farol", String(q.farol));
      camada.current?.style.setProperty("--chao", `${origem.bottom - origem.height * 0.2}px`);
      camada.current?.style.setProperty("--percurso", `${percurso * largura}px`);
      camada.current?.style.setProperty("--rapidez", String(Math.min(1, velocidade / 2.2)));
    };

    const passo = (dt: number, estourou: boolean): boolean => {
      ms += dt;
      if ((ms >= ARRANCADA || estourou) && !destino) {
        // A página nova nasce no lugar certo só pra medir a vaga; depois começa lá na direita
        ms = ARRANCADA;
        app.style.setProperty("--pagina", "0px");
        flushSync(() => {
          acoes.current.aoTrocar();
        });
        destino = app.querySelector(".inicio .cena")?.getBoundingClientRect() ?? null;
      }
      const vagaSumiu = destino !== null && !app.querySelector(".inicio .cena");
      if ((ms >= ARRANCADA && !destino) || vagaSumiu || estourou || ms >= ARRANCADA + FREADA) {
        acoes.current.aoChegar();
        return false;
      }
      desenhar(dt);
      return true;
    };

    desenhar(0);
    const parar = animar(LIMITE, passo);
    return () => {
      parar();
      app.style.removeProperty("--pagina");
      app.style.removeProperty("--some");
    };
  }, [origem]);

  return (
    <div className="viagem" ref={camada} aria-hidden="true">
      <div className="viagem-riscos">
        {RISCOS.map((n) => (
          <span key={n} />
        ))}
      </div>
      <div className="viagem-carro" style={{ width: origem.width, height: origem.height }}>
        <div className="viagem-fumaca">
          {FUMACA.map((n) => (
            <span key={n} />
          ))}
        </div>
        <Cena />
      </div>
    </div>
  );
}
