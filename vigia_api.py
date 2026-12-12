"""Vigia da API do Instagram do Questão Exata.

Faz uma única leitura (não publica nada e não gasta o limite de publicações).
Se a Meta bloquear o acesso de novo, abre um aviso (issue) neste repositório,
e o GitHub manda e-mail para o dono. Quando o acesso volta, fecha o aviso sozinho.
"""
import json
import os
import urllib.request

import postador as P

TITULO = "Aviso: a API do Instagram parou de funcionar"


def github(metodo, caminho, dados=None):
    req = urllib.request.Request(
        f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{caminho}",
        data=json.dumps(dados).encode() if dados is not None else None,
        method=metodo,
        headers={
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read() or b"null")


def avisos_abertos():
    return [i for i in github("GET", "/issues?state=open&per_page=100")
            if i.get("title") == TITULO and "pull_request" not in i]


def main():
    cfg = P.config()
    ig, tk = P.segredos()
    try:
        lim = P.api("GET", f"{ig}/content_publishing_limit",
                    {"fields": "quota_usage,config", "access_token": tk}, cfg)
        uso = ((lim.get("data") or [{}])[0]).get("quota_usage", "?")
        print(f"API funcionando. Publicações nas últimas 24 h: {uso} de 100.")
        for i in avisos_abertos():
            github("POST", f"/issues/{i['number']}/comments",
                   {"body": "A API voltou a funcionar. Fechei este aviso sozinho."})
            github("PATCH", f"/issues/{i['number']}", {"state": "closed"})
    except SystemExit as e:
        motivo = str(e)
        print(f"API com problema: {motivo}")
        if not avisos_abertos():
            corpo = (
                "@GustavoSoaresCoutinho, a API do Instagram do @questaoexata parou de responder, "
                "então as publicações automáticas estão paradas.\n\n"
                f"Resposta da Meta: `{motivo}`\n\n"
                "O que fazer: entre em developers.facebook.com pelo seu celular, com a sua conta. "
                "Se aparecer um pedido para confirmar a conta, conclua por lá. "
                "Depois me avise no Claude Duet. Este aviso fecha sozinho quando a API voltar."
            )
            github("POST", "/issues", {"title": TITULO, "body": corpo})
        raise SystemExit(1)


if __name__ == "__main__":
    main()
