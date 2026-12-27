/** Lado maior da foto que vai pro servidor: dá pra ler o orçamento e fica bem abaixo de 5 MB. */
export const LADO_MAXIMO = 1600;
const QUALIDADE = 0.85;

/** Medidas novas, mantendo a proporção. Foto pequena fica como está. */
export function medidas(largura: number, altura: number, maximo = LADO_MAXIMO): { largura: number; altura: number } {
  const escala = Math.min(1, maximo / Math.max(largura, altura));
  return { largura: Math.round(largura * escala), altura: Math.round(altura * escala) };
}

/**
 * Reduz a foto no aparelho e regrava em JPEG antes de mandar.
 * Além de pesar menos, a regravação tira os metadados da câmera (GPS, modelo do celular).
 */
export async function reduzirFoto(arquivo: Blob): Promise<Blob> {
  const imagem = await createImageBitmap(arquivo, { imageOrientation: "from-image" });
  const { largura, altura } = medidas(imagem.width, imagem.height);
  const tela = document.createElement("canvas");
  tela.width = largura;
  tela.height = altura;
  const contexto = tela.getContext("2d");
  if (!contexto) throw new Error("Sem canvas");
  contexto.drawImage(imagem, 0, 0, largura, altura);
  imagem.close();
  return new Promise((resolver, rejeitar) => {
    tela.toBlob(
      (blob) => {
        if (blob) resolver(blob);
        else rejeitar(new Error("Não deu pra gravar a foto"));
      },
      "image/jpeg",
      QUALIDADE,
    );
  });
}
