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

export const IconeCasa = () => (
  <Icone>
    <path d="M4 11l8-7 8 7v9h-5v-6H9v6H4z" />
  </Icone>
);

export const IconeBusca = () => (
  <Icone>
    <circle cx="10.5" cy="10.5" r="6.5" />
    <path d="M15.5 15.5L21 21" />
  </Icone>
);

export const IconeLivro = () => (
  <Icone>
    <path d="M12 6.5C10 5 7 4.5 3 4.5v14c4 0 7 .5 9 2 2-1.5 5-2 9-2v-14c-4 0-7 .5-9 2zM12 6.5v14" />
  </Icone>
);

export const IconeMapa = () => (
  <Icone>
    <path d="M12 21.5c-4.5-4.5-7-8-7-11.5a7 7 0 0 1 14 0c0 3.5-2.5 7-7 11.5z" />
    <circle cx="12" cy="10" r="2.6" />
  </Icone>
);

export const IconeSeta = () => (
  <Icone>
    <path d="M5 12h14M13 6l6 6-6 6" />
  </Icone>
);

export const IconeVoltar = () => (
  <Icone>
    <path d="M19 12H5M11 6l-6 6 6 6" />
  </Icone>
);

export const IconeMira = () => (
  <Icone>
    <circle cx="12" cy="12" r="7" />
    <circle cx="12" cy="12" r="2" />
    <path d="M12 2v3M12 19v3M2 12h3M19 12h3" />
  </Icone>
);

export const IconeCamera = () => (
  <Icone>
    <path d="M4 8h3l2-2.5h6L17 8h3v11H4z" />
    <circle cx="12" cy="13.2" r="3.4" />
  </Icone>
);

export const IconeRecibo = () => (
  <Icone>
    <path d="M6 3.5h12v17l-2-1.4-2 1.4-2-1.4-2 1.4-2-1.4-2 1.4z" />
    <path d="M9 8.5h6M9 12h6M9 15.5h3" />
  </Icone>
);
