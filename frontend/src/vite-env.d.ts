/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** URL do backend em produção (Render). Vazio em dev: o proxy do Vite resolve. */
  readonly VITE_API_URL?: string;
}
