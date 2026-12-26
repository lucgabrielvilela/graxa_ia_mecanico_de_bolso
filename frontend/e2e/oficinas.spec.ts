import { expect, type Page, test } from "@playwright/test";

/** Oficinas perto no navegador de verdade, com a API e os mapas de mentira (nada sai da máquina). */

const GARANHUNS = { latitude: -8.8906, longitude: -36.4931 };

test.use({ geolocation: GARANHUNS, permissions: ["geolocation"] });

const OFICINAS = {
  lugar: "Boa Vista, Garanhuns",
  raio_m: 5000,
  oficinas: [
    {
      id: "node/4658430191",
      nome: "Oficina São Domingos",
      tipo: "oficina",
      lat: -8.8955,
      lon: -36.4925,
      distancia: "650 m",
      distancia_m: 650,
      endereco: "Rua São Domingos, Boa Vista, Garanhuns",
      telefone: "+55 87 3761-0000",
      horario: "Mo-Fr 08:00-18:00; Sa 08:00-12:00",
      link: "https://www.openstreetmap.org/node/4658430191",
    },
    {
      id: "node/5938027185",
      nome: "Xavier Autotech",
      tipo: "oficina",
      lat: -8.8823,
      lon: -36.4999,
      distancia: "1,2 km",
      distancia_m: 1200,
      endereco: "BR 423 pista local",
      telefone: null,
      horario: null,
      link: "https://www.openstreetmap.org/node/5938027185",
    },
    {
      id: "way/843550113",
      nome: "Oficina sem nome no mapa",
      tipo: "borracharia",
      lat: -8.9101,
      lon: -36.4862,
      distancia: "2,4 km",
      distancia_m: 2400,
      endereco: null,
      telefone: null,
      horario: null,
      link: "https://www.openstreetmap.org/way/843550113",
    },
  ],
  credito: "Dados do mapa © colaboradores do OpenStreetMap",
};

// Um quadrado cinza no lugar de cada pedaço do mapa
const AZULEJO = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+M8AAAMBAQAY3Y2wAAAAAElFTkSuQmCC",
  "base64",
);

async function apiFalsa(page: Page) {
  const pedidos: string[] = [];
  await page.route("https://tile.openstreetmap.org/**", (route) =>
    route.fulfill({ status: 200, contentType: "image/png", body: AZULEJO }),
  );
  await page.route("**/api/sessao", (route) =>
    route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ token: "tk-de-teste-1234567890-abcdefghij" }) }),
  );
  await page.route("**/api/conversas", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: "[]" }),
  );
  await page.route("**/api/oficinas?*", (route) => {
    pedidos.push(route.request().url());
    return route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(OFICINAS) });
  });
  return pedidos;
}

test("do menu até a oficina no mapa, pela localização", async ({ page }, info) => {
  const pedidos = await apiFalsa(page);
  await page.goto("/");

  await page.getByRole("button", { name: /Oficinas perto/ }).click();
  // A tela e o Leaflet baixam sob demanda: no servidor de dev, a primeira vez pode demorar
  await expect(page.getByRole("heading", { name: "Oficinas perto" })).toBeVisible({ timeout: 15_000 });
  await expect(page).toHaveURL(/\?tela=oficinas$/);
  await page.screenshot({ path: info.outputPath("0-inicio.png") });

  await page.getByRole("button", { name: "Usar minha localização" }).click();
  await expect(page.getByText("3 oficinas a até 5 km de Boa Vista, Garanhuns")).toBeVisible();
  expect(new URL(pedidos[0]).searchParams.get("lat")).toBe(String(GARANHUNS.latitude));

  const mapa = page.getByRole("region", { name: "Mapa das oficinas" });
  await expect(mapa.locator(".pino")).toHaveCount(3);
  await expect(mapa.locator(".pino-voce")).toHaveCount(1);
  await expect(mapa.getByRole("link", { name: "colaboradores do OpenStreetMap" })).toBeVisible();

  const primeira = page.getByRole("listitem").filter({ hasText: "Oficina São Domingos" });
  await expect(primeira.getByText("Horário: seg–sex 08:00–18:00 · sáb 08:00–12:00")).toBeVisible();
  await expect(primeira.getByRole("link", { name: "Ligar" })).toHaveAttribute("href", "tel:+558737610000");
  await page.screenshot({ path: info.outputPath("1-lista.png"), fullPage: true });

  // O pino 2 no mapa acende o cartão 2 da lista
  await mapa.locator(".pino", { hasText: "2" }).click();
  await expect(page.getByRole("button", { name: "Mostrar Xavier Autotech no mapa" })).toHaveAttribute("aria-pressed", "true");
  await expect(mapa.locator(".pino-ativo")).toHaveText("2");
  await page.screenshot({ path: info.outputPath("2-selecionada.png") });

  // Nada passa da largura da tela, nem no celular
  const sobra = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(sobra).toBeLessThanOrEqual(0);
});

test("pela cidade digitada", async ({ page }) => {
  const pedidos = await apiFalsa(page);
  await page.goto("/?tela=oficinas");

  await expect(page.getByLabel("Cidade ou bairro")).toBeVisible({ timeout: 15_000 });
  await page.getByLabel("Cidade ou bairro").fill("Garanhuns, PE");
  await page.getByLabel("Cidade ou bairro").press("Enter");

  await expect(page.getByRole("listitem")).toHaveCount(3);
  expect(new URL(pedidos[0]).searchParams.get("lugar")).toBe("Garanhuns, PE");
  await page.getByRole("button", { name: "Voltar ao menu" }).click();
  await expect(page.getByRole("heading", { name: "O que o carro precisa hoje?" })).toBeVisible();
});
