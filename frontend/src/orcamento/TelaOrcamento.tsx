import { type ChangeEvent, type SyntheticEvent, useRef, useState } from "react";

import { type ClienteApi, ErroApi, FORA_DO_AR } from "../api/cliente";
import type { Conferencia, ItemConferido, ItemOrcamento, OrcamentoLido, TipoItem, Veredito } from "../api/tipos";
import { reais } from "../busca/TelaBusca";
import { IconeCamera, IconeVoltar } from "../componentes/Icones";
import { reduzirFoto } from "./reduzir";

export const NAO_ABRIU = "Não consegui abrir essa foto. Tenta outra, em JPEG ou PNG.";

const TIPOS: { valor: TipoItem; nome: string }[] = [
  { valor: "peca", nome: "Peça" },
  { valor: "mao_de_obra", nome: "Mão de obra" },
  { valor: "outro", nome: "Outro" },
];

const VEREDITOS: Record<Veredito, string> = {
  acima: "Acima do normal",
  dentro: "Dentro do normal",
  abaixo: "Abaixo do normal",
  sem_base: "Sem base pra comparar",
};

/** Linha editável: o valor fica em texto enquanto a pessoa digita ("189,9"). */
interface Linha {
  id: number;
  descricao: string;
  tipo: TipoItem;
  quantidade: string;
  valor: string;
}

type Situacao =
  | { tipo: "inicio" }
  | { tipo: "lendo" }
  | { tipo: "conferir" }
  | { tipo: "comparando" }
  | { tipo: "pronto"; conferencia: Conferencia };

interface Props {
  cliente: Pick<ClienteApi, "lerOrcamento" | "conferirOrcamento">;
  onVoltar: () => void;
  onExpert: () => void;
  reduzir?: (foto: Blob) => Promise<Blob>;
}

/** "189,90", "1.234,5" ou "189.9" -> número; texto que não é valor -> NaN. */
export function numero(texto: string): number {
  const limpo = texto.trim().replace(/^R\$\s*/u, "");
  const normal = limpo.includes(",") ? limpo.replaceAll(".", "").replace(",", ".") : limpo;
  return /^\d+(\.\d+)?$/u.test(normal) ? Number(normal) : Number.NaN;
}

function emTexto(valor: number): string {
  return valor.toFixed(2).replace(".", ",");
}

let proximaLinha = 0;
function linha(item?: ItemOrcamento): Linha {
  proximaLinha += 1;
  return {
    id: proximaLinha,
    descricao: item?.descricao ?? "",
    tipo: item?.tipo ?? "peca",
    quantidade: String(item?.quantidade ?? 1).replace(".", ","),
    valor: item ? emTexto(item.valor_total) : "",
  };
}

function itemDaLinha(l: Linha): ItemOrcamento | null {
  const valor = numero(l.valor);
  const quantidade = numero(l.quantidade);
  if (l.descricao.trim().length < 2 || !(valor >= 0) || !(quantidade > 0)) return null;
  return { descricao: l.descricao.trim(), tipo: l.tipo, quantidade, valor_total: valor };
}

function Referencia({ item }: Readonly<{ item: ItemConferido }>) {
  const { referencia } = item;
  if (!referencia) return <span className="orc-ref">Ainda sem orçamentos parecidos pra comparar.</span>;
  const onde =
    referencia.fonte === "cidade"
      ? `na cidade (${String(referencia.amostras)} orçamentos)`
      : `em lojas da internet (${String(referencia.amostras)} lojas, sem mão de obra)`;
  return (
    <span className="orc-ref">
      Normal {onde}: {reais(referencia.minimo)} a {reais(referencia.maximo)}
      {item.quantidade === 1 ? "" : " cada"}
    </span>
  );
}

function Resultado({ conferencia, onExpert, onOutro }: Readonly<{ conferencia: Conferencia; onExpert: () => void; onOutro: () => void }>) {
  const { itens, acima } = conferencia;
  const resumo =
    acima === 0
      ? "Nenhum item acima do normal."
      : `${String(acima)} ${acima === 1 ? "item está acima" : "itens estão acima"} do normal.`;
  return (
    <section className="orc-resultado" aria-label="Comparação">
      <p className={acima ? "orc-resumo orc-resumo-acima" : "orc-resumo"}>{resumo}</p>
      <ul className="orc-itens" aria-label="Itens comparados">
        {itens.map((item, indice) => (
          <li key={`${item.descricao}-${String(indice)}`} className={`orc-item orc-${item.veredito}`}>
            <span className="orc-item-topo">
              <span className="orc-item-nome">{item.descricao}</span>
              <span className="orc-item-valor">{reais(item.valor_total)}</span>
            </span>
            <span className="orc-selo">{VEREDITOS[item.veredito]}</span>
            <Referencia item={item} />
          </li>
        ))}
      </ul>
      <p className="busca-aviso">{conferencia.aviso}</p>
      <div className="orc-acoes">
        <button type="button" className="botao-localizar" onClick={onExpert}>
          Pergunta pro expert
        </button>
        <button type="button" className="botao-secundario" onClick={onOutro}>
          Conferir outro
        </button>
      </div>
    </section>
  );
}

/** Conferir orçamento (RF08 a RF10): foto, a pessoa confere o que a IA leu, e a comparação. */
export default function TelaOrcamento({ cliente, onVoltar, onExpert, reduzir = reduzirFoto }: Readonly<Props>) {
  const [situacao, setSituacao] = useState<Situacao>({ tipo: "inicio" });
  const [erro, setErro] = useState<string | null>(null);
  const [linhas, setLinhas] = useState<Linha[]>([]);
  const [cidade, setCidade] = useState("");
  const [oficina, setOficina] = useState("");
  const [carro, setCarro] = useState("");
  const [data, setData] = useState<string | null>(null);
  const camera = useRef<HTMLInputElement>(null);
  const galeria = useRef<HTMLInputElement>(null);

  function preencher(lido: OrcamentoLido) {
    setLinhas(lido.itens.map((item) => linha(item)));
    setCidade(lido.cidade ?? "");
    setOficina(lido.oficina ?? "");
    setData(lido.data);
    setSituacao({ tipo: "conferir" });
  }

  async function aoEscolher(evento: ChangeEvent<HTMLInputElement>) {
    const arquivo = evento.target.files?.[0];
    evento.target.value = "";
    if (!arquivo) return;
    setErro(null);
    setSituacao({ tipo: "lendo" });
    let foto: Blob;
    try {
      foto = await reduzir(arquivo);
    } catch {
      setErro(NAO_ABRIU);
      setSituacao({ tipo: "inicio" });
      return;
    }
    try {
      preencher(await cliente.lerOrcamento(foto));
    } catch (falha) {
      setErro(falha instanceof ErroApi ? falha.message : FORA_DO_AR);
      setSituacao({ tipo: "inicio" });
    }
  }

  const mudar = (id: number, campo: Partial<Linha>) => {
    setLinhas((atuais) => atuais.map((l) => (l.id === id ? { ...l, ...campo } : l)));
  };

  const itens = linhas.map(itemDaLinha);
  const validos = itens.filter((i): i is ItemOrcamento => i !== null);
  const podeComparar = validos.length > 0 && validos.length === linhas.length && cidade.trim().length >= 2;
  const soma = validos.reduce((total, item) => total + item.valor_total, 0);

  async function comparar(evento: SyntheticEvent) {
    evento.preventDefault();
    if (!podeComparar) return;
    setErro(null);
    setSituacao({ tipo: "comparando" });
    try {
      const conferencia = await cliente.conferirOrcamento({
        cidade: cidade.trim(),
        oficina: oficina.trim() || null,
        data,
        carro: carro.trim() || null,
        itens: validos,
      });
      setSituacao({ tipo: "pronto", conferencia });
    } catch (falha) {
      setErro(falha instanceof ErroApi ? falha.message : FORA_DO_AR);
      setSituacao({ tipo: "conferir" });
    }
  }

  const recomecar = () => {
    setErro(null);
    setLinhas([]);
    setSituacao({ tipo: "inicio" });
  };

  return (
    <main className="tela-oficinas tela-orcamento">
      <header className="oficinas-topo">
        <button type="button" className="botao-icone" aria-label="Voltar ao menu" onClick={onVoltar}>
          <IconeVoltar />
        </button>
        <h1>Conferir orçamento</h1>
      </header>

      {erro && (
        <p className="busca-aviso oficinas-erro" role="alert">
          {erro}
        </p>
      )}

      {situacao.tipo === "inicio" && (
        <div className="orc-inicio">
          <p className="busca-aviso">
            Tira uma foto do orçamento da oficina. A IA lê os itens, tu confere, e o Graxa compara cada um com o que
            costuma custar.
          </p>
          <p className="orc-privacidade">
            Antes da foto, cobre teu nome, CPF, telefone e placa. O que sobrar a gente mascara, e a foto não fica
            guardada.
          </p>
          <div className="orc-acoes">
            <button type="button" className="botao-localizar" onClick={() => camera.current?.click()}>
              <IconeCamera />
              Tirar foto
            </button>
            <button type="button" className="botao-secundario" onClick={() => galeria.current?.click()}>
              Escolher da galeria
            </button>
          </div>
          <input
            ref={camera}
            type="file"
            accept="image/*"
            capture="environment"
            hidden
            aria-label="Foto pela câmera"
            onChange={(e) => void aoEscolher(e)}
          />
          <input
            ref={galeria}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            hidden
            aria-label="Foto da galeria"
            onChange={(e) => void aoEscolher(e)}
          />
        </div>
      )}

      {situacao.tipo === "lendo" && (
        <p className="busca-aviso" role="status">
          Lendo o orçamento…
        </p>
      )}

      {(situacao.tipo === "conferir" || situacao.tipo === "comparando") && (
        <form className="orc-conferir" aria-label="Confere o que a IA leu" onSubmit={(e) => void comparar(e)}>
          <p className="busca-aviso">Confere se a IA leu certo. Dá pra corrigir, apagar e incluir item.</p>
          <div className="orc-campos">
            <input
              aria-label="Cidade"
              placeholder="Cidade da oficina"
              maxLength={80}
              value={cidade}
              onChange={(e) => {
                setCidade(e.target.value);
              }}
            />
            <input
              aria-label="Oficina"
              placeholder="Oficina (opcional)"
              maxLength={120}
              value={oficina}
              onChange={(e) => {
                setOficina(e.target.value);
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
          </div>
          <ul className="orc-linhas" aria-label="Itens do orçamento">
            {linhas.map((l, indice) => {
              const n = String(indice + 1);
              return (
                <li key={l.id} className={itens[indice] ? "orc-linha" : "orc-linha orc-linha-erro"}>
                  <input
                    aria-label={`Item ${n}`}
                    maxLength={120}
                    value={l.descricao}
                    onChange={(e) => {
                      mudar(l.id, { descricao: e.target.value });
                    }}
                  />
                  <select
                    aria-label={`Tipo do item ${n}`}
                    value={l.tipo}
                    onChange={(e) => {
                      mudar(l.id, { tipo: e.target.value as TipoItem });
                    }}
                  >
                    {TIPOS.map((t) => (
                      <option key={t.valor} value={t.valor}>
                        {t.nome}
                      </option>
                    ))}
                  </select>
                  <input
                    aria-label={`Quantidade do item ${n}`}
                    inputMode="decimal"
                    className="orc-qtd"
                    value={l.quantidade}
                    onChange={(e) => {
                      mudar(l.id, { quantidade: e.target.value });
                    }}
                  />
                  <input
                    aria-label={`Valor do item ${n}`}
                    inputMode="decimal"
                    className="orc-valor"
                    value={l.valor}
                    onChange={(e) => {
                      mudar(l.id, { valor: e.target.value });
                    }}
                  />
                  <button
                    type="button"
                    className="botao-icone"
                    aria-label={`Apagar item ${n}`}
                    onClick={() => {
                      setLinhas((atuais) => atuais.filter((x) => x.id !== l.id));
                    }}
                  >
                    ×
                  </button>
                </li>
              );
            })}
          </ul>
          <button
            type="button"
            className="botao-secundario"
            onClick={() => {
              setLinhas((atuais) => [...atuais, linha()]);
            }}
          >
            Incluir item
          </button>
          <p className="orc-soma">Soma dos itens: {reais(soma)}</p>
          <button type="submit" className="botao-localizar" disabled={!podeComparar || situacao.tipo === "comparando"}>
            {situacao.tipo === "comparando" ? "Comparando…" : "Comparar preços"}
          </button>
        </form>
      )}

      {situacao.tipo === "pronto" && (
        <Resultado conferencia={situacao.conferencia} onExpert={onExpert} onOutro={recomecar} />
      )}
    </main>
  );
}
