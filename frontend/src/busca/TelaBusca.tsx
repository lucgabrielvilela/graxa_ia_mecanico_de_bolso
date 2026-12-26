import { type SyntheticEvent, useRef, useState } from "react";

import { type ClienteApi, ErroApi, FORA_DO_AR } from "../api/cliente";
import type { ResultadoPrecos } from "../api/tipos";
import { IconeBusca, IconeVoltar } from "../componentes/Icones";

/** Ideias pra quem não sabe por onde começar: um toque já busca. */
export const EXEMPLOS = ["Pastilha de freio dianteira", "Troca de óleo", "Bateria 60Ah", "Amortecedor dianteiro"] as const;

const FORMATO = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });

/** 98.45 -> "R$ 98,45" (com espaço comum, não o espaço duro do Intl). */
export function reais(valor: number): string {
  return FORMATO.format(valor).replace(/\s/u, " ");
}

type Situacao =
  | { tipo: "inicio" }
  | { tipo: "buscando" }
  | { tipo: "erro"; mensagem: string }
  | { tipo: "pronto"; resultado: ResultadoPrecos };

interface Props {
  cliente: Pick<ClienteApi, "precos">;
  onVoltar: () => void;
  onExpert: () => void;
}

function Resultado({ resultado, onExpert }: Readonly<{ resultado: ResultadoPrecos; onExpert: () => void }>) {
  const { minimo, maximo, ofertas } = resultado;
  if (minimo === null || maximo === null) {
    return (
      <p className="busca-aviso">
        Não achei preço confiável pra isso na internet. Tenta com outras palavras (por exemplo &quot;pastilha de freio
        dianteira&quot;) ou pede orçamento em mais de um lugar.
      </p>
    );
  }
  const lojas = ofertas.length === 1 ? "1 loja" : `${String(ofertas.length)} lojas`;
  return (
    <section className="busca-resultado" aria-label="Preços achados">
      <div className="busca-faixa">
        <p className="busca-faixa-rotulo">Faixa de preço · {lojas}</p>
        <p className="busca-faixa-valor">
          {minimo === maximo ? reais(minimo) : `${reais(minimo)} a ${reais(maximo)}`}
        </p>
      </div>
      <ul className="busca-ofertas" aria-label="De onde veio cada preço">
        {ofertas.map((oferta) => (
          <li key={oferta.url} className="busca-oferta">
            <span className="busca-oferta-preco">{reais(oferta.preco)}</span>
            <span className="busca-oferta-texto">
              <span className="busca-oferta-loja">{oferta.loja}</span>
              <span className="busca-oferta-titulo">{oferta.titulo}</span>
            </span>
            <a className="botao-secundario" href={oferta.url} target="_blank" rel="noopener noreferrer nofollow">
              Ver na loja
            </a>
          </li>
        ))}
      </ul>
      <p className="busca-aviso">{resultado.aviso}</p>
      <p className="busca-aviso">
        Recebeu um orçamento e achou caro?{" "}
        <button type="button" className="oficina-link" onClick={onExpert}>
          Pergunta pro expert
        </button>
      </p>
    </section>
  );
}

/** Busca de preço de peça e serviço (RF07): a faixa e de onde veio cada valor. */
export default function TelaBusca({ cliente, onVoltar, onExpert }: Readonly<Props>) {
  const [situacao, setSituacao] = useState<Situacao>({ tipo: "inicio" });
  const [item, setItem] = useState("");
  const [carro, setCarro] = useState("");
  // Só a última busca vale, mesmo se uma mais lenta responder depois
  const pedido = useRef(0);

  async function buscar(oQue: string) {
    const peca = oQue.trim();
    if (peca.length < 2) return;
    const meu = ++pedido.current;
    setSituacao({ tipo: "buscando" });
    try {
      const resultado = await cliente.precos(peca, carro.trim() || undefined);
      if (meu === pedido.current) setSituacao({ tipo: "pronto", resultado });
    } catch (erro) {
      const mensagem = erro instanceof ErroApi ? erro.message : FORA_DO_AR;
      if (meu === pedido.current) setSituacao({ tipo: "erro", mensagem });
    }
  }

  const enviar = (evento: SyntheticEvent) => {
    evento.preventDefault();
    void buscar(item);
  };

  return (
    <main className="tela-oficinas tela-busca">
      <header className="oficinas-topo">
        <button type="button" className="botao-icone" aria-label="Voltar ao menu" onClick={onVoltar}>
          <IconeVoltar />
        </button>
        <h1>Busca de preço</h1>
      </header>

      <form className="oficinas-busca busca-form" onSubmit={enviar} aria-label="O que procurar">
        <input
          aria-label="Peça ou serviço"
          placeholder="Peça ou serviço (ex.: pastilha de freio)"
          maxLength={100}
          value={item}
          onChange={(e) => {
            setItem(e.target.value);
          }}
        />
        <input
          aria-label="Carro (opcional)"
          placeholder="Carro e ano (opcional)"
          maxLength={80}
          value={carro}
          onChange={(e) => {
            setCarro(e.target.value);
          }}
        />
        <button type="submit" className="botao-localizar" disabled={item.trim().length < 2}>
          <IconeBusca />
          Buscar
        </button>
      </form>

      {situacao.tipo === "inicio" && (
        <div className="busca-inicio">
          <p className="busca-aviso">
            Procura o preço em lojas do Brasil na internet e mostra de onde veio cada valor. Serve pra ter uma noção
            antes de pedir orçamento.
          </p>
          <ul className="busca-exemplos" aria-label="Exemplos">
            {EXEMPLOS.map((exemplo) => (
              <li key={exemplo}>
                <button
                  type="button"
                  className="exemplo"
                  onClick={() => {
                    setItem(exemplo);
                    void buscar(exemplo);
                  }}
                >
                  {exemplo}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {situacao.tipo === "buscando" && (
        <p className="busca-aviso" role="status">
          Procurando o preço nas lojas…
        </p>
      )}
      {situacao.tipo === "erro" && (
        <p className="busca-aviso oficinas-erro" role="alert">
          {situacao.mensagem}
        </p>
      )}
      {situacao.tipo === "pronto" && <Resultado resultado={situacao.resultado} onExpert={onExpert} />}
    </main>
  );
}
