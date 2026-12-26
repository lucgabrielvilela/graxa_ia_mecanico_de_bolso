import { type ReactNode, useEffect, useId } from "react";

import { IconeFechar } from "./Icones";

interface Props {
  titulo: string;
  onFechar: () => void;
  children: ReactNode;
  className?: string;
}

/** Janela por cima da tela, com fundo de vidro. Esc ou clique fora fecham. */
export function Janela({ titulo, onFechar, children, className = "" }: Readonly<Props>) {
  const idTitulo = useId();

  useEffect(() => {
    const aoTeclar = (evento: KeyboardEvent) => {
      if (evento.key === "Escape") onFechar();
    };
    globalThis.addEventListener("keydown", aoTeclar);
    return () => {
      globalThis.removeEventListener("keydown", aoTeclar);
    };
  }, [onFechar]);

  return (
    <div className="janela-fundo">
      <button type="button" className="janela-veu" aria-label="Fechar" tabIndex={-1} onClick={onFechar} />
      <div className={`janela ${className}`} role="dialog" aria-modal="true" aria-labelledby={idTitulo}>
        <header className="janela-topo">
          <h2 id={idTitulo}>{titulo}</h2>
          <button type="button" className="botao-icone" aria-label="Fechar" onClick={onFechar}>
            <IconeFechar />
          </button>
        </header>
        {children}
      </div>
    </div>
  );
}
