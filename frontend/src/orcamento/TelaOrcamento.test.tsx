import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ErroApi, FORA_DO_AR } from "../api/cliente";
import type { Conferencia, OrcamentoConfirmado, OrcamentoLido } from "../api/tipos";
import TelaOrcamento, { NAO_ABRIU, numero } from "./TelaOrcamento";

const LIDO: OrcamentoLido = {
  itens: [
    { descricao: "Pastilha de freio", tipo: "peca", quantidade: 1, valor_total: 189.9 },
    { descricao: "Disco de freio", tipo: "peca", quantidade: 2, valor_total: 330 },
  ],
  total: 519.9,
  oficina: "Serra Verde",
  cidade: "Garanhuns/PE",
  data: "2026-12-14",
};

const CONFERENCIA: Conferencia = {
  cidade: "Garanhuns/PE",
  acima: 1,
  aviso: "Não é laudo.",
  itens: [
    {
      descricao: "Pastilha de freio",
      tipo: "peca",
      quantidade: 1,
      valor_total: 189.9,
      valor_unitario: 189.9,
      veredito: "acima",
      referencia: { fonte: "cidade", minimo: 100, maximo: 130, amostras: 5 },
    },
    {
      descricao: "Disco de freio",
      tipo: "peca",
      quantidade: 2,
      valor_total: 330,
      valor_unitario: 165,
      veredito: "dentro",
      referencia: { fonte: "internet", minimo: 150, maximo: 200, amostras: 3 },
    },
    {
      descricao: "Mão de obra",
      tipo: "mao_de_obra",
      quantidade: 1,
      valor_total: 180,
      valor_unitario: 180,
      veredito: "sem_base",
      referencia: null,
    },
  ],
};

const FOTO = new File(["jpeg"], "orcamento.jpg", { type: "image/jpeg" });

function abrir({
  ler = () => Promise.resolve(LIDO),
  conferir = () => Promise.resolve(CONFERENCIA),
  reduzir = (f: Blob) => Promise.resolve(f),
}: {
  ler?: (foto: Blob) => Promise<OrcamentoLido>;
  conferir?: (o: OrcamentoConfirmado) => Promise<Conferencia>;
  reduzir?: (f: Blob) => Promise<Blob>;
} = {}) {
  const cliente = { lerOrcamento: vi.fn(ler), conferirOrcamento: vi.fn(conferir) };
  const onVoltar = vi.fn();
  const onExpert = vi.fn();
  render(<TelaOrcamento cliente={cliente} onVoltar={onVoltar} onExpert={onExpert} reduzir={reduzir} />);
  return { usuario: userEvent.setup(), cliente, onVoltar, onExpert };
}

describe("tela de conferir orçamento", () => {
  it("entende valor do jeito que a gente escreve", () => {
    expect(numero("189,90")).toBe(189.9);
    expect(numero("R$ 1.234,5")).toBe(1234.5);
    expect(numero("189.9")).toBe(189.9);
    expect(numero(" 2 ")).toBe(2);
    expect(numero("abc")).toBeNaN();
    expect(numero("")).toBeNaN();
  });

  it("começa pedindo pra cobrir os dados, com câmera e galeria", async () => {
    const { usuario, onVoltar } = abrir();

    expect(screen.getByRole("heading", { name: "Conferir orçamento" })).toBeInTheDocument();
    expect(screen.getByText(/cobre teu nome, CPF, telefone e placa/u)).toBeInTheDocument();
    expect(screen.getByLabelText("Foto pela câmera")).toHaveAttribute("capture", "environment");
    expect(screen.getByLabelText("Foto da galeria")).toHaveAttribute("accept", "image/jpeg,image/png,image/webp");
    const clique = vi.spyOn(HTMLInputElement.prototype, "click").mockImplementation(() => undefined);
    await usuario.click(screen.getByRole("button", { name: "Tirar foto" }));
    await usuario.click(screen.getByRole("button", { name: "Escolher da galeria" }));
    expect(clique).toHaveBeenCalledTimes(2);
    clique.mockRestore();
    await usuario.click(screen.getByRole("button", { name: "Voltar ao menu" }));

    expect(onVoltar).toHaveBeenCalledOnce();
  });

  it("lê a foto, deixa conferir e corrigir, e mostra a comparação", async () => {
    const reduzida = new Blob(["menor"], { type: "image/jpeg" });
    const { usuario, cliente, onExpert } = abrir({ reduzir: () => Promise.resolve(reduzida) });

    await usuario.upload(screen.getByLabelText("Foto da galeria"), FOTO);

    expect(cliente.lerOrcamento).toHaveBeenCalledWith(reduzida);
    expect(await screen.findByLabelText("Item 1")).toHaveValue("Pastilha de freio");
    expect(screen.getByLabelText("Valor do item 2")).toHaveValue("330,00");
    expect(screen.getByLabelText("Cidade")).toHaveValue("Garanhuns/PE");
    expect(screen.getByText("Soma dos itens: R$ 519,90")).toBeInTheDocument();

    // Corrige um valor, apaga uma linha errada e inclui a mão de obra que a IA não leu
    await usuario.clear(screen.getByLabelText("Valor do item 1"));
    await usuario.type(screen.getByLabelText("Valor do item 1"), "189,90");
    await usuario.click(screen.getByRole("button", { name: "Incluir item" }));
    const comparar = screen.getByRole("button", { name: "Comparar preços" });
    expect(comparar).toBeDisabled(); // a linha nova está vazia
    await usuario.type(screen.getByLabelText("Item 3"), "Mão de obra");
    await usuario.selectOptions(screen.getByLabelText("Tipo do item 3"), "mao_de_obra");
    await usuario.type(screen.getByLabelText("Valor do item 3"), "180");
    await usuario.type(screen.getByLabelText("Carro (opcional)"), "Uno 2012");
    await usuario.clear(screen.getByLabelText("Oficina"));
    await usuario.click(comparar);

    expect(cliente.conferirOrcamento).toHaveBeenCalledWith({
      cidade: "Garanhuns/PE",
      oficina: null,
      data: "2026-12-14",
      carro: "Uno 2012",
      itens: [
        { descricao: "Pastilha de freio", tipo: "peca", quantidade: 1, valor_total: 189.9 },
        { descricao: "Disco de freio", tipo: "peca", quantidade: 2, valor_total: 330 },
        { descricao: "Mão de obra", tipo: "mao_de_obra", quantidade: 1, valor_total: 180 },
      ],
    });
    expect(await screen.findByText("1 item está acima do normal.")).toBeInTheDocument();
    const itens = within(screen.getByRole("list", { name: "Itens comparados" })).getAllByRole("listitem");
    expect(itens[0]).toHaveTextContent("Acima do normal");
    expect(itens[0]).toHaveTextContent("Normal na cidade (5 orçamentos): R$ 100,00 a R$ 130,00");
    expect(itens[1]).toHaveTextContent("em lojas da internet (3 lojas, sem mão de obra): R$ 150,00 a R$ 200,00 cada");
    expect(itens[2]).toHaveTextContent("Sem base pra comparar");
    expect(itens[2]).toHaveTextContent("Ainda sem orçamentos parecidos");
    expect(screen.getByText("Não é laudo.")).toBeInTheDocument();

    await usuario.click(screen.getByRole("button", { name: "Pergunta pro expert" }));
    expect(onExpert).toHaveBeenCalledOnce();
    await usuario.click(screen.getByRole("button", { name: "Conferir outro" }));
    expect(screen.getByRole("button", { name: "Tirar foto" })).toBeInTheDocument();
  });

  it("apagar linha e resumo sem nada acima", async () => {
    const tudoCerto: Conferencia = { ...CONFERENCIA, acima: 0, itens: [] };
    const { usuario, cliente } = abrir({ conferir: () => Promise.resolve(tudoCerto) });
    await usuario.upload(screen.getByLabelText("Foto pela câmera"), FOTO);

    await usuario.click(await screen.findByRole("button", { name: "Apagar item 2" }));
    await usuario.clear(screen.getByLabelText("Quantidade do item 1"));
    await usuario.type(screen.getByLabelText("Quantidade do item 1"), "2");
    await usuario.click(screen.getByRole("button", { name: "Comparar preços" }));

    expect(cliente.conferirOrcamento.mock.calls[0]?.[0].itens).toEqual([
      { descricao: "Pastilha de freio", tipo: "peca", quantidade: 2, valor_total: 189.9 },
    ]);
    expect(await screen.findByText("Nenhum item acima do normal.")).toBeInTheDocument();
  });

  it("sem cidade não compara; mais de um acima fala no plural", async () => {
    const doisAcima: Conferencia = { ...CONFERENCIA, acima: 2 };
    const { usuario } = abrir({
      ler: () => Promise.resolve({ ...LIDO, cidade: null, oficina: null }),
      conferir: () => Promise.resolve(doisAcima),
    });
    await usuario.upload(screen.getByLabelText("Foto da galeria"), FOTO);

    const comparar = await screen.findByRole("button", { name: "Comparar preços" });
    expect(comparar).toBeDisabled();
    await usuario.type(screen.getByLabelText("Cidade"), "Recife");
    await usuario.click(comparar);

    expect(await screen.findByText("2 itens estão acima do normal.")).toBeInTheDocument();
  });

  it("foto que não abre, erro da leitura e erro da comparação", async () => {
    const falhar = vi.fn<(f: Blob) => Promise<Blob>>(() => Promise.reject(new Error("x")));
    const { usuario, cliente } = abrir({
      reduzir: falhar,
      ler: () => Promise.reject(new ErroApi(422, "Essa foto não parece um orçamento.")),
      conferir: () => Promise.reject(new Error("rede")),
    });

    await usuario.upload(screen.getByLabelText("Foto da galeria"), FOTO);
    expect(await screen.findByRole("alert")).toHaveTextContent(NAO_ABRIU);
    expect(cliente.lerOrcamento).not.toHaveBeenCalled();

    falhar.mockImplementation((f) => Promise.resolve(f));
    await usuario.upload(screen.getByLabelText("Foto da galeria"), FOTO);
    expect(await screen.findByRole("alert")).toHaveTextContent("Essa foto não parece um orçamento.");

    cliente.lerOrcamento.mockImplementation(() => Promise.reject(new Error("rede")));
    await usuario.upload(screen.getByLabelText("Foto da galeria"), FOTO);
    expect(await screen.findByRole("alert")).toHaveTextContent(FORA_DO_AR);

    cliente.lerOrcamento.mockImplementation(() => Promise.resolve(LIDO));
    await usuario.upload(screen.getByLabelText("Foto da galeria"), FOTO);
    await usuario.click(await screen.findByRole("button", { name: "Comparar preços" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(FORA_DO_AR);
    expect(screen.getByLabelText("Item 1")).toBeInTheDocument();

    cliente.conferirOrcamento.mockImplementation(() => Promise.reject(new ErroApi(429, "Limite do dia.")));
    await usuario.click(screen.getByRole("button", { name: "Comparar preços" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Limite do dia.");
  });

  it("escolher e cancelar não faz nada", async () => {
    const { usuario, cliente } = abrir();

    await usuario.upload(screen.getByLabelText("Foto da galeria"), []);

    expect(cliente.lerOrcamento).not.toHaveBeenCalled();
  });
});
