import carro from "../carro/carro.webp";

interface Props {
  /** Rodas girando sem parar; quem viaja de uma tela pra outra controla as rodas por fora. */
  andando?: boolean;
  className?: string;
}

/**
 * O esportivo cinza, renderizado em 3D (a cena e o renderizador ficam em carro3d/).
 * As rodas são tiras de quadros por cima da imagem: 12 posições e, no fim, a borrada de velocidade.
 */
export function Esportivo({ andando = false, className = "" }: Readonly<Props>) {
  return (
    <div className={`esportivo ${andando ? "andando" : ""} ${className}`} role="img" aria-label="Carro esportivo cinza">
      <img src={carro} alt="" width={1300} height={540} draggable={false} />
      <span className="roda roda-tras" />
      <span className="roda roda-frente" />
      <span className="roda roda-tras borrada" />
      <span className="roda roda-frente borrada" />
      <span className="leds-apagados" />
      <span className="farois" />
      <span className="pisca" />
    </div>
  );
}
