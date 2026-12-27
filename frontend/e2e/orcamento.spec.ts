import { expect, type Page, test } from "@playwright/test";

/** Conferir orçamento no navegador de verdade, com a API de mentira (nada sai da máquina). */

// PNG de 2x2 de verdade: o navegador precisa abrir e regravar em JPEG
const FOTO = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAIAAAACCAIAAAD91JpzAAAAFklEQVR4nGP8z8DAwMDAxMDAwMDAAAANHQEDasKb6QAAAABJRU5ErkJggg==",
  "base64",
);

const LIDO = {
  e_orcamento: true,
  itens: [
    { descricao: "Jogo pastilha freio dianteira", tipo: "peca", quantidade: 1, valor_total: 189.9 },
    { descricao: "Disco de freio dianteiro", tipo: "peca", quantidade: 2, valor_total: 330 },
    { descricao: "Mão de obra troca pastilha e disco", tipo: "mao_de_obra", quantidade: 1, valor_total: 180 },
  ],
  total: 699.9,
  oficina: "Auto Mecânica Serra Verde",
  cidade: "Garanhuns/PE",
  data: "2026-12-14",
};

const CONFERENCIA = {
  id: "b1",
  cidade: "Garanhuns/PE",
  acima: 1,
  aviso: "Comparação de referência, não é laudo: oficina, marca da peça e garantia mudam o preço.",
  itens: [
    {
      ...LIDO.itens[0],
      valor_unitario: 189.9,
      veredito: "acima",
      referencia: { fonte: "cidade", minimo: 110, maximo: 140, amostras: 6 },
    },
    {
      ...LIDO.itens[1],
      valor_unitario: 165,
      veredito: "dentro",
      referencia: { fonte: "internet", minimo: 150, maximo: 210, amostras: 4 },
    },
    { ...LIDO.itens[2], valor_unitario: 180, veredito: "sem_base", referencia: null },
  ],
};

async function apiFalsa(page: Page) {
  const pedidos: { tipo: string | null; tamanho: number; corpo: string }[] = [];
  await page.route("**/api/sessao", (route) =>
    route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ token: "tk-de-teste-1234567890-abcdefghij" }) }),
  );
  await page.route("**/api/conversas", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: "[]" }),
  );
  await page.route("**/api/orcamentos/leitura", (route) => {
    const corpo = route.request().postDataBuffer();
    pedidos.push({ tipo: route.request().headers()["content-type"] ?? null, tamanho: corpo?.length ?? 0, corpo: "" });
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(LIDO) });
  });
  await page.route("**/api/orcamentos", (route) => {
    pedidos.push({ tipo: route.request().headers()["content-type"] ?? null, tamanho: 0, corpo: route.request().postData() ?? "" });
    return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify(CONFERENCIA) });
  });
  return pedidos;
}

test("da foto até a comparação, passando pela conferência", async ({ page }, info) => {
  const pedidos = await apiFalsa(page);
  await page.goto("/");

  await page.getByRole("button", { name: /Conferir orçamento/ }).click();
  await expect(page.getByRole("heading", { name: "Conferir orçamento" })).toBeVisible({ timeout: 15_000 });
  await expect(page).toHaveURL(/\?tela=orcamento$/);
  await expect(page.getByText(/cobre teu nome, CPF, telefone e placa/)).toBeVisible();
  await page.screenshot({ path: info.outputPath("0-inicio.png") });

  await page.getByLabel("Foto da galeria").setInputFiles({ name: "orcamento.png", mimeType: "image/png", buffer: FOTO });

  await expect(page.getByLabel("Item 1", { exact: true })).toHaveValue("Jogo pastilha freio dianteira");
  // A foto foi regravada em JPEG no aparelho antes de sair
  expect(pedidos[0]?.tipo).toBe("image/jpeg");
  expect(pedidos[0]?.tamanho).toBeGreaterThan(0);
  await expect(page.getByText("Soma dos itens: R$ 699,90")).toBeVisible();
  await page.screenshot({ path: info.outputPath("1-conferir.png"), fullPage: true });

  await page.getByLabel("Carro (opcional)").fill("Fiat Uno 2012");
  await page.getByRole("button", { name: "Comparar preços" }).click();

  await expect(page.getByText("1 item está acima do normal.")).toBeVisible();
  const enviado = JSON.parse(pedidos[1]?.corpo ?? "{}") as { cidade: string; carro: string; itens: unknown[] };
  expect([enviado.cidade, enviado.carro, enviado.itens.length]).toEqual(["Garanhuns/PE", "Fiat Uno 2012", 3]);
  const itens = page.getByRole("list", { name: "Itens comparados" }).getByRole("listitem");
  await expect(itens.nth(0)).toContainText("Acima do normal");
  await expect(itens.nth(0)).toContainText("R$ 110,00 a R$ 140,00");
  await expect(itens.nth(2)).toContainText("Sem base pra comparar");
  await page.screenshot({ path: info.outputPath("2-resultado.png"), fullPage: true });

  // Nada fica para fora da tela no celular
  const larguras = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  expect(larguras[0]).toBeLessThanOrEqual(larguras[1] ?? 0);
});
