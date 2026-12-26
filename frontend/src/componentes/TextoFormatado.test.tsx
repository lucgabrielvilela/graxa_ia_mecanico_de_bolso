import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { separarBlocos, TextoFormatado } from "./TextoFormatado";

describe("separarBlocos", () => {
  it("separa parágrafos, listas numeradas e soltas", () => {
    const blocos = separarBlocos(
      "Fala aí!\nTudo certo.\n\n1. **Bieleta** gasta\n2) Pivô\n- um\n* dois\n\nFim",
    );

    expect(blocos.map((b) => b.tipo)).toEqual(["p", "ol", "ul", "p"]);
    expect(blocos[0]).toMatchObject({ linhas: ["Fala aí!", "Tudo certo."] });
    expect(blocos[1]).toMatchObject({ itens: [{ texto: "**Bieleta** gasta" }, { texto: "Pivô" }] });
  });
});

describe("TextoFormatado", () => {
  it("mostra negrito e listas sem virar HTML cru", () => {
    render(<TextoFormatado texto={"Olha só:\n1. **Pastilha** gasta\n2. Disco <b>riscado</b>"} />);

    expect(screen.getByText("Pastilha").tagName).toBe("STRONG");
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    // Texto do LLM com tag aparece como texto, não vira elemento
    expect(screen.getByText(/Disco <b>riscado<\/b>/)).toBeInTheDocument();
  });

  it("asteriscos soltos ficam como estão", () => {
    render(<TextoFormatado texto="nota ** sem par" />);

    expect(screen.getByText("nota ** sem par")).toBeInTheDocument();
  });
});
