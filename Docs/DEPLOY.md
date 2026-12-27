# Deploy e rollback

A demo roda em três serviços grátis:

| Parte | Onde | Como sobe |
| --- | --- | --- |
| Banco (Postgres + pgvector) | Neon | criado uma vez à mão |
| API (FastAPI + agente) | Render | `render.yaml`, a cada merge na main com o CI verde |
| Site (React PWA) | Vercel | `frontend/vercel.json`, a cada merge na main |

## Primeira vez

1. **Neon:** crie o projeto e copie a connection string (`postgresql://...?sslmode=require&channel_binding=require`). Ela pode ir assim mesmo pra `DATABASE_URL`: o backend troca o esquema para o asyncpg e passa o SSL do jeito que ele aceita (`url_do_asyncpg`). A extensão pgvector é criada pela primeira migração.
2. **Render:** New > Blueprint > este repositório. Ele lê o `render.yaml` e pede as variáveis marcadas com `sync: false`:
   - `DATABASE_URL`: a do Neon;
   - `GEMINI_API_KEY`: a chave reservada para produção;
   - `TAVILY_API_KEY`;
   - `CORS_ORIGENS`: `["https://<seu-site>.vercel.app"]`;
   - `SENTRY_DSN`, `LANGFUSE_PUBLIC_KEY` e `LANGFUSE_SECRET_KEY`: opcionais.

   No boot, o container aplica as migrações (`alembic upgrade head`) e atualiza a base do RAG. Se a migração falhar, a versão nova não sobe e a anterior continua no ar.
3. **Vercel:** importe o repositório com *Root Directory* `frontend`. Variável `VITE_API_URL` = URL do Render (`https://graxa-ia-api.onrender.com`). O `vercel.json` já traz os cabeçalhos de segurança e a CSP libera `*.onrender.com`.
4. **GitHub:** em Settings > Secrets and variables > Actions > Variables, crie `BACKEND_URL` com a URL do Render. O workflow *Manter a demo acordada* passa a pingar `/health` a cada 14 minutos, e o Render não dorme.
5. **Limpeza:** em Secrets, crie `DATABASE_URL_PRODUCAO` com a mesma URL do Neon. O workflow *Limpeza do banco* roda toda madrugada (`scripts.limpar_banco`): apaga contadores de uso de mais de uma semana, respostas vencidas do OpenStreetMap e do Tavily e contas sem uso há mais de 30 dias (`DIAS_CONTA_PARADA`), com tudo o que é delas. Dá pra rodar na mão pela aba Actions.

Conferência rápida depois do deploy:

```sh
curl https://graxa-ia-api.onrender.com/health   # {"status":"ok"}
curl https://graxa-ia-api.onrender.com/ready    # {"status":"ok","database":"ok"}
```

## Rollback

O que vai pro ar é sempre um commit da main que passou no CI. Para voltar:

- **API (Render):** no serviço, aba *Events*, escolha o deploy anterior e clique em *Rollback*. Ele volta a imagem antiga em menos de um minuto. Enquanto isso, desligue o *Auto-Deploy* para o próximo merge não subir por cima.
- **Site (Vercel):** aba *Deployments*, escolha o anterior, menu `...` > *Instant Rollback*. Não refaz o build.
- **Banco (Neon):** as migrações só acrescentam (tabela ou coluna nova), então a API antiga continua funcionando com o banco novo, e o rollback da API não precisa mexer no banco. Se um dado for estragado, o Neon restaura o banco em um ponto do tempo (*Restore*, dentro da janela de histórico do plano grátis) ou cria uma branch a partir dele para conferir antes.
- **Corrigir de verdade:** depois do rollback, a correção segue o caminho normal: branch, PR, CI e Sonar verdes, merge. Nada de push direto na main.

## Se a cota do Gemini acabar

Os limites por conta, por IP e globais seguram a cota grátis. Se mesmo assim ela acabar, o chat responde com um aviso amigável de que volta amanhã, e o resto (oficinas, busca de preço) continua funcionando. O README tem o GIF da demo para quem chegar nessa hora.
