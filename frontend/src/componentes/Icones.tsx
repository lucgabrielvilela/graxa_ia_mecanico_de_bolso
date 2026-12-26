import type { ReactNode } from "react";

/** Ícones de traço, desenhados à mão no mesmo grid de 24. */

function Icone({ children }: Readonly<{ children: ReactNode }>) {
  return (
    <svg
      viewBox="0 0 24 24"
      className="icone"
      aria-hidden="true"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {children}
    </svg>
  );
}

export const IconeEnviar = () => (
  <Icone>
    <path d="M12 19V5M6 11l6-6 6 6" />
  </Icone>
);

export const IconeMais = () => (
  <Icone>
    <path d="M12 5v14M5 12h14" />
  </Icone>
);

export const IconeMenu = () => (
  <Icone>
    <path d="M4 7h16M4 12h10M4 17h16" />
  </Icone>
);

export const IconeFechar = () => (
  <Icone>
    <path d="M6 6l12 12M18 6L6 18" />
  </Icone>
);

export const IconeChave = () => (
  <Icone>
    <path d="M14.7 6.3a4 4 0 0 0 5 5L21 13l-3 3-1.3-1.3a4 4 0 0 0-5-5L4 18l2 2 7.7-7.7" />
  </Icone>
);

export const IconeLixeira = () => (
  <Icone>
    <path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13" />
  </Icone>
);

export const IconeAlerta = () => (
  <Icone>
    <path d="M12 3l10 18H2L12 3z" />
    <path d="M12 10v5M12 18v.01" />
  </Icone>
);
