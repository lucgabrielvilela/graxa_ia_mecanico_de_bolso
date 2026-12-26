import type { EventoChat } from "./tipos";

const TIPOS = new Set(["alerta", "etapa", "pergunta", "resposta", "erro"]);

/**
 * Lê Server-Sent Events que chegam em pedaços soltos pela rede.
 *
 * Um evento pode chegar cortado no meio; o resto fica guardado até o próximo pedaço.
 */
export class LeitorSSE {
  private sobra = "";

  empurrar(pedaco: string): EventoChat[] {
    this.sobra += pedaco.replaceAll("\r\n", "\n");
    const blocos = this.sobra.split("\n\n");
    this.sobra = blocos.pop() ?? "";
    return blocos.flatMap((bloco) => {
      const evento = lerBloco(bloco);
      return evento ? [evento] : [];
    });
  }
}

function lerBloco(bloco: string): EventoChat | null {
  let tipo = "";
  const dados: string[] = [];
  for (const linha of bloco.split("\n")) {
    if (linha.startsWith("event:")) tipo = linha.slice(6).trim();
    else if (linha.startsWith("data:")) dados.push(linha.slice(5).trim());
  }
  if (!TIPOS.has(tipo) || dados.length === 0) return null;
  try {
    const corpo = JSON.parse(dados.join("\n")) as { dados?: unknown };
    if (typeof corpo.dados !== "object" || corpo.dados === null) return null;
    return { tipo, dados: corpo.dados } as EventoChat;
  } catch {
    return null;
  }
}
