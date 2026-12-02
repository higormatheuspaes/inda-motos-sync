import base64
import time
import requests
import config

# Documentação: https://docs-v2.api.magazord.com.br/
TIPO_ESTOQUE_FISICO = 1
OPERACAO_AJUSTE = 0
OPERACAO_ENTRADA = 1
ORIGEM_ENTRADA_ACERTO_SEM_VALORIZACAO = 1
ITENS_POR_PAGINA = 100  # máximo que a API devolve por chamada


def _headers():
    credencial = f"{config.MAGAZORD_TOKEN}:{config.MAGAZORD_SENHA}"
    token_b64 = base64.b64encode(credencial.encode()).decode()
    return {
        "Authorization": f"Basic {token_b64}",
        "Content-Type": "application/json",
    }


def _url(caminho):
    return f"{config.MAGAZORD_BASE_URL.rstrip('/')}/api{caminho}"


def _exigir(valor, nome):
    if not valor:
        raise RuntimeError(f"{nome} não configurado no .env")
    return valor


def _get(caminho, params):
    resp = requests.get(_url(caminho), params=params, headers=_headers(), timeout=60)
    resp.raise_for_status()
    return resp.json()


def _listar_tudo(caminho, params):
    """Junta todas as páginas de uma listagem da Magazord.

    A API devolve no máximo 100 itens por chamada (mesmo pedindo limit maior)
    e ignora o parâmetro page: a paginação é feita por offset (verificado em
    02/12/2026, quando o catálogo passou de 100 itens e a sincronização parou).
    """
    itens = []
    while True:
        resp = _get(caminho, {**params, "limit": ITENS_POR_PAGINA, "offset": len(itens)})
        pagina = resp["data"]
        itens.extend(pagina)
        if not pagina or len(itens) >= resp["total"]:
            break
    if len(itens) < resp["total"]:
        raise RuntimeError("listagem da Magazord incompleta; sincronização cancelada")
    return itens


def listar_produtos_magazord():
    tabela = _exigir(config.MAGAZORD_TABELA_PRECO, "MAGAZORD_TABELA_PRECO")
    deposito = _exigir(config.MAGAZORD_DEPOSITO, "MAGAZORD_DEPOSITO")
    precos = _listar_tudo("/v1/listPreco", {"tabelaPreco": tabela})
    estoques = _listar_tudo("/v1/listEstoque", {})

    catalogo = {}
    for p in precos:
        preco = p.get("precoVenda")
        catalogo[p["produto"]] = {
            "nome": p["produtoNome"],
            "preco": float(preco) if preco is not None else None,
            "estoque": None,
        }
    for e in estoques:
        if e["deposito"] != deposito:
            continue
        item = catalogo.setdefault(e["produto"], {"nome": e["descricaoProduto"], "preco": None, "estoque": None})
        item["estoque"] = int(e["quantidadeFisica"] or 0)
    return catalogo


def _post(caminho, payload):
    for espera in (0, 2, 5, 10):
        time.sleep(espera)
        resp = requests.post(_url(caminho), json=payload, headers=_headers(), timeout=15)
        if resp.status_code != 429:
            return resp
    return resp


def atualizar_estoque(sku, quantidade, criar_registro=False):
    """POST /v1/estoque.

    Por padrão ajusta o estoque físico do produto para a quantidade informada
    (idempotente). Quando criar_registro=True (produto sem registro de estoque
    na Magazord ainda), usa uma Entrada em vez de Ajuste — a Magazord não cria
    o registro com uma Ajuste de quantidade 0, mas aceita numa Entrada
    (confirmado com a Magazord em 12/10/2026, testado com os SKUs 2 e 7).
    """
    payload = {
        "produto": sku,
        "deposito": _exigir(config.MAGAZORD_DEPOSITO, "MAGAZORD_DEPOSITO"),
        "quantidade": int(quantidade),
        "tipo": TIPO_ESTOQUE_FISICO,
        "tipoOperacao": OPERACAO_ENTRADA if criar_registro else OPERACAO_AJUSTE,
    }
    if criar_registro:
        payload["origemMovimento"] = ORIGEM_ENTRADA_ACERTO_SEM_VALORIZACAO
    return _post("/v1/estoque", payload)


def atualizar_preco(sku, preco):
    """POST /v1/preco: o corpo é uma lista (máx. 100 itens); aqui vai um item por chamada."""
    payload = [{
        "produto": sku,
        "tabelaPreco": _exigir(config.MAGAZORD_TABELA_PRECO, "MAGAZORD_TABELA_PRECO"),
        "precoVenda": float(preco),
    }]
    return _post("/v1/preco", payload)
