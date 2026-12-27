from datetime import date

import pytest
from pydantic import ValidationError

from app.domain.orcamento import MAX_ITENS, ItemOrcamento, OrcamentoLido


def _item(**campos: object) -> dict[str, object]:
    return {"descricao": "Pastilha de freio", "tipo": "peca", "valor_total": 189.9} | campos


@pytest.mark.parametrize(
    ("data", "esperada"),
    [
        ("2026-12-14", date(2026, 12, 14)),
        ("14/12/2026", date(2026, 12, 14)),
        ("14/12/26", date(2026, 12, 14)),
        ("14-12-2026", date(2026, 12, 14)),
        ("dezembro", None),
        (None, None),
        (date(2026, 1, 2), date(2026, 1, 2)),
    ],
)
def test_data_estranha_vira_vazio_sem_derrubar_a_leitura(
    data: object, esperada: date | None
) -> None:
    lido = OrcamentoLido.model_validate({"e_orcamento": True, "itens": [_item()], "data": data})
    assert lido.data == esperada


def test_mascarado_tira_dado_pessoal_de_todo_texto() -> None:
    lido = OrcamentoLido.model_validate(
        {
            "e_orcamento": True,
            "itens": [_item(descricao="Revisão placa PEX4F21 tel 87 99812-3307")],
            "oficina": "Oficina do Zé (87) 3761-4821",
            "cidade": "Garanhuns",
        }
    )

    mascarado = lido.mascarado()

    assert mascarado.itens[0].descricao == "Revisão placa [placa] tel [telefone]"
    assert mascarado.oficina == "Oficina do Zé [telefone]"
    assert mascarado.cidade == "Garanhuns"
    assert OrcamentoLido(e_orcamento=False).mascarado().oficina is None


def test_soma_dos_itens() -> None:
    lido = OrcamentoLido.model_validate(
        {"e_orcamento": True, "itens": [_item(valor_total=189.9), _item(valor_total=0.1)]}
    )
    assert lido.soma_dos_itens == 190.0


@pytest.mark.parametrize(
    "item",
    [
        _item(descricao="x"),
        _item(tipo="desconto"),
        _item(valor_total=-1),
        _item(valor_total=2_000_000),
        _item(quantidade=0),
    ],
)
def test_item_fora_do_schema_e_recusado(item: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ItemOrcamento.model_validate(item)


def test_orcamento_com_itens_demais_e_recusado() -> None:
    with pytest.raises(ValidationError):
        OrcamentoLido.model_validate({"e_orcamento": True, "itens": [_item()] * (MAX_ITENS + 1)})
