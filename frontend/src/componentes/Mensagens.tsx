import { useEffect, useRef } from "react";

import type { Etapa, Pergunta } from "../api/tipos";
import type { Bolha } from "../chat/estado";
import { IconeAlerta } from "./Icones";
import { SeloRisco } from "./SeloRisco";
import { TextoFormatado } from "./TextoFormatado";

export const TEXTO_DA_ETAPA: Record<Etapa, string> = {
  pensando: "Pensando no que você contou",
  diagnosticando: "Investigando o problema",
  consultando_base: "Consultando a base de sintomas",
  avaliando_risco: "Avaliando o risco",
  salvando_carro: "Anotando o seu carro",
  buscando_oficinas: "Procurando oficinas no mapa",
  buscando_preco: "Procurando o preço na internet",
  revisando: "Conferindo a resposta antes de mandar",
};

function VerBolha({ bolha }: Readonly<{ bolha: Bolha }>) {
  switch (bolha.autor) {
    case "usuario":
      return <p className="bolha bolha-usuario">{bolha.texto}</p>;
    case "alerta":
      return (
        <div className="bolha bolha-alerta" role="alert">
          <IconeAlerta />
          <p>{bolha.texto}</p>
        </div>
      );
    case "erro":
      return <p className="bolha bolha-erro">{bolha.texto}</p>;
    case "graxa":
      if (!bolha.risco) {
        return (
          <div className="bolha bolha-graxa">
            <TextoFormatado texto={bolha.texto} />
          </div>
        );
      }
      return (
        <article className={`bolha bolha-graxa resposta risco-${bolha.risco}`}>
          <SeloRisco nivel={bolha.risco} />
          <TextoFormatado texto={bolha.texto} />
        </article>
      );
  }
}

interface Props {
  bolhas: Bolha[];
  etapa: Etapa | null;
  pergunta: Pergunta | null;
  ocupado: boolean;
  onResponder: (opcao: string) => void;
}

export function Mensagens({ bolhas, etapa, pergunta, ocupado, onResponder }: Readonly<Props>) {
  const fim = useRef<HTMLDivElement>(null);
  const opcoes = !ocupado && pergunta ? pergunta.opcoes : [];

  useEffect(() => {
    fim.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [bolhas.length, etapa, opcoes.length]);

  return (
    <div className="mensagens" role="log" aria-live="polite" aria-label="Conversa">
      {bolhas.map((bolha) => (
        <VerBolha key={bolha.id} bolha={bolha} />
      ))}
      {opcoes.length > 0 && (
        <fieldset className="opcoes">
          <legend className="so-leitor">Escolha uma resposta</legend>
          {opcoes.map((opcao) => (
            <button key={opcao} type="button" className="opcao" onClick={() => { onResponder(opcao); }}>
              {opcao}
            </button>
          ))}
        </fieldset>
      )}
      {etapa && (
        <div className="pensando" role="status">
          <span>{TEXTO_DA_ETAPA[etapa]}</span>
        </div>
      )}
      <div ref={fim} />
    </div>
  );
}
