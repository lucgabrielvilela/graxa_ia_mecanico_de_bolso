import pytest

from app.domain.dados_pessoais import mascarar, tem_dado_pessoal


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("CPF: 123.456.789-09", "CPF: [CPF]"),
        ("CNPJ 12.345.678/0001-90", "CNPJ [CNPJ]"),
        ("Tel. (87) 99812-3307", "Tel. [telefone]"),
        ("fone 87 3761-4821", "fone [telefone]"),
        ("whats +55 87 99812-3307", "whats [telefone]"),
        ("ligue 99812-3307", "ligue [telefone]"),
        ("Placa ABC-1234", "Placa [placa]"),
        ("placa BRA2E19 prata", "placa [placa] prata"),
        ("e-mail: maria.silva+orc@exemplo.com.br", "e-mail: [e-mail]"),
        ("CPF 12345678909", "CPF [número]"),
        ("Cel 87998123307", "Cel [número]"),
    ],
)
def test_mascara_cada_tipo_de_dado(texto: str, esperado: str) -> None:
    assert mascarar(texto) == esperado


def test_nome_e_endereco_rotulados_somem_ate_o_fim_da_linha() -> None:
    orcamento = (
        "AUTO MECÂNICA SERRA VERDE\n"
        "Cliente: Maria José da Silva\n"
        "  nome - João\n"
        "Endereço: Rua das Flores, 12, Boa Vista\n"
        "Proprietário:Carlos Lima\n"
        "Pastilha de freio dianteira  R$ 187,40"
    )

    assert mascarar(orcamento) == (
        "AUTO MECÂNICA SERRA VERDE\n"
        "Cliente: [nome]\n"
        "  nome - [nome]\n"
        "Endereço: [endereço]\n"
        "Proprietário:[nome]\n"
        "Pastilha de freio dianteira  R$ 187,40"
    )


@pytest.mark.parametrize(
    "texto",
    [
        "Pastilha de freio R$ 187,40",
        "Total: R$ 1.234,56",
        "Data: 12/03/2026",
        "Orçamento nº 000123",
        "Óleo 5W30 4 litros",
        "Kit embreagem LUK 620306400",  # código da peça com 9 dígitos fica
        "Uno 2012, 98000 km",
        "Pneu 175/70 R14",
        "Nome da peça: pastilha",  # rótulo no meio da frase não é o do cliente
    ],
)
def test_preco_data_e_peca_ficam_como_estao(texto: str) -> None:
    assert mascarar(texto) == texto
    assert not tem_dado_pessoal(texto)


def test_tem_dado_pessoal() -> None:
    assert tem_dado_pessoal("me liga no (87) 99812-3307")
    assert not tem_dado_pessoal(mascarar("me liga no (87) 99812-3307"))
