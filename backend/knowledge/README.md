# Base de conhecimento

Textos curados que viram o RAG do agente (task 10). Cada um resume, com palavras do projeto, o que guias de manutenção e manuais do proprietário públicos dizem sobre um sintoma, sem copiar trecho de ninguém, e lista as fontes no fim.

## Modelo

```markdown
---
id: freio-pedal-mole                       # minúsculas e hífen, igual ao nome do arquivo
titulo: Pedal do freio baixo ou mole
categoria: freio                           # freio, motor, eletrica, suspensao_direcao, fluidos
risco: pare_o_carro                        # pior caso coberto: pode_rodar, rode_com_cuidado, pare_o_carro
sinais: freio_falhando                     # sinais das regras fixas (app/domain/risco.py), separados por vírgula
exemplos: o pedal do freio está mole | ... # como o usuário fala, separados por |
---

## Sintoma
## Perguntas que o mecânico faria
## Causas prováveis
## Nível de risco
## O que a oficina vai verificar
## Fontes
```

## Regras (conferidas por `tests/unit/test_base_de_conhecimento.py`)

- As seis seções, nesta ordem, nenhuma vazia, e pelo menos um link em Fontes.
- O `risco` nunca é mais leve que o das regras fixas dos `sinais` (RNF02).
- Cada sinal listado é disparado por pelo menos um dos `exemplos`.
- Texto com risco `pare_o_carro` diz "pare o carro" na seção Nível de risco.
- Todo texto manda procurar um mecânico.
- Nada de ensinar reparo perigoso em casa: freio, airbag, sistema de combustível (RNF03).
