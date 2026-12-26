from dataclasses import dataclass, field
from typing import Any, cast

from langchain_core.tools import BaseTool, StructuredTool

from app.domain.geo import Ponto
from app.domain.oficinas import Oficina, ResultadoOficinas
from app.services.mapa import ErroMapa
from app.tools import buscar_oficinas
from app.tools.buscar_oficinas import (
    LUGAR_NAO_ENCONTRADO,
    MAPA_INDISPONIVEL,
    MAX_NO_CHAT,
    formatar,
)

CENTRO = Ponto(lat=-8.89, lon=-36.49)


def _oficina(n: int, **campos: object) -> Oficina:
    return Oficina.model_validate(
        {"id": f"node/{n}", "nome": f"Oficina {n}", "ponto": CENTRO, "distancia_m": n * 100}
        | campos
    )


def _resultado(
    *oficinas: Oficina, raio_m: int = 5000, lugar: str | None = "Garanhuns"
) -> ResultadoOficinas:
    return ResultadoOficinas(lugar=lugar, centro=CENTRO, raio_m=raio_m, oficinas=list(oficinas))


async def _chamar(ferramenta: BaseTool, lugar: str) -> Any:
    rotina = cast(StructuredTool, ferramenta).coroutine
    assert rotina is not None
    return await rotina(lugar)


@dataclass
class BuscaFalsa:
    resultado: ResultadoOficinas | None = None
    erro: Exception | None = None
    pedidos: list[str] = field(default_factory=list)

    async def no_lugar(self, texto: str) -> ResultadoOficinas | None:
        self.pedidos.append(texto)
        if self.erro is not None:
            raise self.erro
        return self.resultado


def test_formatar_lista_so_o_que_o_mapa_tem() -> None:
    completa = _oficina(
        1, endereco="Rua A 10", telefone="87 9999-0000", horario="Mo-Fr 08:00-18:00"
    )
    texto = formatar(_resultado(completa, _oficina(7)))

    assert "a até 5 km de Garanhuns" in texto
    assert "Não invente" in texto
    assert (
        "- Oficina 1 (oficina, a 100 m; endereço: Rua A 10; telefone: 87 9999-0000; "
        "horário: Mo-Fr 08:00-18:00). Mapa: https://www.openstreetmap.org/node/1"
    ) in texto
    assert "- Oficina 7 (oficina, a 700 m). Mapa:" in texto


def test_formatar_no_chat_mostra_no_maximo_algumas() -> None:
    texto = formatar(_resultado(*(_oficina(n) for n in range(1, 10))))

    assert texto.count("\n- ") == MAX_NO_CHAT


def test_formatar_sem_oficina_manda_nao_inventar() -> None:
    texto = formatar(_resultado(raio_m=20000, lugar=None))

    assert "não tem oficina cadastrada a até 20 km do lugar pedido" in texto
    assert "Não invente" in texto


async def test_ferramenta_devolve_texto_e_artefato_para_a_tela() -> None:
    busca = BuscaFalsa(resultado=_resultado(_oficina(1)))
    ferramenta = buscar_oficinas.criar_ferramenta(busca)

    texto, artefato = await _chamar(ferramenta, "Garanhuns, PE")

    assert busca.pedidos == ["Garanhuns, PE"]
    assert "Oficina 1" in texto
    assert artefato == {
        "lugar": "Garanhuns",
        "oficinas": [
            {
                "id": "node/1",
                "nome": "Oficina 1",
                "distancia": "100 m",
                "link": "https://www.openstreetmap.org/node/1",
            }
        ],
    }


async def test_lugar_que_nao_existe_pede_a_cidade() -> None:
    ferramenta = buscar_oficinas.criar_ferramenta(BuscaFalsa(resultado=None))

    assert await _chamar(ferramenta, "xyz") == (LUGAR_NAO_ENCONTRADO, {})


async def test_mapa_fora_do_ar_nao_derruba_a_conversa() -> None:
    ferramenta = buscar_oficinas.criar_ferramenta(BuscaFalsa(erro=ErroMapa("caiu")))

    assert await _chamar(ferramenta, "Recife") == (MAPA_INDISPONIVEL, {})
