from collections import OrderedDict
from datetime import date, datetime
from decimal import Decimal

import pytest

from cnes_client import CNESClient, CNESServico


class FakeService:
    def __init__(self, response):
        self.response = response
        self.calls = []

    async def consultarLeitosCNES(self, **kwargs):
        self.calls.append(("consultarLeitosCNES", kwargs))
        return self.response

    async def consultarProfissionaisSaude(self, **kwargs):
        self.calls.append(("consultarProfissionaisSaude", kwargs))
        return self.response


class FakeZeepClient:
    def __init__(self, response):
        self.service = FakeService(response)


@pytest.mark.asyncio
async def test_leitos_consulta_servico_e_normaliza_retorno() -> None:
    response = [
        OrderedDict(
            codigo="96",
            descricao="SUPORTE VENTILATORIO PULMONAR",
            dataAtualizacao=datetime(2026, 5, 18),
            quantidadeLeito=Decimal("4"),
            quantidadeLeitoSUS=4,
        ),
    ]
    zeep_client = FakeZeepClient(response)
    client = CNESClient()
    client._clients[CNESServico.LEITO] = zeep_client

    leitos = await client.leitos("4013484")

    assert zeep_client.service.calls == [
        ("consultarLeitosCNES", {"CodigoCNES": "4013484"}),
    ]
    assert leitos == [
        {
            "codigo": "96",
            "descricao": "SUPORTE VENTILATORIO PULMONAR",
            "dataAtualizacao": "2026-05-18T00:00:00",
            "quantidadeLeito": 4.0,
            "quantidadeLeitoSUS": 4,
        },
    ]

    await client.close()


@pytest.mark.asyncio
async def test_profissionais_consulta_servico_e_retorna_cpf_cns() -> None:
    response = [
        {
            "CNS": [{"numeroCNS": "709809023050097"}],
            "CPF": {"numeroCPF": "413******00"},
            "nome": "Campo ignorado",
        },
        {
            "CNS": [],
            "CPF": {},
        },
    ]
    zeep_client = FakeZeepClient(response)
    client = CNESClient()
    client._clients[CNESServico.PROFISSIONAL_SAUDE] = zeep_client

    profissionais = await client.profissionais("4013484")

    assert zeep_client.service.calls == [
        (
            "consultarProfissionaisSaude",
            {"FiltroPesquisaEstabelecimentoSaude": {"CodigoCNES": "4013484"}},
        ),
    ]
    assert profissionais == [
        {"CNS": "709809023050097", "CPF": "413******00"},
        {"CNS": None, "CPF": None},
    ]

    await client.close()


def test_normalizar_json_converte_tipos_nao_serializaveis() -> None:
    client = CNESClient()

    dados = client._normalizar_json(
        {
            "data": date(2026, 5, 18),
            "data_hora": datetime(2026, 5, 18, 10, 30),
            "decimal": Decimal("10.5"),
        },
    )

    assert dados == {
        "data": "2026-05-18",
        "data_hora": "2026-05-18T10:30:00",
        "decimal": 10.5,
    }
