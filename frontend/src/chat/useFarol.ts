import { useCallback, useEffect, useRef, useState } from "react";

import { podeViajar } from "../animar";

/** Quem digita rápido não vira estroboscópio: no máximo umas 3 piscadas por segundo. */
const ENTRE_TROCAS = 170;
const PAROU_DE_DIGITAR = 700;

/** O farol apaga e acende conforme a pessoa digita, e volta a ficar aceso quando ela para. */
export function useFarol() {
  const [apagado, setApagado] = useState(false);
  const ultima = useRef(-Infinity);
  const espera = useRef<ReturnType<typeof setTimeout>>(undefined);

  const aoDigitar = useCallback(() => {
    if (!podeViajar()) return;
    clearTimeout(espera.current);
    espera.current = setTimeout(() => {
      setApagado(false);
    }, PAROU_DE_DIGITAR);
    const agora = performance.now();
    if (agora - ultima.current < ENTRE_TROCAS) return;
    ultima.current = agora;
    setApagado((a) => !a);
  }, []);

  useEffect(
    () => () => {
      clearTimeout(espera.current);
    },
    [],
  );

  return { apagado, aoDigitar };
}
