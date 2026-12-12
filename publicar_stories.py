"""Publica os stories dos destaques (pasta stories-destaques/) pela API oficial.

Uso: python publicar_stories.py URL_BASE
Publica na ordem de stories-destaques/lista.json, um por vez, e anota em
registro/stories-publicados.json. Se rodar de novo, pula o que já saiu.
"""
import json
import os
import sys
import time

import postador as P

LISTA = os.path.join("stories-destaques", "lista.json")
REG = os.path.join("registro", "stories-publicados.json")


def main(url_base):
    cfg = P.config()
    ig, tk = P.segredos()
    lista = P.ler_json(LISTA, [])
    feitos = P.ler_json(REG, [])
    ja = {r["arquivo"] for r in feitos}
    lim = P.api("GET", f"{ig}/content_publishing_limit", {"fields": "quota_usage,config", "access_token": tk}, cfg)
    uso = (lim.get("data") or [{}])[0].get("quota_usage", 0)
    print(f"Limite usado antes: {uso} de 100 em 24 h")
    if uso + len([a for a in lista if a not in ja]) > 90:
        raise SystemExit("Perto do limite de 100 publicações em 24 h; parei para não arriscar.")
    for arq in lista:
        if arq in ja:
            print(f"Já publicado: {arq}")
            continue
        url = f"{url_base}/stories-destaques/{arq}"
        P.esperar_url(url)
        c = P.api("POST", f"{ig}/media", {"image_url": url, "media_type": "STORIES", "access_token": tk}, cfg)
        P.esperar_container(c["id"], tk, cfg)
        r = P.api("POST", f"{ig}/media_publish", {"creation_id": c["id"], "access_token": tk}, cfg)
        feitos.append({"arquivo": arq, "media_id": r.get("id"), "quando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        P.gravar_json(REG, feitos)
        print(f"Publicado: {arq} (id {r.get('id')})")
        time.sleep(15)
    print(f"Pronto: {len(feitos)} stories publicados.")


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"))
