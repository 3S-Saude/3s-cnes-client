"""Cliente assíncrono para consultar leitos e profissionais no CNES."""

from __future__ import annotations

from collections import OrderedDict
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any, ClassVar, cast

import httpx
from zeep import AsyncClient, helpers
from zeep.transports import AsyncTransport
from zeep.wsse.username import UsernameToken


class CNESServico(str, Enum):
    """Serviços SOAP do CNES disponíveis neste pacote."""

    LEITO = "leito"
    PROFISSIONAL_SAUDE = "profissional_saude"


class CNESClient:
    """Cliente assíncrono para os serviços de leitos e profissionais do CNES."""

    WSDLS: ClassVar[dict[CNESServico, str]] = {
        CNESServico.LEITO: "https://servicos.saude.gov.br/cnes/LeitoService/v1r0?wsdl",
        CNESServico.PROFISSIONAL_SAUDE: (
            "https://servicos.saude.gov.br/cnes/ProfissionalSaudeService/v1r0?wsdl"
        ),
    }

    def __init__(
        self,
        *,
        timeout: float = 30,
    ) -> None:
        self.timeout = timeout
        self.http_client = httpx.AsyncClient(timeout=timeout)
        self._clients: dict[CNESServico, AsyncClient] = {}

    async def __aenter__(self) -> CNESClient:
        return self

    async def __aexit__(self, *_exc_info: object) -> None:
        await self.close()

    async def leitos(self, cnes: str) -> list[dict[str, Any]]:
        """Consulta os perfis de leitos vinculados a um CNES."""
        client = self._obter_client(CNESServico.LEITO)

        response = await client.service.consultarLeitosCNES(
            CodigoCNES=cnes,
        )

        dados = self._normalizar_json(self._serializar_response(response))

        return cast(list[dict[str, Any]], dados)

    async def profissionais(self, cnes: str) -> list[dict[str, str | None]]:
        """Consulta CPF e CNS dos profissionais vinculados a um CNES."""
        client = self._obter_client(CNESServico.PROFISSIONAL_SAUDE)

        response = await client.service.consultarProfissionaisSaude(
            FiltroPesquisaEstabelecimentoSaude={"CodigoCNES": cnes},
        )

        dados = self._normalizar_json(self._serializar_response(response))

        return self._normalizar_profissionais(cast(list[dict[str, Any]], dados))

    async def close(self) -> None:
        """Fecha a conexão HTTP compartilhada pelos clientes SOAP."""
        await self.http_client.aclose()

    def _obter_client(self, servico: CNESServico) -> AsyncClient:
        if servico not in self._clients:
            self._clients[servico] = self._criar_client_soap(servico)

        return self._clients[servico]

    def _criar_client_soap(self, servico: CNESServico) -> AsyncClient:
        wsse = UsernameToken("CNES.PUBLICO", "cnes#2015public")  # type: ignore[no-untyped-call]
        transport = AsyncTransport(  # type: ignore[no-untyped-call]
            client=self.http_client,
            timeout=self.timeout,
        )

        return AsyncClient(  # type: ignore[no-untyped-call]
            wsdl=self.WSDLS[servico],
            wsse=wsse,
            transport=transport,
        )

    def _serializar_response(self, response: Any) -> Any:
        return helpers.serialize_object(response)  # type: ignore[no-untyped-call]

    def _normalizar_profissionais(
        self,
        profissionais: list[dict[str, Any]],
    ) -> list[dict[str, str | None]]:
        return [
            {
                "CNS": self._extrair_cns(profissional),
                "CPF": self._extrair_cpf(profissional),
            }
            for profissional in profissionais
        ]

    def _extrair_cns(self, profissional: dict[str, Any]) -> str | None:
        cns = profissional.get("CNS") or []

        if not cns:
            return None

        numero_cns = cns[0].get("numeroCNS")

        return str(numero_cns) if numero_cns is not None else None

    def _extrair_cpf(self, profissional: dict[str, Any]) -> str | None:
        cpf = profissional.get("CPF") or {}

        numero_cpf = cpf.get("numeroCPF")

        return str(numero_cpf) if numero_cpf is not None else None

    def _normalizar_json(self, valor: Any) -> Any:
        if isinstance(valor, list):
            return [self._normalizar_json(item) for item in valor]

        if isinstance(valor, dict | OrderedDict):
            return {
                chave: self._normalizar_json(item)
                for chave, item in valor.items()
            }

        if isinstance(valor, datetime | date):
            return valor.isoformat()

        if isinstance(valor, Decimal):
            return float(valor)

        return valor
