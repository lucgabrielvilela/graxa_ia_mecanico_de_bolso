import { useCallback, useEffect, useState } from "react";

import { ClienteApi, ErroApi, FORA_DO_AR } from "./api/cliente";
import type { ResumoConversa } from "./api/tipos";
import { useChat } from "./chat/useChat";
import { Carrinho } from "./componentes/Carrinho";
import { Composer } from "./componentes/Composer";
import { Historico } from "./componentes/Historico";
import { IconeMais, IconeMenu } from "./componentes/Icones";
import { Inicio } from "./componentes/Inicio";
import { Janela } from "./componentes/Janela";
import { Lateral } from "./componentes/Lateral";
import { Mensagens } from "./componentes/Mensagens";

type Painel = "historico" | "zerar" | null;

interface Props {
  /** Os testes passam um cliente com fetch falso; no app, ele é criado aqui. */
  criarCliente?: (eventos: { aoAcordar: (a: boolean) => void; aoTrocarSessao: () => void }) => ClienteApi;
}

const clientePadrao: NonNullable<Props["criarCliente"]> = (eventos) =>
  new ClienteApi({ base: import.meta.env.VITE_API_URL ?? "", ...eventos });

export function App({ criarCliente = clientePadrao }: Readonly<Props>) {
  const [acordando, setAcordando] = useState(false);
  const [conversas, setConversas] = useState<ResumoConversa[]>([]);
  const [erroConversas, setErroConversas] = useState<string | null>(null);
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

  const irPara = (acao: () => void) => {
    acao();
    setMenuAberto(false);
    setPainel(null);
  };

  async function zerar() {
    try {
      await cliente.apagarTudo();
      setConversas([]);
      nova();
      setPainel(null);
    } catch (erro) {
      setErroConversas(erro instanceof ErroApi ? erro.message : FORA_DO_AR);
      setPainel(null);
    }
  }

  const titulo = conversas.find((c) => c.id === estado.conversa)?.titulo ?? "Conversa nova";
  const vazio = estado.bolhas.length === 0 && !estado.carregando;

  return (
    <div className="app">
      <Lateral
        conversas={conversas}
        atual={estado.conversa}
        aberta={menuAberto}
        erro={erroConversas}
        onNova={() => { irPara(nova); }}
        onAbrir={(id) => { irPara(() => void abrir(id)); }}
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
          <button type="button" className="botao-icone so-celular" aria-label="Nova conversa" onClick={nova}>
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
          onEnviar={(texto) => void enviar(texto)}
        />
      </main>

      {acordando && (
        <div className="acordando" role="status">
          <Carrinho className="carrinho-mini" />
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
          onAbrirConversa={(id) => { irPara(() => void abrir(id)); }}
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
