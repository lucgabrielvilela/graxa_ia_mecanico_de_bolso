import { type KeyboardEvent, useState } from "react";

import { Esportivo } from "./Esportivo";
import { IconeEnviar } from "./Icones";

export const MAX_MENSAGEM = 1000;

interface Props {
  ocupado: boolean;
  respondendoPergunta: boolean;
  /** Com a conversa começada, o carro fica estacionado em cima da barra. */
  comCarro: boolean;
  onDigitar: () => void;
  onEnviar: (texto: string) => void;
}

export function Composer({ ocupado, respondendoPergunta, comCarro, onDigitar, onEnviar }: Readonly<Props>) {
  const [texto, setTexto] = useState("");
  const vazio = texto.trim() === "";

  function enviar() {
    if (vazio || ocupado) return;
    onEnviar(texto);
    setTexto("");
  }

  function aoTeclar(evento: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter manda; Shift+Enter quebra a linha
    if (evento.key === "Enter" && !evento.shiftKey && !evento.nativeEvent.isComposing) {
      evento.preventDefault();
      enviar();
    }
  }

  return (
    <form
      className="composer"
      onSubmit={(evento) => {
        evento.preventDefault();
        enviar();
      }}
    >
      {comCarro && (
        <div className="vaga">
          <Esportivo />
        </div>
      )}
      <div className="composer-caixa">
        <label htmlFor="mensagem" className="so-leitor">
          Mensagem
        </label>
        <textarea
          id="mensagem"
          rows={1}
          maxLength={MAX_MENSAGEM}
          placeholder={
            respondendoPergunta
              ? "Responde do seu jeito ou escolhe uma opção"
              : "Conta o que o carro está fazendo…"
          }
          value={texto}
          onChange={(evento) => {
            setTexto(evento.target.value);
            onDigitar();
          }}
          onKeyDown={aoTeclar}
        />
        <button type="submit" className="enviar" disabled={vazio || ocupado} aria-label="Enviar">
          <IconeEnviar />
        </button>
      </div>
      <p className="rodape">O Graxa.ia orienta, mas quem bate o martelo é o mecânico.</p>
    </form>
  );
}
