import { Carrinho } from "./Carrinho";

export const EXEMPLOS = [
  "Tá saindo um chiado quando eu freio",
  "A luz do óleo acendeu no painel",
  "O carro esquenta parado no trânsito",
  "Bate seco na roda quando passo em buraco",
];

export function Inicio({ onExemplo }: Readonly<{ onExemplo: (texto: string) => void }>) {
  return (
    <section className="inicio">
      <Carrinho className="carrinho-grande" />
      <h1>O que o carro tá fazendo?</h1>
      <p className="inicio-sub">
        Descreve o barulho, a luz ou o cheiro. Eu te ajudo a entender o que pode ser e se dá pra
        rodar até a oficina.
      </p>
      <ul className="exemplos" aria-label="Exemplos">
        {EXEMPLOS.map((exemplo) => (
          <li key={exemplo}>
            <button type="button" className="exemplo" onClick={() => { onExemplo(exemplo); }}>
              {exemplo}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
