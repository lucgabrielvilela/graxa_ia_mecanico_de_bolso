import { lazy, Suspense, useCallback, useEffect, useState } from "react";

import { podeViajar } from "./animar";
import { ClienteApi, ErroApi, FORA_DO_AR } from "./api/cliente";
import type { ResumoConversa } from "./api/tipos";
import { useChat } from "./chat/useChat";
import { useFarol } from "./chat/useFarol";
import { Composer } from "./componentes/Composer";
import { Esportivo } from "./componentes/Esportivo";
import { Historico } from "./componentes/Historico";
import { IconeMais, IconeMenu } from "./componentes/Icones";
import { Inicio } from "./componentes/Inicio";
import { Janela } from "./componentes/Janela";
import { Lateral } from "./componentes/Lateral";
import { Mensagens } from "./componentes/Mensagens";
import { Menu } from "./componentes/Menu";
import { Viagem } from "./componentes/Viagem";

// O mapa (Leaflet) só baixa quando alguém abre a tela de oficinas
const TelaOficinas = lazy(() => import("./oficinas/TelaOficinas"));

type Painel = "historico" | "zerar" | null;

interface Props {
  /** Os testes passam um cliente com fetch falso; no app, ele é criado aqui. */
  criarCliente?: (eventos: { aoAcordar: (a: boolean) => void; aoTrocarSessao: () => void }) => ClienteApi;
}

const ENDERECO_DO_CHAT = "?tela=mecanico";
const ENDERECO_DAS_OFICINAS = "?tela=oficinas";

/** A tela aberta fica no endereço: voltar, avançar e recarregar funcionam. */
function conversaDoEndereco(): string | null {
  return new URLSearchParams(globalThis.location.search).get("conversa");
}

function telaNoEndereco(): string | null {
  return new URLSearchParams(globalThis.location.search).get("tela");
}

function oficinasNoEndereco(): boolean {
  return !conversaDoEndereco() && telaNoEndereco() === "oficinas";
}

/** Sem nada no endereço, é o menu inicial. */
function menuNoEndereco(): boolean {
  return !conversaDoEndereco() && !["mecanico", "oficinas"].includes(telaNoEndereco() ?? "");
}

function enderecoDa(conversa: string | null): string {
  return conversa ? `?conversa=${encodeURIComponent(conversa)}` : ENDERECO_DO_CHAT;
}

const clientePadrao: NonNullable<Props["criarCliente"]> = (eventos) =>
  new ClienteApi({ base: import.meta.env.VITE_API_URL ?? "", ...eventos });

export function App({ criarCliente = clientePadrao }: Readonly<Props>) {
  const [acordando, setAcordando] = useState(false);
  const [conversas, setConversas] = useState<ResumoConversa[]>([]);
  const [erroConversas, setErroConversas] = useState<string | null>(null);
  const [noMenu, setNoMenu] = useState(menuNoEndereco);
  const [nasOficinas, setNasOficinas] = useState(oficinasNoEndereco);
  /** De onde o carro partiu, enquanto ele vai do menu pro chat. */
  const [viagem, setViagem] = useState<DOMRect | null>(null);
  const farol = useFarol();
  const [menuAberto, setMenuAberto] = useState(false);
  const [painel, setPainel] = useState<Painel>(null);
  const [geracao, setGeracao] = useState(0);
  const [cliente] = useState(() =>
    criarCliente({
      aoAcordar: setAcordando,
      // Conta nova: as conversas antigas não existem mais
      aoTrocarSessao: () => {
        setGeracao((g) => g + 1);
      },
    }),
  );

  const carregarConversas = useCallback(() => {
    cliente
      .listarConversas()
      .then((lista) => {
        setConversas(lista);
        setErroConversas(null);
      })
      .catch((erro: unknown) => {
        setErroConversas(erro instanceof ErroApi ? erro.message : FORA_DO_AR);
      });
  }, [cliente]);

  const { estado, nova, abrir, enviar } = useChat(cliente, carregarConversas);

  // Abre o app já acordando o servidor (e criando a conta, na primeira vez)
  useEffect(() => {
    carregarConversas();
  }, [carregarConversas, geracao]);

  // Endereço → tela: ao abrir o app e ao usar voltar/avançar do navegador
  useEffect(() => {
    const seguirEndereco = () => {
      const conversa = conversaDoEndereco();
      setNoMenu(menuNoEndereco());
      setNasOficinas(oficinasNoEndereco());
      setViagem(null);
      setMenuAberto(false);
      setPainel(null);
      if (conversa) void abrir(conversa);
      else nova();
    };
    const inicial = conversaDoEndereco();
    if (inicial) void abrir(inicial);
    globalThis.addEventListener("popstate", seguirEndereco);
    return () => {
      globalThis.removeEventListener("popstate", seguirEndereco);
    };
  }, [abrir, nova]);

  // Conversa nova que acabou de ganhar id: o endereço passa a apontar pra ela
  useEffect(() => {
    if (estado.conversa && conversaDoEndereco() !== estado.conversa) {
      globalThis.history.replaceState(null, "", enderecoDa(estado.conversa));
    }
  }, [estado.conversa]);

  const irPara = (conversa: string | null) => {
    if (noMenu || nasOficinas || conversa !== conversaDoEndereco()) {
      globalThis.history.pushState(null, "", enderecoDa(conversa));
    }
    if (conversa) void abrir(conversa);
    else nova();
    setNoMenu(false);
    setNasOficinas(false);
    setMenuAberto(false);
    setPainel(null);
  };

  const partir = () => {
    const vaga = document.querySelector(".menu .cena");
    if (viagem) return;
    if (vaga && podeViajar()) setViagem(vaga.getBoundingClientRect());
    else irPara(null);
  };

  const abrirOficinas = () => {
    globalThis.history.pushState(null, "", ENDERECO_DAS_OFICINAS);
    setNoMenu(false);
    setNasOficinas(true);
  };

  const irProMenu = () => {
    setViagem(null);
    globalThis.history.pushState(null, "", globalThis.location.pathname);
    nova();
    setNoMenu(true);
    setNasOficinas(false);
    setMenuAberto(false);
  };

  async function zerar() {
    try {
      await cliente.apagarTudo();
      setConversas([]);
      globalThis.history.replaceState(null, "", enderecoDa(null));
      nova();
      setPainel(null);
    } catch (erro) {
      setErroConversas(erro instanceof ErroApi ? erro.message : FORA_DO_AR);
      setPainel(null);
    }
  }

  const titulo = conversas.find((c) => c.id === estado.conversa)?.titulo ?? "Conversa nova";
  const vazio = estado.bolhas.length === 0 && !estado.carregando;

  const classes = [
    "app",
    viagem && "viajando",
    farol.apagado && "farol-apagado",
    estado.ocupado && "alerta",
  ];

  return (
    <div className={classes.filter(Boolean).join(" ")}>
      {noMenu && <Menu onMecanico={partir} onOficinas={abrirOficinas} />}

      {nasOficinas && (
        <Suspense
          fallback={
            <p className="oficinas-carregando" role="status">
              Abrindo o mapa…
            </p>
          }
        >
          <TelaOficinas
            cliente={cliente}
            onVoltar={irProMenu}
            onExpert={() => {
              irPara(null);
            }}
          />
        </Suspense>
      )}

      {!noMenu && !nasOficinas && (
        <>
          <Lateral
            conversas={conversas}
            atual={estado.conversa}
            aberta={menuAberto}
            erro={erroConversas}
            onMenu={irProMenu}
            onNova={() => { irPara(null); }}
            onAbrir={(id) => { irPara(id); }}
            onHistorico={() => { setMenuAberto(false); setPainel("historico"); }}
            onZerar={() => { setMenuAberto(false); setPainel("zerar"); }}
            onFechar={() => { setMenuAberto(false); }}
          />

          <main className="palco">
            <header className="topo">
              <button type="button" className="botao-icone so-celular" aria-label="Abrir menu" onClick={() => { setMenuAberto(true); }}>
                <IconeMenu />
              </button>
              <p className="topo-titulo">{vazio ? "Graxa.ia" : titulo}</p>
              <button type="button" className="botao-icone so-celular" aria-label="Nova conversa" onClick={() => { irPara(null); }}>
                <IconeMais />
              </button>
            </header>

            {vazio ? (
              <Inicio onExemplo={(texto) => void enviar(texto)} />
            ) : (
              <Mensagens
                bolhas={estado.bolhas}
                etapa={estado.etapa}
                pergunta={estado.pergunta}
                ocupado={estado.ocupado}
                onResponder={(opcao) => void enviar(opcao)}
              />
            )}

            <Composer
              ocupado={estado.ocupado || estado.carregando}
              respondendoPergunta={estado.pergunta !== null}
              comCarro={!vazio}
              onDigitar={farol.aoDigitar}
              onEnviar={(texto) => void enviar(texto)}
            />
          </main>
        </>
      )}

      {viagem && (
        <Viagem origem={viagem} aoTrocar={() => { irPara(null); }} aoChegar={() => { setViagem(null); }} />
      )}

      {acordando && (
        <div className="acordando" role="status">
          <Esportivo andando className="esportivo-mini" />
          <p>
            <strong>Acordando a oficina…</strong> O servidor grátis dorme quando ninguém usa e leva
            até um minuto pra levantar.
          </p>
        </div>
      )}

      {painel === "historico" && (
        <Historico
          cliente={cliente}
          onFechar={() => { setPainel(null); }}
          onAbrirConversa={(id) => { irPara(id); }}
        />
      )}

      {painel === "zerar" && (
        <Janela titulo="Começar do zero?" onFechar={() => { setPainel(null); }} className="janela-zerar">
          <p className="janela-texto">
            Apaga as conversas, os carros e o histórico deste aparelho. Não dá pra desfazer.
          </p>
          <div className="janela-acoes">
            <button type="button" className="botao-secundario" onClick={() => { setPainel(null); }}>
              Cancelar
            </button>
            <button type="button" className="botao-perigo" onClick={() => void zerar()}>
              Apagar tudo
            </button>
          </div>
        </Janela>
      )}
    </div>
  );
}
