import { useState } from "react";

import { type ClienteApi, ErroApi, FORA_DO_AR } from "../api/cliente";
import { IconeVoltar } from "../componentes/Icones";

type Situacao = "lendo" | "confirmando" | "apagando" | "apagado";

interface Props {
  cliente: Pick<ClienteApi, "apagarTudo">;
  onVoltar: () => void;
  onApagado: () => void;
}

/** Política de privacidade (LGPD) e o botão de apagar os dados deste aparelho. */
export default function TelaPrivacidade({ cliente, onVoltar, onApagado }: Readonly<Props>) {
  const [situacao, setSituacao] = useState<Situacao>("lendo");
  const [erro, setErro] = useState<string | null>(null);

  async function apagar() {
    setErro(null);
    setSituacao("apagando");
    try {
      await cliente.apagarTudo();
      setSituacao("apagado");
      onApagado();
    } catch (falha) {
      setErro(falha instanceof ErroApi ? falha.message : FORA_DO_AR);
      setSituacao("confirmando");
    }
  }

  return (
    <main className="tela-oficinas tela-privacidade">
      <header className="oficinas-topo">
        <button type="button" className="botao-icone" aria-label="Voltar ao menu" onClick={onVoltar}>
          <IconeVoltar />
        </button>
        <h1>Privacidade</h1>
      </header>

      <article className="privacidade-texto">
        <p>
          O Graxa.ia é um projeto de portfólio. Não pede nome, e-mail nem senha: cada aparelho ganha uma conta anônima,
          e o navegador guarda a chave dela.
        </p>

        <h2>O que fica guardado</h2>
        <ul>
          <li>As conversas com o expert, os carros que tu cadastrou e o histórico de diagnósticos.</li>
          <li>
            Os orçamentos que tu conferiu, só em texto, com nome, CPF, telefone, placa e e-mail trocados por marcadores.
            Eles ajudam a montar a faixa de preço da cidade.
          </li>
          <li>Contadores de uso por dia, por conta e por IP, que seguram os limites da demo. Somem em 7 dias.</li>
        </ul>

        <h2>O que não fica</h2>
        <ul>
          <li>A foto do orçamento: é lida e descartada.</li>
          <li>A tua localização: serve só pra buscar as oficinas perto e não é salva.</li>
        </ul>

        <h2>Quem ajuda a responder</h2>
        <p>
          O texto que tu manda vai para o Gemini (Google), que gera as respostas e lê a foto do orçamento. A busca de
          preço passa pelo Tavily e a de oficinas pelo OpenStreetMap. O servidor roda no Render, o banco no Neon e o
          site na Vercel. Langfuse e Sentry registram o funcionamento do agente e os erros.
        </p>

        <h2>Por quanto tempo</h2>
        <p>Conta sem uso há 30 dias é apagada sozinha, com tudo o que é dela.</p>

        <h2>Apagar meus dados</h2>
        <p>Apaga agora as conversas, os carros, o histórico e os orçamentos deste aparelho. Não dá pra desfazer.</p>
      </article>

      {erro && (
        <p className="busca-aviso oficinas-erro" role="alert">
          {erro}
        </p>
      )}
      {situacao === "apagado" && (
        <p className="privacidade-feito" role="status">
          Pronto: os dados deste aparelho foram apagados.
        </p>
      )}
      {situacao === "lendo" && (
        <button type="button" className="botao-perigo" onClick={() => { setSituacao("confirmando"); }}>
          Apagar meus dados
        </button>
      )}
      {(situacao === "confirmando" || situacao === "apagando") && (
        <div className="janela-acoes privacidade-confirmar">
          <button type="button" className="botao-secundario" onClick={() => { setSituacao("lendo"); setErro(null); }}>
            Cancelar
          </button>
          <button type="button" className="botao-perigo" disabled={situacao === "apagando"} onClick={() => void apagar()}>
            {situacao === "apagando" ? "Apagando…" : "Sim, apagar tudo"}
          </button>
        </div>
      )}
    </main>
  );
}
