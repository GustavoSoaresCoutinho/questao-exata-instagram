"""Republica todo dia nos stories os 49 stories dos destaques, pela API oficial.

Uso: python republicar_stories.py URL_BASE [teste]
Lê stories-destaques/diario.json (lista na ordem dos destaques e o botão "ativo").
Publica uma vez por dia (data de Brasília) e anota em registro/stories-diarios.json.
Se a automação rodar de novo no mesmo dia, continua de onde parou e nunca repete
um story já publicado naquele dia. Se o limite de 100 publicações em 24 h não
couber, publica só o que cabe e as próximas rodadas do dia terminam o resto.
Com "teste", só confere o limite e os arquivos, sem publicar nada.
"""
import datetime as dt
import json
import os
import sys
import time
from zoneinfo import ZoneInfo

import postador as P

DIARIO = os.path.join("stories-destaques", "diario.json")
REG = os.path.join("registro", "stories-diarios.json")
LIMITE = 100
FOLGA = 5  # deixa espaço para o postador de posts


def main(url_base, teste=False):
    cfg = P.config()
    d = P.ler_json(DIARIO, {})
    hoje = dt.datetime.now(ZoneInfo("America/Sao_Paulo")).date().isoformat()
    lista = d.get("stories", [])
    print(f"Hoje (Brasília): {hoje} | {len(lista)} stories na lista | ativo: {d.get('ativo')}")
    for arq in lista:
        if not os.path.exists(os.path.join("stories-destaques", arq)):
            raise SystemExit(f"Falta o arquivo {arq}")
    if not d.get("ativo") and not teste:
        print("Desligado (ativo: false). Nada publicado.")
        return
    if hoje < d.get("comecar_em", "0000") and not teste:
        print(f"Começa em {d.get('comecar_em')}. Nada publicado hoje.")
        return
    reg = P.ler_json(REG, {})
    feitos_hoje = reg.get(hoje, [])
    ja = {r["arquivo"] for r in feitos_hoje}
    faltam = [a for a in lista if a not in ja]
    ig, tk = P.segredos()
    lim = P.api("GET", f"{ig}/content_publishing_limit", {"fields": "quota_usage,config", "access_token": tk}, cfg)
    dados = (lim.get("data") or [{}])[0]
    uso = dados.get("quota_usage", 0)
    total = (dados.get("config") or {}).get("quota_total", LIMITE)
    cabe = max(0, total - FOLGA - uso)
    print(f"Limite: {uso} de {total} usados nas últimas 24 h | cabem {cabe} | faltam hoje {len(faltam)}")
    if teste:
        print("Teste: nada foi publicado.")
        return
    if not faltam:
        print("Os stories de hoje já saíram.")
        return
    if cabe < len(faltam):
        print(f"Não cabem todos agora; publico {cabe} e a próxima rodada do dia continua.")
    for arq in faltam[:cabe]:
        url = f"{url_base}/stories-destaques/{arq}"
        P.esperar_url(url)
        c = P.api("POST", f"{ig}/media", {"image_url": url, "media_type": "STORIES", "access_token": tk}, cfg)
        P.esperar_container(c["id"], tk, cfg)
        r = P.api("POST", f"{ig}/media_publish", {"creation_id": c["id"], "access_token": tk}, cfg)
        feitos_hoje.append({"arquivo": arq, "media_id": r.get("id"),
                            "quando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        reg[hoje] = feitos_hoje
        for dia in sorted(reg)[:-14]:  # guarda só as 2 últimas semanas
            reg.pop(dia, None)
        P.gravar_json(REG, reg)
        print(f"Publicado: {arq} (id {r.get('id')})")
        time.sleep(40)  # ritmo calmo, para a Meta não ver como atividade incomum
    print(f"Hoje: {len(feitos_hoje)} de {len(lista)} publicados.")


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"), teste=len(sys.argv) > 2 and sys.argv[2] == "teste")
