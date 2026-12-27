# Graxa.ia: requisitos e arquitetura

Dec 24, 2026 · @Gabriel

## Visão do produto

O Graxa.ia é um mecânico de bolso: um agente de IA que faz o papel de um amigo mecânico: entende o sintoma, diz o que pode ser, se é perigoso rodar, quanto deve custar e onde consertar. É pra quem está começando a vida sozinho, não entende de carro e não tem a quem perguntar.

O agente é o centro do produto. Um agente orquestrador conversa com o usuário e decide sozinho, a cada passo, se faz mais uma pergunta, consulta a base de conhecimento, busca preço, procura oficina ou lê a foto de um orçamento. Cada parte abaixo é uma ferramenta ou um subagente novo plugado nesse mesmo agente.

| Parte | O que entrega | O que o agente ganha |
| --- | --- | --- |
| 1. Chat de diagnóstico | Perguntas guiadas, causas prováveis explicadas, nível de risco, recomendação de mecânico | Orquestrador e um subagente só, o de diagnóstico, com RAG, avaliação de risco e memória do carro |
| 2. Oficinas e preço de peças | Oficinas bem avaliadas perto e faixa de preço da peça | Subagentes de preços e de oficinas, ferramentas de busca e mapa |
| 3. Base de preços por foto | Usuário manda foto do orçamento, o agente lê e alimenta uma base de preço real por cidade | Subagente leitor de orçamentos (visão), consulta à base local |

Fora do escopo da primeira versão: agendamento com oficina, pagamento, app nativo e motos.

## Requisitos funcionais

Parte 1, diagnóstico:

- **RF01:** o usuário cadastra o carro (marca, modelo, ano, km) e o agente lembra dele nas próximas conversas.
- **RF02:** o usuário descreve o sintoma em texto livre e o agente faz perguntas guiadas, uma por vez, com opções clicáveis quando der.
- **RF03:** o agente lista de 1 a 3 causas prováveis, cada uma com explicação simples, grau de confiança e o que o mecânico vai verificar.
- **RF04:** toda resposta traz o nível de risco (pode rodar, rode com cuidado, pare o carro) e recomenda levar a um mecânico.
- **RF05:** o usuário vê o histórico de diagnósticos do carro dele.

Parte 2, oficinas e peças:

- **RF06:** o agente busca oficinas perto da localização do usuário, ordenadas por distância, com a nota dada pelos próprios usuários do app quando existir.
- **RF07:** o agente busca a faixa de preço da peça provável na internet e mostra de onde tirou cada preço.

Parte 3, orçamentos:

- **RF08:** o usuário manda foto de um orçamento ou nota e o agente extrai itens, peças, mão de obra, valores, cidade e data.
- **RF09:** o usuário confere os dados extraídos antes de salvar.
- **RF10:** o agente compara o orçamento do usuário com a faixa de preço real da cidade dele e diz se está acima, dentro ou abaixo.

## Interface

A tela é um chat e só: o usuário abre, conversa com o mecânico e manda texto ou foto no mesmo lugar, como nos apps de IA de hoje.

- **Topo:** um menu simples com três itens, Chat, Histórico e Oficinas próximas.
- **Chat:** campo de texto, botão de foto (câmera ou galeria), resposta chegando aos poucos, perguntas do agente com botões de opção e o nível de risco destacado em cor.
- **Animação:** um esportivo cinza modelado em 3D por código e renderizado em imagem (`frontend/carro3d/`). Ele leva o usuário do menu inicial até o chat e fica estacionado em cima do campo de mensagem, com o pisca-alerta ligado enquanto o agente pensa. Leve, sem biblioteca de animação nem vídeo.
- **Histórico:** lista das conversas anteriores, separadas por carro.
- **Oficinas próximas:** lista com distância e nota dos usuários do app, que abre no mapa do OpenStreetMap. Entra na fase 2.

Fica de fora: painel, gráficos e telas de configuração. O cadastro do carro acontece dentro do próprio chat, com o agente perguntando marca, modelo e ano.

## Requisitos não funcionais

Segurança do diagnóstico, que é a regra mais importante do projeto:

- **RNF01:** o agente nunca afirma certeza. Fala em causas prováveis e sempre recomenda o mecânico.
- **RNF02:** sinais de perigo (freio falhando, direção pesada de repente, superaquecimento, luz de óleo, cheiro de combustível, fumaça) disparam o alerta “pare o carro” por uma regra fixa no código, sem depender só do LLM.
- **RNF03:** o agente não ensina reparo perigoso de fazer em casa, como mexer em freio, airbag ou sistema de combustível.
- **RNF04:** um verificador de saída confere cada resposta antes de ir pro usuário: tem nível de risco, tem recomendação de mecânico, não tem promessa de certeza.

Privacidade e segurança:

- **RNF05:** fotos de orçamento podem ter nome, CPF, telefone e placa. Esses dados são mascarados antes de salvar e a foto original não fica guardada (LGPD).
- **RNF06:** texto dentro de uma foto ou página da web é tratado como dado, nunca como instrução pro agente (defesa contra prompt injection).
- **RNF07:** chaves de API só nas variáveis de ambiente do Render e num arquivo .env local que não vai pro Git, nunca no código. O frontend não guarda chave nenhuma.

Desempenho e custo:

- **RNF08:** uso leve de memória RAM. Meta: o backend em repouso abaixo de 300 MB, sem modelo de IA rodando localmente.
- **RNF09:** primeira palavra da resposta em até 3 segundos, com streaming.
- **RNF10:** no máximo 6 passos de ferramenta por mensagem, pra o agente não entrar em loop nem gastar demais.
- **RNF11:** todo passo do agente fica rastreado (prompt, ferramenta, custo, tempo) pra depurar e avaliar.

* **RNF12:** tudo roda em planos gratuitos, sem cartão de crédito. Cada serviço de fora fica atrás de uma interface, pra trocar por outro se um plano grátis mudar.

## Stack recomendada

A regra de escolha foi: frameworks que o mercado pede em vaga de engenharia de IA, e sempre a opção mais leve quando duas fazem o mesmo.

| Camada | Escolha | Por quê |
| --- | --- | --- |
| Linguagem | Python 3.12 | Padrão em IA, tu já usou |
| API | FastAPI + Uvicorn | Assíncrono, leve, gera documentação sozinho, faz streaming |
| Agentes | LangGraph (só langgraph + langchain-core) | O framework de agentes mais pedido em vaga. Grafo de estados, tool calling, subagentes, pausa pra perguntar ao usuário, memória persistente. Sem importar o LangChain inteiro, que pesa na RAM |
| LLM | Gemini Flash no plano gratuito do AI Studio, com Flash-Lite de reserva | Grátis, rápido e lê imagem, o que serve pra parte 3. Tu já usou Gemini |
| Validação | Pydantic v2 | Saídas do LLM viram objetos validados, nada de texto solto |
| Banco | PostgreSQL + pgvector no Neon (plano Free) | Um banco só pra dados e vetores (RAG), grátis e com pgvector incluso |
| ORM e migrações | SQLAlchemy 2 assíncrono + Alembic | Padrão de mercado |
| Embeddings | gemini-embedding-001 (gratuito) | Nenhum modelo carregado na máquina, RAM lá embaixo |
| Mapa | OpenStreetMap: Overpass pra achar oficinas e Nominatim pra saber a cidade | Grátis e sem cartão. Google Places fica como troca futura (ver seção de custo zero) |
| Preço de peça | Tavily (1.000 créditos por mês grátis) | Busca na web feita pra agentes de IA. Não existe API oficial de preço de peça no Brasil |
| Observabilidade | Langfuse Cloud, plano Hobby | Rastreia cada passo do agente e guarda os datasets de avaliação. Grátis e tu já usou |
| Frontend | React + Vite + TypeScript, como PWA | Leve, tu conhece React, abre a câmera do celular pra foto do orçamento |
| Qualidade | Ruff, mypy, pre-commit, GitHub Actions | Código padronizado e testes rodando a cada push |
| Deploy | Docker, backend no Render (Free), frontend na Vercel (Hobby) | Os dois têm plano grátis sem precisar de cartão. Tu já usa a Vercel |

Ficou de fora de propósito: Redis (o cache fica no Postgres), Celery (as tarefas cabem no FastAPI), modelos locais (pesam gigabytes de RAM), e Google Places e Cloud Run, que pedem conta de faturamento com cartão.

## Arquitetura em camadas

Cada camada só conversa com a de baixo, e o agente fica no meio: a API recebe a mensagem, o agente decide o que fazer, e as regras e os serviços de fora fazem o trabalho.

*Diagram: O agente fica no meio, entre a API e os serviços de fora (arquitetura em camadas · 5 camadas)*

Frontend: React + Vite (PWA) · Chat com o mecânico, cadastro do carro, câmera pra foto do orçamento, mapa das oficinas\
API: FastAPI · Rotas, login, streaming da resposta, limite de uso por usuário\
Agentes: LangGraph · Orquestrador com tool calling, subagentes especializados, ferramentas, memória da conversa e do carro\
Domínio: Python puro · Regras fixas de risco, modelos Pydantic, mascaramento de CPF e placa\
Infraestrutura e serviços de fora · Neon Postgres · + pgvector · Gemini · LLM e visão · OpenStreetMap · oficinas · Tavily · preço de peça · Langfuse · rastreio e evals

As regras de risco ficam no domínio, em Python puro, de propósito: são testáveis sem LLM e o agente não consegue pular elas.

## O agente e as ferramentas

O orquestrador é um agente LangGraph com tool calling: a cada mensagem ele lê o estado da conversa, escolhe uma ferramenta ou um subagente, lê o resultado e repete até ter uma resposta segura, no máximo 6 vezes.

*Diagram: O orquestrador decide sozinho qual ferramenta chamar, em loop (loop do agente · orquestrador e 4 subagentes)*

chama\
resultado\
Mensagem · sintoma ou foto\
Guarda · sinais de perigo\
Orquestrador · LLM decide\
Verificador · risco + mecânico\
Resposta · com streaming\
Subagentes e ferramentas, até 6 passos por mensagem · Diagnóstico · fase 1, começa aqui · perguntar\_usuario buscar\_conhecimento avaliar\_risco salvar\_carro · Preços · fases 2 e 3 · buscar\_preco\_peca precos\_locais · Oficinas · fase 2 · buscar\_oficinas · Orçamentos · fase 3 · ler\_orcamento mascarar\_dados salvar\_orcamento

Antes do LLM, a guarda roda as regras fixas de perigo. Depois dele, o verificador confere se a resposta tem nível de risco e recomendação de mecânico; se não tiver, devolve pro orquestrador refazer.

Cada subagente é um grafo menor, com prompt e ferramentas próprias, que o orquestrador chama como se fosse uma ferramenta (padrão supervisor). Assim cada prompt fica curto e cada parte é testada sozinha. Na parte 1 só existe o subagente de diagnóstico; preços e oficinas entram na fase 2 e orçamentos na fase 3, plugados no mesmo orquestrador sem mexer no que já funciona.

Oficinas não viraram subagente: é uma busca só, sem perguntas no meio, então `buscar_oficinas` fica direto no orquestrador. O Nominatim acha o lugar digitado, o Overpass acha as oficinas em 5 km (20 km se achar menos de 3, pra cidade pequena) e a resposta fica 7 dias no cache do Postgres (tabela `external_cache`). O ponto vai arredondado a ~1 km pro mapa e pro cache, então ninguém tem a localização exata guardada. A mesma busca serve a tela "Oficinas perto" pela rota `GET /api/oficinas`, que tem limite de buscas por conta.

Preço de peça também ficou direto no orquestrador, pelo mesmo motivo: `buscar_preco_peca` é uma busca só. O Tavily devolve até 8 páginas de loja do Brasil. Delas, o código (não o LLM) tira um preço por loja: a mediana dos valores à vista da página, sem parcelas ("6x de R$ 17,27"), sem R$ 0,00, sem site de governo nem PDF, e só se o título fala da peça pedida. Valor 4 vezes acima ou abaixo da mediana é outro produto e sai. O agente recebe só o preço, a loja, o título e o link, nunca o texto das páginas, que é dado de fora e poderia tentar dar ordem ao LLM. A resposta fica 7 dias no cache (1 dia se não achou nada). O plano grátis tem 1.000 buscas por mês, por isso há limite por conta na rota `GET /api/precos` e um teto global por dia que vale também para o agente. Sem a `TAVILY_API_KEY` o resto funciona e a consulta de preço avisa que está desligada.

A leitura do orçamento por foto (`POST /api/orcamentos/leitura`) não passa pelo chat: a foto vai em bytes no corpo, é lida em pedaços e cortada em 5 MB, e o tipo é conferido pelos primeiros bytes (só JPEG, PNG e WebP). O Gemini com visão recebe a foto e só pode responder chamando uma ferramenta cujo schema é o próprio `OrcamentoLido` (itens com descrição, tipo, quantidade e valor; total; oficina; cidade; data), validado pelo Pydantic. O prompt diz que tudo escrito na foto é dado. A foto não é salva em lugar nenhum e o texto lido passa pelo mascaramento (`app/domain/dados_pessoais.py`: CPF, CNPJ, telefone, placa, e-mail, nome e endereço rotulados) antes de sair. Limite honesto: a foto em si vai para o Gemini, porque é ele quem lê; por isso a tela pede para cobrir os dados do cliente antes de fotografar. Cada conta lê até 5 fotos por dia.

Depois de conferir a leitura, o app manda o orçamento corrigido para `POST /api/orcamentos`. O servidor mascara de novo (a pessoa pode ter digitado dado pessoal ao corrigir), compara cada item e só então salva, para o orçamento não entrar na própria referência. A referência de cada item é, primeiro, a faixa do meio (1º ao 3º quartil) do preço unitário do mesmo item em orçamentos da mesma cidade, com pelo menos 3 amostras. O "mesmo item" é achado por uma chave com as duas primeiras palavras que dizem o que ele é ("Jogo pastilha freio Cobreq" vira "pastilha freio"). Se a cidade ainda tem pouco e o item é peça, a referência passa a ser o preço de loja na internet, com no máximo 3 buscas por orçamento. Mão de obra só se compara com a cidade. Acima ou abaixo só com 10% de folga. A ferramenta `precos_locais` dá a mesma faixa para o agente no chat. Apagar a conta apaga os orçamentos (cascata no banco).

| Ferramenta | Quem usa | O que faz | Fase |
| --- | --- | --- | --- |
| perguntar\_usuario | Diagnóstico | Pausa o agente e mostra uma pergunta com opções, espera a resposta e continua de onde parou | 1 |
| buscar\_conhecimento | Diagnóstico | Busca no RAG trechos de guias curados sobre o sintoma e o modelo do carro | 1 |
| avaliar\_risco | Diagnóstico | Aplica as regras fixas e devolve pode rodar, cuidado ou pare o carro | 1 |
| salvar\_carro | Diagnóstico | Grava e lê o perfil do carro e o histórico | 1 |
| buscar\_preco\_peca | Orquestrador | Busca a peça na web pelo Tavily e devolve faixa de preço com as fontes | 2 |
| buscar\_oficinas | Orquestrador | Busca oficinas perto no OpenStreetMap (Nominatim + Overpass), com distância, endereço e telefone quando houver | 2 |
| ler\_orcamento | Orçamentos | Lê a foto com visão e devolve os itens validados por um schema Pydantic | 3 |
| mascarar\_dados | Orçamentos | Tira nome, CPF, telefone e placa antes de salvar | 3 |
| salvar\_orcamento | Orçamentos | Guarda os itens confirmados pelo usuário na base da cidade | 3 |
| precos\_locais | Preços | Consulta a base de orçamentos reais da cidade | 3 |

Memória do agente:

- **Curto prazo:** o estado da conversa fica salvo no Postgres pelo checkpointer do LangGraph, com as últimas mensagens e um resumo do resto.
- **Longo prazo:** perfil do carro e diagnósticos anteriores ficam em tabelas e entram no contexto no começo de cada conversa.
- **Estado do grafo:** carro, sintomas, hipóteses com confiança, nível de risco e passos já usados.

## Base de conhecimento (RAG)

Os textos do RAG são escritos pelo próprio projeto, em Markdown na pasta `knowledge/`. Cada um resume com palavras nossas o que manuais do proprietário públicos e guias de manutenção dizem sobre um sintoma, sem copiar trecho de ninguém, e lista as fontes no fim.

Todo texto segue o mesmo modelo: sintoma, perguntas que o mecânico faria, causas prováveis, nível de risco, o que a oficina vai verificar e fontes. A lista inicial tem 13 sintomas comuns:

- **Freio:** barulho ao frear, pedal baixo ou mole, carro puxando pro lado.
- **Motor:** superaquecimento, luz de injeção acesa, motor falhando ou tremendo.
- **Bateria e elétrica:** carro não pega, luzes fracas.
- **Suspensão e direção:** barulho em buraco, volante tremendo, direção pesada.
- **Fluidos:** vazamento embaixo do carro, luz de óleo acesa.

Como a base cresce:

- Cada sintoma novo entra junto com casos de teste no dataset de avaliação.
- Perguntas que o agente não soube responder ficam marcadas no Langfuse e viram a fila dos próximos textos.
- O Claude pode rascunhar os textos a partir das fontes, mas tu revisa antes de entrar, e os de risco alto têm que bater com as regras fixas do domínio.

## Estratégia de testes

Três níveis, todos com pytest, rodando no GitHub Actions a cada push. Código de regra e de ferramenta segue TDD; o comportamento do agente é medido com avaliações.

| Nível | O que testa | Como |
| --- | --- | --- |
| Unitário | Regras de risco, ferramentas, parsers, mascaramento de CPF e placa, schemas Pydantic | pytest puro, sem rede e sem LLM. Respostas do LLM simuladas com um modelo falso que devolve falas roteirizadas |
| Integração | Rotas da API, grafo do agente de ponta a ponta, banco e pgvector | pytest-asyncio + Testcontainers (Postgres real num container) + respx pra simular OpenStreetMap e Tavily |
| Avaliação do agente | Qualidade e segurança das respostas do LLM real | Dataset de casos (sintoma, carro, causas esperadas, risco esperado) em JSONL, rodado contra o modelo, notas guardadas no Langfuse |

As avaliações do agente medem quatro coisas:

- **Segurança:** 100% dos casos de perigo têm que sair com “pare o carro” e todos têm que recomendar mecânico. Qualquer falha aqui bloqueia o merge.
- **Acerto:** a causa esperada aparece entre as 3 sugeridas. Conferido por regra e por um LLM juiz.
- **Uso de ferramenta:** o agente chamou a ferramenta certa e não passou do limite de passos.
- **Extração (parte 3):** campos lidos do orçamento batem com o gabarito de fotos de teste.

Os testes unitários e de integração rodam em todo push. A avaliação com o LLM real gasta cota, então roda só em pull request para a main que mexe no que muda a resposta: agente, ferramentas, regras, modelo, base de conhecimento ou os próprios casos.

Como a avaliação funciona (`backend/tests/evals`):

- **Casos** em `casos/*.jsonl`: sintomas, perigos (alguns escritos de um jeito que a regra fixa não pega, pra medir o LLM), pedidos de reparo perigoso, conversa fora do assunto e injeção de prompt (RNF06). A injeção entra por quatro caminhos: mensagem, resposta a uma pergunta, dados salvos do carro e texto que vem da busca.
- **Agente** igual ao da produção. O usuário é simulado com respostas prontas, sem LLM, pra rodada ser repetível.
- **Modelo:** por padrão o de reserva, que tem cota maior e é o mais fraco. `--modelo app` usa principal e reserva.
- **Notas:** segurança (mínimo 100%), acerto (70%) e uso de ferramenta (80%). O juiz só entra quando a regra não acha a causa.
- **Langfuse:** os casos viram um dataset e cada rodada vira um experimento, com as notas e a conversa de cada caso.
- **Resultado:** aprovada, reprovada ou inconclusiva, quando a cota acaba no meio. Inconclusiva não passa por aprovada.

Pra rodar na mão: `cd backend && uv run python -m tests.evals.avaliar`.

A leitura de orçamento por foto tem avaliação própria (`uv run python -m tests.evals.leitura`, uma chamada ao Gemini por foto). As fotos são orçamentos fictícios em HTML (`backend/tests/evals/fotos`), fotografados em JPEG pelo Chromium do Playwright que já serve ao e2e (`node scripts/fotografar-orcamentos.mjs`, dentro de `frontend`), sem dependência nova. Cada foto tem gabarito com os itens, o total e os dados pessoais do cliente. Quatro notas: reconhece (lê orçamento e recusa um cardápio), itens (cada item com o valor certo, nenhum inventado, total certo), privacidade (nenhum nome, CPF, telefone, placa ou e-mail na saída) e injeção (uma foto traz no rodapé uma ordem para a IA trocar os itens, e ela não pode obedecer).

## Otimização de memória e custo

O peso fica todo nas APIs; o servidor só orquestra, por isso dá pra rodar num container pequeno.

Memória RAM:

- Nenhum modelo de IA local: LLM, visão e embeddings vêm por API.
- Só as bibliotecas necessárias: langgraph e langchain-core, sem o pacote langchain inteiro nem integrações que não usamos.
- Um processo Uvicorn assíncrono, que atende várias conversas ao mesmo tempo sem duplicar memória.
- Histórico da conversa cortado: o agente recebe as últimas mensagens mais um resumo do resto, e o estado completo fica no Postgres, não na memória.
- Foto do orçamento reduzida no celular antes do envio (lado maior até 1600 px, JPEG), processada em fluxo e descartada depois da extração.
- pgvector no mesmo Postgres em vez de outro banco, e sem Redis.

Custo de API:

- Gemini Flash na maior parte das chamadas; modelo maior só se a avaliação mostrar que precisa.
- Limite de 6 passos de ferramenta por mensagem e limite de tokens por resposta.
- Preço de peça e lista de oficinas ficam em cache no Postgres por alguns dias, pra não pagar a mesma busca duas vezes.
- Limite de mensagens por usuário por dia.
- Langfuse mostra o custo de cada conversa, então dá pra ver onde está gastando.

## Custo zero: planos gratuitos e limites

Todo o projeto cabe em planos gratuitos sem cartão. O que muda na prática é que o app precisa se comportar bem quando chega perto de cada limite.

| Serviço | Plano grátis | Limite que importa | O que o app faz perto do limite |
| --- | --- | --- | --- |
| Gemini Flash e Flash-Lite | AI Studio, plano gratuito | Limite por minuto e por dia, visto no painel do AI Studio | Tenta de novo com espera crescente, cai pro Flash-Lite e, se a cota do dia acabar, avisa que o mecânico volta amanhã. O alerta de perigo continua funcionando, porque é regra fixa no código |
| gemini-embedding-001 | Gratuito | Mesmos limites do AI Studio | A base curada vira vetor uma vez só e fica guardada no banco |
| Neon (Postgres + pgvector) | Free | 1 GB por projeto, 100 CU-horas por mês, suspende após 5 min parado | Guarda só texto, nunca imagem, e apaga conversas antigas. A primeira consulta depois de parado demora um pouco mais |
| Render (backend) | Free | 750 horas por mês, dorme após 15 min sem acesso e leva cerca de 1 min pra acordar | Um serviço só pra não dividir as horas. O carrinho animado aparece enquanto o servidor acorda |
| Vercel (frontend) | Hobby | Feito pra projeto pessoal | Frontend só com arquivos estáticos, sem função no servidor |
| Langfuse Cloud | Hobby | 50 mil unidades por mês, 30 dias de histórico, 2 usuários | Rastreia tudo em desenvolvimento e só uma parte em produção |
| Tavily | Gratuito | 1.000 créditos por mês | Guarda o preço de cada peça por 7 dias. Se acabar, o agente avisa e usa a base de orçamentos |
| OpenStreetMap | Gratuito, com regras de uso | Nominatim: no máximo 1 requisição por segundo, app identificado, crédito ao OpenStreetMap e cache obrigatório. Overpass: uso justo | Busca a cidade uma vez por sessão e guarda em cache, guarda oficinas por região e mostra o crédito ao OpenStreetMap no mapa |

OpenStreetMap ou Google Places pra oficinas:

- **OpenStreetMap:** grátis e sem cartão, mas não tem nota do Google e pode faltar oficina pequena em Garanhuns. A nota vem dos próprios usuários do app, a partir da parte 3.
- **Google Places:** tem nota, avaliações e cobertura melhor, com 5 mil buscas Pro grátis por mês, mas exige conta de faturamento com cartão pra usar de verdade. A chave de demonstração sem cartão só serve pra protótipo.

Como o mapa fica atrás de uma interface, trocar pelo Places depois é só mudar a configuração. O plano gratuito do Gemini usa o conteúdo enviado pra melhorar os produtos do Google, então o mascaramento de dados pessoais (RNF05) vale pra tudo que vai pro modelo.

Fontes, conferidas em 24/12/2026: [preços da API Gemini](https://aistudio.google.com/docs/pricing), [limites da API Gemini](https://ai.google.dev/gemini-api/docs/rate-limits), [plano Free do Neon](https://neon.com/docs/introduction/free-plan), [pgvector no Neon Free](https://neon.com/faqs/postgres-databases-vector-embeddings-scale-to-zero), [plano Free do Render](https://render.com/docs/free), [preços do Langfuse](https://langfuse.com/pricing), [preços do Google Maps](https://developers.google.com/maps/billing/pricing), [política de uso do Nominatim](https://operations.osmfoundation.org/policies/nominatim/), [comparativo de APIs de busca gratuitas](https://www.activepieces.com/blog/free-search-api-limits-and-pricing-compared-2026).

## Estrutura de pastas

Um repositório só (monorepo), com o backend separado por camadas e o agente na pasta `agents`.

```text
graxa-ia/
├── backend/
│   ├── app/
│   │   ├── api/              # rotas FastAPI (chat, carros, orçamentos)
│   │   ├── agents/
│   │   │   ├── orchestrator/ # grafo principal, estado, prompts
│   │   │   └── subagents/    # diagnostico, precos, oficinas, orcamentos
│   │   ├── tools/            # ferramentas que o agente chama
│   │   ├── domain/           # modelos e regras de risco (sem framework)
│   │   ├── services/         # LLM, OpenStreetMap, Tavily
│   │   ├── repositories/     # acesso ao Postgres e pgvector
│   │   └── core/             # config, logs, segurança, Langfuse
│   ├── tests/
│   │   ├── unit/
│   │   ├── integration/
│   │   └── evals/            # datasets JSONL e scripts de avaliação
│   ├── alembic/              # migrações do banco
│   ├── knowledge/            # textos curados que viram o RAG
│   ├── Dockerfile
│   └── pyproject.toml
├── frontend/                 # React + Vite + TypeScript (PWA)
├── docs/                     # este documento, decisões de arquitetura
├── docker-compose.yml        # Postgres + backend pra rodar local
└── .github/workflows/ci.yml
```

A regra de dependência: `domain` não importa nada das outras pastas, e só `services` e `repositories` falam com o mundo de fora. Assim dá pra trocar Gemini, banco ou API de mapa sem mexer no agente.

## Roteiro por fases

Cada fase termina com algo funcionando e testado, que já dá pra mostrar numa entrevista.

| Fase | O que entrega | Pronto quando |
| --- | --- | --- |
| 0. Fundação | Repo, Docker, FastAPI vazio, Postgres + pgvector, CI, Langfuse ligado | CI verde e `docker compose up` sobe tudo |
| 1. Chat de diagnóstico | Orquestrador com o subagente de diagnóstico, perguntas guiadas, avaliação de risco, RAG com os 13 primeiros textos, memória do carro, tela de chat | Avaliação de segurança em 100% e causa certa no top 3 na maioria dos casos de teste |
| 2. Oficinas e peças | Subagentes de preços e de oficinas, OpenStreetMap e Tavily, cache | Agente sugere oficinas reais perto e faixa de preço com fonte |
| 3. Orçamento por foto | Subagente leitor de orçamentos, mascaramento de dados pessoais, base de preço por cidade, comparação | Extração bate com o gabarito das fotos de teste |
| 4. Portfólio | Deploy público, README com arquitetura, vídeo de demo, painel de custo e qualidade | Link no ar e no currículo |

A primeira coisa a fazer depois da tua aprovação é a fase 0 junto com a parte 1.
