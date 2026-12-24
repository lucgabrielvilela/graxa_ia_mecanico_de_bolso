# Migrações do banco

```bash
uv run alembic upgrade head                            # aplica tudo
uv run alembic revision --autogenerate -m "descricao"  # gera a partir de app/repositories/models.py
uv run alembic downgrade -1                            # desfaz a última
```

O container roda `alembic upgrade head` antes de subir a API, então o deploy aplica as migrações sozinho.

## Regras para não quebrar produção

Durante o deploy, a versão antiga do app ainda roda enquanto a nova sobe. Toda migração tem que funcionar com as duas versões:

1. **Coluna nova:** nullable ou com `server_default`. Nunca `NOT NULL` sem default numa tabela com dados.
2. **Apagar ou renomear coluna:** em dois deploys. Primeiro o código para de usar a coluna; no deploy seguinte, a migração a remove.
3. **Sempre revisar o autogenerate:** ele não detecta renomeação (vira apagar + criar, e perde os dados).
4. **`downgrade()` sempre implementado:** os testes de integração fazem upgrade → downgrade → upgrade.
5. **Uma migração por PR**, com nome que diga o que faz.
