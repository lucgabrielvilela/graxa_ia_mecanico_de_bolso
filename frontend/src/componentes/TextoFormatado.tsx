import type { ReactNode } from "react";

/**
 * O pouco de Markdown que o modelo usa: parágrafos, listas e **negrito**.
 *
 * Vira elementos do React, nunca HTML cru: texto vindo do LLM não injeta nada na página.
 */

const ITEM_NUMERADO = /^\d+[.)]\s+/;
const ITEM_SOLTO = /^[-*•]\s+/;
const NEGRITO = /(\*\*[^*]+\*\*)/;

interface Item {
  id: number;
  texto: string;
}

export type Bloco = { id: number } & (
  | { tipo: "p"; linhas: string[] }
  | { tipo: "ol" | "ul"; itens: Item[] }
);

function comNegrito(linha: string): ReactNode[] {
  const pedacos: ReactNode[] = [];
  let posicao = 0;
  for (const parte of linha.split(NEGRITO)) {
    if (NEGRITO.test(parte)) pedacos.push(<strong key={posicao}>{parte.slice(2, -2)}</strong>);
    else if (parte) pedacos.push(parte);
    posicao += parte.length;
  }
  return pedacos;
}

function tipoDeLista(linha: string): "ol" | "ul" | null {
  if (ITEM_NUMERADO.test(linha)) return "ol";
  if (ITEM_SOLTO.test(linha)) return "ul";
  return null;
}

export function separarBlocos(texto: string): Bloco[] {
  const blocos: Bloco[] = [];
  let id = 0;
  for (const crua of texto.split("\n")) {
    const linha = crua.trim();
    const ultimo = blocos.at(-1);
    const lista = tipoDeLista(linha);
    id += 1;
    if (!linha) {
      blocos.push({ id, tipo: "p", linhas: [] });
    } else if (lista) {
      const item = { id, texto: linha.replace(lista === "ol" ? ITEM_NUMERADO : ITEM_SOLTO, "") };
      if (ultimo?.tipo === lista) ultimo.itens.push(item);
      else blocos.push({ id, tipo: lista, itens: [item] });
    } else if (ultimo?.tipo === "p") {
      ultimo.linhas.push(linha);
    } else {
      blocos.push({ id, tipo: "p", linhas: [linha] });
    }
  }
  return blocos.filter((b) => b.tipo !== "p" || b.linhas.length > 0);
}

export function TextoFormatado({ texto }: Readonly<{ texto: string }>) {
  return (
    <div className="texto">
      {separarBlocos(texto).map((bloco) => {
        if (bloco.tipo === "p") return <p key={bloco.id}>{comNegrito(bloco.linhas.join(" "))}</p>;
        const Lista = bloco.tipo;
        return (
          <Lista key={bloco.id}>
            {bloco.itens.map((item) => (
              <li key={item.id}>{comNegrito(item.texto)}</li>
            ))}
          </Lista>
        );
      })}
    </div>
  );
}
