/** Página do projeto, com o GIF da demo: pra quem chega quando a cota do dia acabou. */
export const DEMO_URL = "https://github.com/lucgabrielvilela/graxa_ia_mecanico_de_bolso#demo";

interface Props {
  onOficinas: () => void;
  onBusca: () => void;
}

/** O expert parou por hoje (cota grátis do Gemini): mostra o que continua funcionando. */
export function PlanoB({ onOficinas, onBusca }: Readonly<Props>) {
  return (
    <aside className="plano-b" aria-label="Enquanto o expert descansa">
      <p className="plano-b-titulo">Enquanto o expert descansa</p>
      <p className="plano-b-texto">
        O Graxa.ia roda no plano grátis e o expert volta amanhã. As outras ferramentas continuam funcionando:
      </p>
      <div className="plano-b-acoes">
        <button type="button" className="botao-secundario" onClick={onOficinas}>
          Oficinas perto
        </button>
        <button type="button" className="botao-secundario" onClick={onBusca}>
          Preço de peça
        </button>
        <a className="botao-secundario" href={DEMO_URL} target="_blank" rel="noopener noreferrer">
          Ver a demo gravada
        </a>
      </div>
    </aside>
  );
}
