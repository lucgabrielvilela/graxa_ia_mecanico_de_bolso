import { useCallback, useReducer, useRef } from "react";

import { type ClienteApi, ErroApi, FORA_DO_AR } from "../api/cliente";
import { INICIAL, reduzir } from "./estado";

function mensagemDe(erro: unknown): string {
  return erro instanceof ErroApi ? erro.message : FORA_DO_AR;
}

/** Liga o estado do chat à API: abrir conversa, mandar mensagem e receber os eventos. */
export function useChat(cliente: ClienteApi, aoMudarConversas: () => void) {
  const [estado, despachar] = useReducer(reduzir, INICIAL);
  // As funções assíncronas precisam da conversa de agora, não a da última renderização,
  // e de uma trava que vale na hora (dois cliques rápidos não mandam duas mensagens)
  const conversaAtual = useRef<string | null>(null);
  const enviando = useRef(false);

  const nova = useCallback(() => {
    conversaAtual.current = null;
    despachar({ tipo: "nova" });
  }, []);

  const abrir = useCallback(
    async (conversa: string) => {
      conversaAtual.current = conversa;
      despachar({ tipo: "carregando", conversa });
      try {
        const transcricao = await cliente.verConversa(conversa);
        despachar({ tipo: "aberta", conversa, transcricao });
      } catch (erro) {
        despachar({ tipo: "falha", mensagem: mensagemDe(erro) });
      }
    },
    [cliente],
  );

  const enviar = useCallback(
    async (bruto: string) => {
      const texto = bruto.trim();
      if (!texto || enviando.current) return;
      enviando.current = true;
      despachar({ tipo: "enviar", texto });
      try {
        let conversa = conversaAtual.current;
        if (conversa === null) {
          conversa = await cliente.criarConversa();
          conversaAtual.current = conversa;
          despachar({ tipo: "conversa_criada", conversa });
        }
        await cliente.mandarMensagem(conversa, texto, (evento) => {
          despachar({ tipo: "evento", evento });
        });
      } catch (erro) {
        despachar({ tipo: "falha", mensagem: mensagemDe(erro) });
      } finally {
        enviando.current = false;
        despachar({ tipo: "fim" });
        aoMudarConversas();
      }
    },
    [cliente, aoMudarConversas],
  );

  return { estado, nova, abrir, enviar };
}
