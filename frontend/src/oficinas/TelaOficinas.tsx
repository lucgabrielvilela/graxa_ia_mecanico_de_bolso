import { type SyntheticEvent, useEffect, useRef, useState } from "react";

import { type ClienteApi, ErroApi, FORA_DO_AR } from "../api/cliente";
import type { Oficina, Onde, ResultadoOficinas } from "../api/tipos";
import { IconeMira, IconeVoltar } from "../componentes/Icones";
import {
  horarioLegivel,
  linkDoMapa,
  rotaNoGoogleMaps,
  telefoneDiscavel,
  tipoLegivel,
} from "./apoio";
import { MapaOficinas } from "./MapaOficinas";

export type Ponto = { lat: number; lon: number };

export const SEM_PERMISSAO = "Sem permissão pra ver a localização. Digita a cidade aí em cima.";
export const SEM_LOCALIZACAO = "Não deu pra pegar a localização agora. Digita a cidade aí em cima.";

/** A localização do navegador, uma vez, sem precisão de GPS (bairro já basta). */
export function localizarDeVerdade(): Promise<Ponto> {
  return new Promise((resolve, reject) => {
    if (!("geolocation" in navigator)) {
      reject(new Error(SEM_LOCALIZACAO));
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (posicao) => {
        resolve({ lat: posicao.coords.latitude, lon: posicao.coords.longitude });
      },
      (erro) => {
        reject(new Error(erro.code === erro.PERMISSION_DENIED ? SEM_PERMISSAO : SEM_LOCALIZACAO));
      },
      { enableHighAccuracy: false, timeout: 15_000, maximumAge: 300_000 },
    );
  });
}

type Situacao =
  | { tipo: "inicio" }
  | { tipo: "buscando" }
  | { tipo: "erro"; mensagem: string }
  | { tipo: "pronto"; busca: number; resultado: ResultadoOficinas; centro: Ponto | null };

interface Props {
  cliente: Pick<ClienteApi, "oficinas">;
  onVoltar: () => void;
  onExpert: () => void;
  /** Os testes passam uma localização falsa; no app, é a do navegador. */
  localizar?: () => Promise<Ponto>;
}

function mensagemDe(erro: unknown): string {
  if (erro instanceof ErroApi) return erro.message;
  if (erro instanceof Error && [SEM_PERMISSAO, SEM_LOCALIZACAO].includes(erro.message)) {
    return erro.message;
  }
  return FORA_DO_AR;
}

function CartaoOficina({
  oficina,
  numero,
  ativa,
  onSelecionar,
}: Readonly<{ oficina: Oficina; numero: number; ativa: boolean; onSelecionar: () => void }>) {
  const item = useRef<HTMLLIElement>(null);
  const telefone = telefoneDiscavel(oficina.telefone);
  const horario = horarioLegivel(oficina.horario);

  useEffect(() => {
    if (ativa) item.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [ativa]);

  return (
    <li ref={item} className={ativa ? "oficina oficina-ativa" : "oficina"}>
      <button
        type="button"
        className="oficina-numero"
        aria-label={`Mostrar ${oficina.nome} no mapa`}
        aria-pressed={ativa}
        onClick={onSelecionar}
      >
        {numero}
      </button>
      <div className="oficina-corpo">
        <p className="oficina-nome">{oficina.nome}</p>
        <p className="oficina-info">
          {tipoLegivel(oficina.tipo)} · {oficina.distancia}
        </p>
        {oficina.endereco && <p className="oficina-detalhe">{oficina.endereco}</p>}
        {horario && <p className="oficina-detalhe">Horário: {horario}</p>}
        <div className="oficina-acoes">
          {telefone && (
            <a className="botao-secundario" href={`tel:${telefone}`}>
              Ligar
            </a>
          )}
          <a className="botao-secundario" href={rotaNoGoogleMaps(oficina)} target="_blank" rel="noopener noreferrer">
            Rota no Google Maps
          </a>
          <a className="oficina-link" href={linkDoMapa(oficina)} target="_blank" rel="noopener noreferrer">
            Ver no OpenStreetMap
          </a>
        </div>
      </div>
    </li>
  );
}

function Resultado({
  resultado,
  centro,
}: Readonly<{ resultado: ResultadoOficinas; centro: Ponto | null }>) {
  const [selecionada, setSelecionada] = useState<string | null>(null);
  const raio = Math.max(1, Math.round(resultado.raio_m / 1000));
  const deOnde = resultado.lugar ? `de ${resultado.lugar}` : "daí";

  if (resultado.oficinas.length === 0) {
    return (
      <p className="oficinas-aviso">
        O mapa não tem oficina cadastrada a até {raio} km {deOnde}. Tenta uma cidade vizinha.
      </p>
    );
  }
  const quantas = resultado.oficinas.length;
  return (
    <>
      <p className="oficinas-resumo">
        {quantas === 1 ? "1 oficina" : `${String(quantas)} oficinas`} a até {raio} km {deOnde}
      </p>
      <div className="oficinas-grade">
        <MapaOficinas
          centro={centro}
          oficinas={resultado.oficinas}
          selecionada={selecionada}
          onSelecionar={setSelecionada}
        />
        <ol className="oficinas-lista" aria-label="Oficinas, da mais perto pra mais longe">
          {resultado.oficinas.map((oficina, i) => (
            <CartaoOficina
              key={oficina.id}
              oficina={oficina}
              numero={i + 1}
              ativa={oficina.id === selecionada}
              onSelecionar={() => {
                setSelecionada(oficina.id);
              }}
            />
          ))}
        </ol>
      </div>
      <p className="rodape">
        Os dados vêm do OpenStreetMap, um mapa feito por voluntários: pode faltar oficina pequena. Liga antes de ir.
      </p>
    </>
  );
}

/** Oficinas perto: pela localização do navegador ou pela cidade digitada (RF06). */
export default function TelaOficinas({ cliente, onVoltar, onExpert, localizar = localizarDeVerdade }: Readonly<Props>) {
  const [situacao, setSituacao] = useState<Situacao>({ tipo: "inicio" });
  const [texto, setTexto] = useState("");
  // Dá pra buscar de novo no meio de uma busca lenta: só a última resposta vale
  const pedido = useRef(0);

  async function buscar(onde: () => Promise<{ onde: Onde; centro: Ponto | null }>) {
    const meu = ++pedido.current;
    setSituacao({ tipo: "buscando" });
    try {
      const alvo = await onde();
      const resultado = await cliente.oficinas(alvo.onde);
      // Se a pessoa já pediu outra busca, esta resposta chegou tarde e não vale mais
      if (meu === pedido.current) setSituacao({ tipo: "pronto", busca: meu, resultado, centro: alvo.centro });
    } catch (erro) {
      if (meu === pedido.current) setSituacao({ tipo: "erro", mensagem: mensagemDe(erro) });
    }
  }

  const usarLocalizacao = () => {
    void buscar(async () => {
      const ponto = await localizar();
      return { onde: ponto, centro: ponto };
    });
  };

  const buscarLugar = (evento: SyntheticEvent) => {
    evento.preventDefault();
    const lugar = texto.trim();
    if (lugar.length < 2) return;
    void buscar(() => Promise.resolve({ onde: { lugar }, centro: null }));
  };

  return (
    <main className="tela-oficinas">
      <header className="oficinas-topo">
        <button type="button" className="botao-icone" aria-label="Voltar ao menu" onClick={onVoltar}>
          <IconeVoltar />
        </button>
        <h1>Oficinas perto</h1>
      </header>

      <section className="oficinas-busca" aria-label="Onde procurar">
        <button type="button" className="botao-localizar" onClick={usarLocalizacao}>
          <IconeMira />
          Usar minha localização
        </button>
        <form className="oficinas-form" onSubmit={buscarLugar}>
          <input
            aria-label="Cidade ou bairro"
            placeholder="ou digita a cidade e o bairro"
            maxLength={120}
            value={texto}
            onChange={(e) => {
              setTexto(e.target.value);
            }}
          />
          <button type="submit" className="botao-secundario" disabled={texto.trim().length < 2}>
            Buscar
          </button>
        </form>
      </section>

      {situacao.tipo === "inicio" && (
        <div className="oficinas-aviso">
          <p>
            Mostra as oficinas e borracharias cadastradas no OpenStreetMap, mais perto primeiro. A localização só serve pra
            essa busca e não fica guardada.
          </p>
          <p>
            Ainda não sabe o que o carro tem?{" "}
            <button type="button" className="oficina-link" onClick={onExpert}>
              Fala com o expert
            </button>
          </p>
        </div>
      )}
      {situacao.tipo === "buscando" && (
        <p className="oficinas-aviso" role="status">
          Procurando oficinas no mapa…
        </p>
      )}
      {situacao.tipo === "erro" && (
        <p className="oficinas-aviso oficinas-erro" role="alert">
          {situacao.mensagem}
        </p>
      )}
      {situacao.tipo === "pronto" && (
        // Busca nova começa sem oficina selecionada
        <Resultado key={situacao.busca} resultado={situacao.resultado} centro={situacao.centro} />
      )}
    </main>
  );
}
