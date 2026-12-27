import { expect, test } from "@playwright/test";

/** Política de privacidade e "apagar meus dados", com a API de mentira. */
test("do rodapé do menu até apagar os dados", async ({ page }, info) => {
  let apagou = false;
  await page.route("**/api/sessao", (route) => {
    if (route.request().method() === "DELETE") {
      apagou = true;
      return route.fulfill({ status: 204 });
    }
    return route.fulfill({ status: 201, contentType: "application/json", body: JSON.stringify({ token: "tk-de-teste-1234567890-abcdefghij" }) });
  });
  await page.route("**/api/conversas", (route) => route.fulfill({ status: 200, contentType: "application/json", body: "[]" }));
  await page.goto("/");

  await page.getByRole("button", { name: "Privacidade" }).click();
  await expect(page.getByRole("heading", { name: "Privacidade" })).toBeVisible({ timeout: 15_000 });
  await page.screenshot({ path: info.outputPath("0-politica.png"), fullPage: true });

  await page.getByRole("button", { name: "Apagar meus dados" }).click();
  await page.getByRole("button", { name: "Sim, apagar tudo" }).click();
  await expect(page.getByRole("status")).toContainText("foram apagados");
  expect(apagou).toBe(true);

  const larguras = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  expect(larguras[0]).toBeLessThanOrEqual(larguras[1] ?? 0);
});
