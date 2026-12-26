import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ErroApi, FORA_DO_AR } from "../api/cliente";
import type { Oferta, ResultadoPrecos } from "../api/tipos";
import TelaBusca, { EXEMPLOS, reais } from "./TelaBusca";

const COBREQ: Oferta = { titulo: "Pastilha Cobreq Uno", loja: "maturo.com.br", url: "https://maturo.com.br/1", preco: 67.03 };
const FRASLE: Oferta = { titulo: "Pastilha Fras-le", loja: "karhub.com.br", url: "https://karhub.com.br/2", preco: 1103.6 };

function resultado(ofertas: Oferta[]): ResultadoPrecos {
  const precos = ofertas.map((o) => o.preco);
  return {
    consulta: "preço pastilha",
    minimo: precos.length ? Math.min(...precos) : null,
    maximo: precos.length ? Math.max(...precos) : null,
    ofertas,
    aviso: "Preço de loja na internet, sem frete.",
  };
}

function abrir(precos: (item: string, carro?: string) => Promise<ResultadoPrecos>) {
  const onVoltar = vi.fn();
  const onExpert = vi.fn();
  const cliente = { precos: vi.fn(precos) };
  render(<TelaBusca cliente={cliente} onVoltar={onVoltar} onExpert={onExpert} />);
  return { usuario: userEvent.setup(), cliente, onVoltar, onExpert };
}

describe("tela de busca de preço", () => {
  it("formata em reais", () => {
    expect(reais(98.45)).toBe("R$ 98,45");
    expect(reais(1103.6)).toBe("R$ 1.103,60");
  });

  it("começa explicando, com exemplos, e volta pro menu", async () => {
    const { usuario, onVoltar } = abrir(() => Promise.resolve(resultado([])));

    expect(screen.getByRole("heading", { name: "Busca de preço" })).toBeInTheDocument();
    expect(within(screen.getByRole("list", { name: "Exemplos" })).getAllByRole("button")).toHaveLength(EXEMPLOS.length);
    expect(screen.getByRole("button", { name: "Buscar" })).toBeDisabled();
    await usuario.click(screen.getByRole("button", { name: "Voltar ao menu" }));

    expect(onVoltar).toHaveBeenCalledOnce();
  });

  it("mostra a faixa, cada loja com o link e o aviso; o expert fica a um toque", async () => {
    const { usuario, cliente, onExpert } = abrir(() => Promise.resolve(resultado([COBREQ, FRASLE])));

    await usuario.type(screen.getByLabelText("Peça ou serviço"), "  pastilha de freio ");
    await usuario.type(screen.getByLabelText("Carro (opcional)"), " Uno 2012 {Enter}");

    expect(await screen.findByText("R$ 67,03 a R$ 1.103,60")).toBeInTheDocument();
    expect(cliente.precos).toHaveBeenCalledExactlyOnceWith("pastilha de freio", "Uno 2012");
    expect(screen.getByText("Faixa de preço · 2 lojas")).toBeInTheDocument();
    const [primeira] = within(screen.getByRole("list", { name: "De onde veio cada preço" })).getAllByRole("listitem");
    expect(within(primeira!).getByText("maturo.com.br")).toBeInTheDocument();
    expect(within(primeira!).getByText("Pastilha Cobreq Uno")).toBeInTheDocument();
    const link = within(primeira!).getByRole("link", { name: "Ver na loja" });
    expect(link).toHaveAttribute("href", "https://maturo.com.br/1");
    expect(link).toHaveAttribute("rel", "noopener noreferrer nofollow");
    expect(screen.getByText("Preço de loja na internet, sem frete.")).toBeInTheDocument();

    await usuario.click(screen.getByRole("button", { name: "Pergunta pro expert" }));
    expect(onExpert).toHaveBeenCalledOnce();
  });

  it("um exemplo já busca, sem carro; preço único aparece sozinho", async () => {
    const { usuario, cliente } = abrir(() => Promise.resolve(resultado([COBREQ])));

    await usuario.click(screen.getByRole("button", { name: EXEMPLOS[0] }));

    expect(await screen.findByText("Faixa de preço · 1 loja")).toBeInTheDocument();
    expect(screen.getByText("R$ 67,03", { selector: ".busca-faixa-valor" })).toBeInTheDocument();
    expect(cliente.precos).toHaveBeenCalledWith(EXEMPLOS[0], undefined);
    expect(screen.getByLabelText("Peça ou serviço")).toHaveValue(EXEMPLOS[0]);
  });

  it("sem preço achado, diz isso sem inventar", async () => {
    const { usuario } = abrir(() => Promise.resolve(resultado([])));

    await usuario.type(screen.getByLabelText("Peça ou serviço"), "parafuso raro{Enter}");

    expect(await screen.findByText(/Não achei preço confiável/)).toBeInTheDocument();
  });

  it("texto curto demais não busca", async () => {
    const { usuario, cliente } = abrir(() => Promise.resolve(resultado([])));

    await usuario.type(screen.getByLabelText("Peça ou serviço"), " x {Enter}");

    expect(cliente.precos).not.toHaveBeenCalled();
  });

  it.each([
    [new ErroApi(429, "Você chegou no limite de 10 consultas de preço por dia da demo."), "Você chegou no limite"],
    [new TypeError("Failed to fetch"), FORA_DO_AR],
  ])("erro %s vira aviso", async (erro, aviso) => {
    const { usuario } = abrir(() => Promise.reject(erro));

    await usuario.type(screen.getByLabelText("Peça ou serviço"), "bateria{Enter}");

    expect(await screen.findByRole("alert")).toHaveTextContent(aviso);
  });

  it("enquanto busca avisa, e resposta ou erro de busca velha é ignorado", async () => {
    let soltar!: (r: ResultadoPrecos) => void;
    let falhar!: (e: Error) => void;
    const respostas = [
      new Promise<ResultadoPrecos>((resolve) => {
        soltar = resolve;
      }),
      new Promise<ResultadoPrecos>((_, reject) => {
        falhar = reject;
      }),
      Promise.resolve(resultado([FRASLE])),
    ];
    const { usuario } = abrir(() => respostas.shift()!);
    const campo = screen.getByLabelText("Peça ou serviço");

    await usuario.type(campo, "aa{Enter}");
    expect(screen.getByRole("status")).toHaveTextContent("Procurando o preço");
    await usuario.type(campo, "b{Enter}");
    await usuario.type(campo, "c{Enter}");
    expect(await screen.findByText("Faixa de preço · 1 loja")).toBeInTheDocument();

    soltar(resultado([COBREQ]));
    falhar(new Error("velha"));
    await Promise.resolve();

    expect(screen.queryByText("maturo.com.br")).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
