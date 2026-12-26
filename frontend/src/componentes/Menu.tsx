import type { ReactNode } from "react";

import { Cena } from "./Cena";
import { IconeBusca, IconeLivro, IconeMapa, IconeSeta } from "./Icones";

interface EmBreve {
  nome: string;
  descricao: string;
  icone: ReactNode;
}

/** O que ainda vem: aparece no menu, mas não abre nada. */
const EM_BREVE: EmBreve[] = [
  { nome: "Busca", descricao: "Preço de peça e serviço na internet", icone: <IconeBusca /> },
  { nome: "Manual do carro", descricao: "O que o manual do teu carro diz", icone: <IconeLivro /> },
  { nome: "Oficinas perto", descricao: "As mais próximas de ti, no mapa", icone: <IconeMapa /> },
];

/** A porta de entrada: o expert em destaque e o que ainda vem embaixo. */
export function Menu({ onMecanico }: Readonly<{ onMecanico: () => void }>) {
  return (
    <main className="menu">
      <p className="menu-marca">Graxa.ia</p>
      <div className="menu-centro">
        <Cena />
        <h1>O que o carro precisa hoje?</h1>

        <button type="button" className="partida" onClick={onMecanico}>
          <span className="partida-texto">
            <span className="partida-nome">Falar com o expert</span>
            <span className="partida-descricao">
              A IA que entende de carro: conta o sintoma e ela te ajuda a achar o problema.
            </span>
          </span>
          <span className="partida-seta">
            <IconeSeta />
          </span>
        </button>

        <ul className="cartoes" aria-label="Em breve">
          {EM_BREVE.map(({ nome, descricao, icone }) => (
            <li key={nome} className="cartao">
              {icone}
              <span className="cartao-nome">{nome}</span>
              <span className="cartao-descricao">{descricao}</span>
              <span className="cartao-selo">Em breve</span>
            </li>
          ))}
        </ul>
        <p className="rodape">O Graxa.ia orienta, mas quem bate o martelo é o mecânico.</p>
      </div>
    </main>
  );
}
