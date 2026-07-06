from collections import OrderedDict
from datetime import date, datetime
from decimal import Decimal
from xml.etree import ElementTree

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

    async def consultarEstabelecimentoSaude(self, **kwargs):
        self.calls.append(("consultarEstabelecimentoSaude", kwargs))
        return self.response


class FakeZeepClient:
    def __init__(self, response):
        self.service = FakeService(response)


@pytest.mark.asyncio
async def test_estabelecimento_consulta_servico_e_normaliza_retorno_completo() -> None:
    fluxo_clientela = ElementTree.Element(
        "{http://servicos.saude.gov.br/schema/cnes/v1r0/dadosgeraiscnes}fluxoClientela",
    )
    fluxo_clientela.text = "ATENDIMENTO DE DEMANDA REFERENCIADA"
    response = OrderedDict(
        EstabelecimentoSaude=OrderedDict(
            CodigoCNES=OrderedDict(codigo="7869231"),
            nomeFantasia=OrderedDict(Nome="CENTRAL DE REGULACAO"),
            dataAtualizacao=date(2026, 6, 24),
            _raw_elements=[fluxo_clientela],
        ),
        profissional=[
            {
                "CNS": {"numeroCNS": "705004407955258"},
                "CPF": {"numeroCPF": "02751510183"},
            },
        ],
        leito=[],
        sumario=OrderedDict(
            quantidadeProfissionaisSaude=Decimal("3"),
            quantidadeLeitos=0,
        ),
    )
    zeep_client = FakeZeepClient(response)
    client = CNESClient()
    client._clients[CNESServico.CNES] = zeep_client

    estabelecimento = await client.estabelecimento("7869231")

    assert zeep_client.service.calls == [
        ("consultarEstabelecimentoSaude", {"CodigoCNES": "7869231"}),
    ]
    assert estabelecimento == {
        "EstabelecimentoSaude": {
            "CodigoCNES": {"codigo": "7869231"},
            "nomeFantasia": {"Nome": "CENTRAL DE REGULACAO"},
            "dataAtualizacao": "2026-06-24",
            "fluxoClientela": "ATENDIMENTO DE DEMANDA REFERENCIADA",
        },
        "profissional": [
            {
                "CNS": {"numeroCNS": "705004407955258"},
                "CPF": {"numeroCPF": "02751510183"},
            },
        ],
        "leito": [],
        "sumario": {
            "quantidadeProfissionaisSaude": 3.0,
            "quantidadeLeitos": 0,
        },
    }

    await client.close()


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


@pytest.mark.asyncio
async def test_criar_client_soap_configura_strict_false_apenas_para_cnes(monkeypatch) -> None:
    clients = []

    def fake_async_client(**kwargs):
        clients.append(kwargs)
        return object()

    monkeypatch.setattr("cnes_client.client.AsyncClient", fake_async_client)
    client = CNESClient()

    client._criar_client_soap(CNESServico.CNES)
    client._criar_client_soap(CNESServico.LEITO)

    assert clients[0]["settings"].strict is False
    assert clients[1]["settings"] is None

    await client.close()
