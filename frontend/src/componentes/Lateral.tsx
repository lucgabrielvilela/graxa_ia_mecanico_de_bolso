import type { ResumoConversa } from "../api/tipos";
import { quando } from "../tempo";
import { IconeCasa, IconeChave, IconeFechar, IconeLixeira, IconeMais } from "./Icones";

interface Props {
  conversas: ResumoConversa[];
  atual: string | null;
  aberta: boolean;
  erro: string | null;
  onMenu: () => void;
  onNova: () => void;
  onAbrir: (id: string) => void;
  onHistorico: () => void;
  onZerar: () => void;
  onFechar: () => void;
}

export function Lateral(props: Readonly<Props>) {
  const { conversas, atual, aberta, erro, onMenu, onNova, onAbrir, onHistorico, onZerar, onFechar } = props;
  return (
    <>
      <button
        type="button"
        className={`veu ${aberta ? "visivel" : ""}`}
        aria-label="Fechar menu"
        tabIndex={aberta ? 0 : -1}
        onClick={onFechar}
      />
      <nav className={`lateral ${aberta ? "aberta" : ""}`} aria-label="Conversas">
        <div className="marca">
          <span className="marca-nome">
            Graxa<span className="marca-ponto">.ia</span>
          </span>
          <button type="button" className="botao-icone so-celular" aria-label="Fechar menu" onClick={onFechar}>
            <IconeFechar />
          </button>
        </div>

        <button type="button" className="nova-conversa" onClick={onNova}>
          <IconeMais />
          Nova conversa
        </button>

        <h2 className="lateral-titulo">Conversas</h2>
        {erro && <p className="lateral-vazio">{erro}</p>}
        {!erro && conversas.length === 0 && (
          <p className="lateral-vazio">As conversas aparecem aqui.</p>
        )}
        <ul className="lista-conversas">
          {conversas.map((conversa) => (
            <li key={conversa.id}>
              <button
                type="button"
                className={`conversa ${conversa.id === atual ? "atual" : ""}`}
                aria-current={conversa.id === atual ? "page" : undefined}
                onClick={() => { onAbrir(conversa.id); }}
              >
                <span className="conversa-titulo">{conversa.titulo ?? "Conversa nova"}</span>
                <span className="conversa-data">{quando(conversa.atualizada_em)}</span>
              </button>
            </li>
          ))}
        </ul>

        <div className="lateral-pe">
          <button type="button" className="acao-lateral" onClick={onMenu}>
            <IconeCasa />
            Menu inicial
          </button>
          <button type="button" className="acao-lateral" onClick={onHistorico}>
            <IconeChave />
            Meus carros e histórico
          </button>
          <button type="button" className="acao-lateral perigo" onClick={onZerar}>
            <IconeLixeira />
            Começar do zero
          </button>
        </div>
      </nav>
    </>
  );
}
