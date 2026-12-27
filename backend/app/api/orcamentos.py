"""Orçamento por foto (RF08): a foto vira itens para o usuário conferir antes de salvar (RF09).

A foto vem no corpo da requisição, como bytes de imagem. É lida em pedaços e cortada no
limite: um arquivo enorme não chega inteiro na memória. Depois da leitura, ela é
descartada (RNF05).
"""

from typing import Annotated, Protocol

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import Usuario, get_limites, get_settings
from app.core.config import Settings
from app.domain.orcamento import OrcamentoLido
from app.services.conferencia import Conferencia, ConferenciaDeOrcamento, OrcamentoConfirmado
from app.services.leitor_orcamento import ErroDeLeitura, Motivo, tipo_da_imagem
from app.services.limites import Limites
from app.services.llm import CotaEsgotada, ErroLLM

router = APIRouter(prefix="/api/orcamentos", tags=["orcamentos"])

GRANDE_DEMAIS = "A foto passou de {mb} MB. Tira de novo um pouco mais longe."
TIPO_ERRADO = "Manda uma foto em JPEG, PNG ou WebP."
FOTO_VAZIA = "A foto chegou vazia. Tenta de novo."
NAO_E_ORCAMENTO = "Essa foto não parece um orçamento ou nota de oficina."
ILEGIVEL = "Não consegui ler os itens. Tira outra foto com mais luz e o papel inteiro."
LEITURA_FORA_DO_AR = "A leitura de fotos está fora do ar agora. Tenta de novo mais tarde."
COTA_DA_LEITURA = "A leitura de fotos bateu o limite de uso de hoje e volta amanhã."

_MENSAGEM_DO_MOTIVO = {Motivo.NAO_E_ORCAMENTO: NAO_E_ORCAMENTO, Motivo.ILEGIVEL: ILEGIVEL}


class Leitor(Protocol):
    async def ler(self, foto: bytes, tipo: str) -> OrcamentoLido: ...


def get_leitor(request: Request) -> Leitor:
    leitor: Leitor | None = request.app.state.leitor
    if leitor is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, LEITURA_FORA_DO_AR)
    return leitor


async def _foto_do_corpo(request: Request, limite: int) -> bytes:
    declarado = request.headers.get("content-length", "")
    # 5000000 -> "5", 100000 -> "0,1"
    mb = f"{limite / 1_000_000:g}".replace(".", ",")
    grande = HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, GRANDE_DEMAIS.format(mb=mb))
    if declarado.isdigit() and int(declarado) > limite:
        raise grande
    pedacos = bytearray()
    async for pedaco in request.stream():
        pedacos += pedaco
        if len(pedacos) > limite:
            raise grande
    if not pedacos:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, FOTO_VAZIA)
    return bytes(pedacos)


@router.post("/leitura")
async def ler_orcamento(
    request: Request,
    usuario: Usuario,
    leitor: Annotated[Leitor, Depends(get_leitor)],
    limites: Annotated[Limites, Depends(get_limites)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> OrcamentoLido:
    foto = await _foto_do_corpo(request, settings.orcamento_foto_max_bytes)
    tipo = tipo_da_imagem(foto)
    if tipo is None:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, TIPO_ERRADO)
    aviso = await limites.leitura(usuario)
    if aviso is not None:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, aviso)
    try:
        lido = await leitor.ler(foto, tipo)
    except ErroDeLeitura as erro:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, _MENSAGEM_DO_MOTIVO[erro.motivo]
        ) from erro
    except CotaEsgotada as erro:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, COTA_DA_LEITURA) from erro
    except ErroLLM as erro:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, LEITURA_FORA_DO_AR) from erro
    # O leitor já mascara; aqui de novo, porque o que sai para o navegador não pode vazar
    return lido.mascarado()


def get_conferencia(request: Request) -> ConferenciaDeOrcamento:
    conferencia: ConferenciaDeOrcamento = request.app.state.conferencia
    return conferencia


@router.post("", status_code=status.HTTP_201_CREATED)
async def conferir_orcamento(
    orcamento: OrcamentoConfirmado,
    usuario: Usuario,
    conferencia: Annotated[ConferenciaDeOrcamento, Depends(get_conferencia)],
    limites: Annotated[Limites, Depends(get_limites)],
) -> Conferencia:
    """Guarda o orçamento que o usuário conferiu e diz, item a item, se está acima do normal."""
    aviso = await limites.conferencia(usuario)
    if aviso is not None:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, aviso)
    return await conferencia.conferir(usuario, orcamento)
