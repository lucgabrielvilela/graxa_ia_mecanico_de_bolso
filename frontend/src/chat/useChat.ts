import { useCallback, useReducer, useRef } from "react";

import { type ClienteApi, ErroApi, FORA_DO_AR } from "../api/cliente";
import { INICIAL, reduzir } from "./estado";

function mensagemDe(erro: unknown): string {
  return erro instanceof ErroApi ? erro.message : FORA_DO_AR;
}

/** 429: a conta, o IP ou a demo inteira chegou no limite do dia. */
function bateuLimite(erro: unknown): boolean {
  return erro instanceof ErroApi && erro.status === 429;
}

/**
 * Liga o estado do chat à API: abrir conversa, mandar mensagem e receber os eventos.
 *
 * Cada conversa responde no seu canto: dá pra trocar de conversa ou abrir uma nova
 * enquanto outra ainda responde. Só a mesma conversa não aceita duas mensagens juntas.
 */
export function useChat(cliente: ClienteApi, aoMudarConversas: () => void) {
  const [estado, despachar] = useReducer(reduzir, INICIAL);
  // As funções assíncronas leem a tela de agora, não a da última renderização
  const conversaAtual = useRef<string | null>(null);
  // Muda a cada troca de tela: uma conversa criada depois que o usuário saiu não "puxa" a tela
  const tela = useRef(0);
  // Conversas esperando resposta; null é a conversa nova que ainda está sendo criada
  const respondendo = useRef(new Set<string | null>());

  const nova = useCallback(() => {
    tela.current += 1;
    conversaAtual.current = null;
    despachar({ tipo: "nova" });
  }, []);

  const abrir = useCallback(
    async (conversa: string) => {
      tela.current += 1;
      conversaAtual.current = conversa;
      despachar({ tipo: "carregando", conversa });
      try {
        const transcricao = await cliente.verConversa(conversa);
        despachar({
          tipo: "aberta",
          conversa,
          transcricao,
          respondendo: respondendo.current.has(conversa),
        });
      } catch (erro) {
        despachar({ tipo: "falha", conversa, mensagem: mensagemDe(erro) });
      }
    },
    [cliente],
  );

  const enviar = useCallback(
    async (bruto: string) => {
      const texto = bruto.trim();
      const inicial = conversaAtual.current;
      if (!texto || respondendo.current.has(inicial)) return;
      respondendo.current.add(inicial);
      const telaDoEnvio = tela.current;
      let conversa = inicial;
      despachar({ tipo: "enviar", texto });
      try {
        if (conversa === null) {
          conversa = await cliente.criarConversa();
          respondendo.current.delete(null);
          respondendo.current.add(conversa);
          if (tela.current === telaDoEnvio) {
            conversaAtual.current = conversa;
            despachar({ tipo: "conversa_criada", conversa });
          }
        }
        const alvo = conversa;
        await cliente.mandarMensagem(alvo, texto, (evento) => {
          despachar({ tipo: "evento", conversa: alvo, evento });
        });
      } catch (erro) {
        despachar({ tipo: "falha", conversa, mensagem: mensagemDe(erro), limite: bateuLimite(erro) });
      } finally {
        respondendo.current.delete(inicial);
        respondendo.current.delete(conversa);
        despachar({ tipo: "fim", conversa });
        aoMudarConversas();
      }
    },
    [cliente, aoMudarConversas],
  );

  return { estado, nova, abrir, enviar };
}
