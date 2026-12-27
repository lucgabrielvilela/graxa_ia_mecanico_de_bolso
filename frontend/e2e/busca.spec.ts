import { expect, type Page, test } from "@playwright/test";

/** Busca de preço no navegador de verdade, com a API de mentira (nada sai da máquina). */

const PRECOS = {
  consulta: "preço pastilha de freio dianteira Fiat Uno 2012",
  minimo: 32.86,
  maximo: 103.63,
  aviso: "Preços achados em lojas na internet, sem frete nem mão de obra. Na sua cidade pode ser diferente: peça orçamento em mais de um lugar.",
  ofertas: [
    {
      titulo: "Pastilha de Freio Dianteiro Acdelco - Fiat Uno / Punto - Pastilha com sensor e muito texto no título",
      loja: "metropecaspr.com.br",
      url: "https://www.metropecaspr.com.br/pastilha",
      preco: 32.86,
    },
    {
      titulo: "Pastilha Freio Dianteira Cobreq para Fiat Uno",
      loja: "maturo.com.br",
      url: "https://www.maturo.com.br/pastilha",
      preco: 67.03,
    },
    {
      titulo: "Pastilha de Freio Dianteira para Fiat Uno - Fras-le - PD/87",
      loja: "karhub.com.br",
      url: "https://www.karhub.com.br/p/pastilha",
      preco: 103.63,
    },
  ],
};

async function apiFalsa(page: Page) {
  const pedidos: string[] = [];
  await page.route("**/api/sessao", (route) =>
    route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ token: "tk-de-teste-1234567890-abcdefghij" }) }),
  );
  await page.route("**/api/conversas", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: "[]" }),
  );
  await page.route("**/api/precos?*", (route) => {
    pedidos.push(route.request().url());
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(PRECOS) });
  });
  return pedidos;
}

test("do menu até a faixa de preço com a fonte de cada valor", async ({ page }, info) => {
  const pedidos = await apiFalsa(page);
  await page.goto("/");

  await page.getByRole("button", { name: /Busca/ }).click();
  // A tela baixa sob demanda: no servidor de dev, a primeira vez pode demorar
  await expect(page.getByRole("heading", { name: "Busca de preço" })).toBeVisible({ timeout: 15_000 });
  await expect(page).toHaveURL(/\?tela=busca$/);
  await page.screenshot({ path: info.outputPath("0-inicio.png") });

  await page.getByLabel("Peça ou serviço").fill("pastilha de freio dianteira");
  await page.getByLabel("Carro (opcional)").fill("Fiat Uno 2012");
  await page.getByRole("button", { name: "Buscar", exact: true }).click();

  await expect(page.getByText("R$ 32,86 a R$ 103,63")).toBeVisible();
  const url = new URL(pedidos[0] ?? "");
  expect(url.searchParams.get("item")).toBe("pastilha de freio dianteira");
  expect(url.searchParams.get("carro")).toBe("Fiat Uno 2012");
  const ofertas = page.getByRole("list", { name: "De onde veio cada preço" }).getByRole("listitem");
  await expect(ofertas).toHaveCount(3);
  await expect(ofertas.first().getByRole("link", { name: "Ver na loja" })).toHaveAttribute(
    "href",
    "https://www.metropecaspr.com.br/pastilha",
  );
  await page.screenshot({ path: info.outputPath("1-resultado.png"), fullPage: true });

  // Título comprido não estoura a tela, nem no celular
  const sobra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(sobra).toBeLessThanOrEqual(0);
});

test("um exemplo já busca", async ({ page }) => {
  const pedidos = await apiFalsa(page);
  await page.goto("/?tela=busca");

  await page.getByRole("button", { name: "Bateria 60Ah" }).click({ timeout: 15_000 });

  await expect(page.getByText("Faixa de preço · 3 lojas")).toBeVisible();
  expect(new URL(pedidos[0] ?? "").searchParams.get("item")).toBe("Bateria 60Ah");
});
