import { useEffect, useState } from "react";

import { type ClienteApi, ErroApi, FORA_DO_AR } from "../api/cliente";
import type { Carro, Diagnostico } from "../api/tipos";
import { quando } from "../tempo";
import { Janela } from "./Janela";
import { SeloRisco } from "./SeloRisco";

interface Props {
  cliente: ClienteApi;
  onFechar: () => void;
  onAbrirConversa: (id: string) => void;
}

type Dados = { carros: Carro[]; diagnosticos: Diagnostico[] } | { erro: string } | null;

function descreverCarro(carro: Carro): string {
  const km = carro.km === null ? "" : ` · ${carro.km.toLocaleString("pt-BR")} km`;
  return `${carro.marca} ${carro.modelo} ${carro.ano}${km}`;
}

export function Historico({ cliente, onFechar, onAbrirConversa }: Readonly<Props>) {
  const [dados, setDados] = useState<Dados>(null);

  useEffect(() => {
    let vivo = true;
    Promise.all([cliente.carros(), cliente.historico()])
      .then(([carros, diagnosticos]) => {
        if (vivo) setDados({ carros, diagnosticos });
      })
      .catch((erro: unknown) => {
        if (vivo) setDados({ erro: erro instanceof ErroApi ? erro.message : FORA_DO_AR });
      });
    return () => {
      vivo = false;
    };
  }, [cliente]);

  return (
    <Janela titulo="Meus carros e histórico" onFechar={onFechar} className="janela-historico">
      {dados === null && <p className="janela-texto">Buscando na oficina…</p>}
      {dados && "erro" in dados && <p className="janela-texto">{dados.erro}</p>}
      {dados && "carros" in dados && (
        <>
          {dados.carros.length === 0 ? (
            <p className="janela-texto">
              Nenhum carro ainda. Fala o modelo e o ano na conversa que eu anoto.
            </p>
          ) : (
            <ul className="carros">
              {dados.carros.map((carro) => (
                <li key={carro.id} className="carro">
                  {descreverCarro(carro)}
                </li>
              ))}
            </ul>
          )}
          <h3 className="historico-titulo">Diagnósticos</h3>
          {dados.diagnosticos.length === 0 && (
            <p className="janela-texto">Os diagnósticos que eu fizer ficam guardados aqui.</p>
          )}
          <ol className="diagnosticos">
            {dados.diagnosticos.map((d) => (
              <li key={d.id} className={`diagnostico risco-${d.nivel_risco}`}>
                <div className="diagnostico-topo">
                  <SeloRisco nivel={d.nivel_risco} />
                  <span className="diagnostico-data">{quando(d.criado_em)}</span>
                </div>
                <p className="diagnostico-carro">{d.carro}</p>
                <p className="diagnostico-sintoma">{d.sintoma}</p>
                <ul className="diagnostico-causas">
                  {d.causas.map((causa) => (
                    <li key={causa.nome}>{causa.nome}</li>
                  ))}
                </ul>
                {d.conversa_id && (
                  <button
                    type="button"
                    className="link"
                    onClick={() => {
                      if (d.conversa_id) onAbrirConversa(d.conversa_id);
                    }}
                  >
                    Abrir a conversa
                  </button>
                )}
              </li>
            ))}
          </ol>
        </>
      )}
    </Janela>
  );
}
