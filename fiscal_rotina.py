"""Fiscal da rotina diária do @questaoexata.

Roda no fim da tarde, depois das tentativas da rotina. Confere no registro se o
Reel e os stories do dia saíram. Se não saíram, abre um aviso (issue) neste
repositório, e o GitHub manda e-mail para o dono. Quando um dia termina completo,
fecha o aviso sozinho.
Uso: python fiscal_rotina.py [teste]   (com "teste", só mostra o que faria)
"""
import datetime as dt
import json
import os
import sys
import urllib.request
from zoneinfo import ZoneInfo

PLANO = os.path.join("rotina-diaria", "plano.json")
REG = os.path.join("registro", "rotina-diaria.json")
TITULO = "Aviso: a rotina diária do Instagram não terminou hoje"


def ler(c, p):
    try:
        return json.load(open(c, encoding="utf-8"))
    except FileNotFoundError:
        return p


def github(metodo, caminho, dados=None):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{caminho}",
        data=json.dumps(dados).encode() if dados is not None else None, method=metodo,
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
                 "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read() or b"null")


def main(teste=False):
    plano, reg = ler(PLANO, {}), ler(REG, {"dias": {}})
    hoje = dt.datetime.now(ZoneInfo("America/Sao_Paulo")).date().isoformat()
    if not plano.get("ativo") or hoje < plano.get("comecar_em", "0000"):
        print(f"Rotina desligada ou ainda não começou ({plano.get('comecar_em')}). Nada a conferir.")
        return
    dia = reg.get("dias", {}).get(hoje, {})
    feitos = len(dia.get("feitos", []))
    previsto = 1 + len(dia.get("lote", [])) if dia.get("lote") else 11
    if dia.get("concluido"):
        print(f"{hoje}: rotina completa ({feitos} publicações).")
        abertos = [] if teste else [i for i in github("GET", "/issues?state=open&per_page=100")
                                    if i.get("title") == TITULO and "pull_request" not in i]
        for i in abertos:
            github("POST", f"/issues/{i['number']}/comments", {"body": f"A rotina de {hoje} terminou completa. Fechei este aviso sozinho."})
            github("PATCH", f"/issues/{i['number']}", {"state": "closed"})
        return
    pausas = dia.get("pausas", [])
    motivo = pausas[-1]["motivo"] if pausas else "a automação do GitHub não rodou ou parou no meio"
    texto = (f"@GustavoSoaresCoutinho, a rotina de {hoje} não terminou: saíram {feitos} de {previsto} "
             f"publicações (1 Reel + stories).\n\nMotivo registrado: `{motivo}`\n\n"
             "Se o motivo for o perfil fora do normal, nada foi publicado de propósito. "
             "Me avise no Claude Duet que eu confiro. Este aviso fecha sozinho no próximo dia completo.")
    print(texto)
    if teste:
        print("Teste: nenhum aviso aberto.")
        return
    github("POST", "/issues", {"title": TITULO, "body": texto})
    raise SystemExit(1)


if __name__ == "__main__":
    main(teste=len(sys.argv) > 1 and sys.argv[1] == "teste")
