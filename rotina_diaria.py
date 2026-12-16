"""Rotina diária do @questaoexata: 1 Reel + 10 stories dos destaques por dia.

Uso: python rotina_diaria.py URL_BASE [teste]

Regras (pedido do Gustavo em 12/12/2026):
- Primeiro sai um Reel novo por dia, no feed, na ordem de rotina-diaria/plano.json.
- Quando todos os Reels novos tiverem saído, todo dia um Reel já publicado vai para
  os stories, em ciclo.
- Os 49 stories dos destaques saem 10 por dia, na ordem. O último lote do ciclo
  termina no 49º e o ciclo seguinte recomeça do primeiro.
- Antes de publicar qualquer coisa, confere se o perfil responde normalmente pela API
  (dados da conta, últimas publicações e limite de publicações). Se algo falhar,
  não publica nada naquele dia.
- Se a automação rodar de novo no mesmo dia, só termina o que faltou, sem repetir.
Com "teste", só faz a conferência do perfil e mostra o que sairia hoje.
"""
import datetime as dt
import json
import os
import sys
import time
from zoneinfo import ZoneInfo

import postador as P

PLANO = os.path.join("rotina-diaria", "plano.json")
REG = os.path.join("registro", "rotina-diaria.json")
VIDEOS = os.path.join("registro", "videos-publicados.json")
FOLGA = 5


def conferir_perfil(ig, tk, cfg):
    """Devolve (ok, motivo, vagas_no_limite). Só leituras."""
    try:
        conta = P.api("GET", ig, {"fields": "username,media_count", "access_token": tk}, cfg)
        nome = conta.get("username")
        if not nome:
            return False, "a API não devolveu o nome do perfil", 0
        ult = P.api("GET", f"{ig}/media", {"fields": "id,permalink", "limit": "1", "access_token": tk}, cfg)
        if not (ult.get("data") or [{}])[0].get("permalink"):
            return False, "o perfil não devolveu as publicações", 0
        lim = P.api("GET", f"{ig}/content_publishing_limit",
                    {"fields": "quota_usage,config", "access_token": tk}, cfg)
        d = (lim.get("data") or [{}])[0]
        uso = d.get("quota_usage", 0)
        total = (d.get("config") or {}).get("quota_total", 100)
        print(f"Perfil @{nome} normal: {conta.get('media_count')} publicações, "
              f"limite {uso} de {total} nas últimas 24 h.")
        return True, "", max(0, total - FOLGA - uso)
    except SystemExit as e:
        return False, str(e), 0


def publicar_video(ig, tk, cfg, url, tipo, legenda=None):
    params = {"media_type": tipo, "video_url": url, "access_token": tk}
    if tipo == "REELS":
        params["caption"] = legenda
        params["share_to_feed"] = "true"
        params["thumb_offset"] = "500"
    c = P.api("POST", f"{ig}/media", params, cfg)
    for _ in range(40):
        r = P.api("GET", c["id"], {"fields": "status_code,status", "access_token": tk}, cfg)
        if r.get("status_code") == "FINISHED":
            break
        if r.get("status_code") in ("ERROR", "EXPIRED"):
            raise SystemExit(f"A Meta recusou o vídeo: {r.get('status', '')}")
        time.sleep(15)
    else:
        raise SystemExit("A Meta demorou demais para processar o vídeo.")
    return P.api("POST", f"{ig}/media_publish", {"creation_id": c["id"], "access_token": tk}, cfg).get("id")


def agora():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def main(base, teste=False):
    cfg = P.config()
    plano = P.ler_json(PLANO, {})
    hoje = dt.datetime.now(ZoneInfo("America/Sao_Paulo")).date().isoformat()
    stories = plano["stories"]
    for arq in stories:
        if not os.path.exists(os.path.join("stories-destaques", arq)):
            raise SystemExit(f"Falta o story {arq}")
    for r in plano["reels_novos"]:
        for f in (r["video"], r["legenda"]):
            if not os.path.exists(f):
                raise SystemExit(f"Falta o arquivo {f}")
    print(f"Hoje (Brasília): {hoje} | ativo: {plano.get('ativo')} | começa em {plano.get('comecar_em')}")
    if not plano.get("ativo") and not teste:
        # pausada: não chama a API da Meta (nem para conferir o perfil)
        print("Desligado (ativo: false). Nada publicado e a API não foi chamada.")
        return

    reg = P.ler_json(REG, {"proximo_story": 0, "proximo_reel_story": 0, "dias": {}})
    dia = reg["dias"].get(hoje, {})
    if dia.get("concluido") and not teste:
        print("A rotina de hoje já foi concluída.")
        return

    ig, tk = P.segredos()
    ok, motivo, vagas = conferir_perfil(ig, tk, cfg)
    if not ok:
        print(f"Perfil fora do normal ({motivo}). Nada publicado hoje.")
        if not teste:
            dia.setdefault("pausas", []).append({"quando": agora(), "motivo": motivo[:300]})
            reg["dias"][hoje] = dia
            P.gravar_json(REG, reg)
        return

    # o que sai hoje (fica gravado, para as retomadas do dia não mudarem o lote)
    if "lote" not in dia:
        i = reg["proximo_story"] % len(stories)
        fim = min(i + plano.get("stories_por_dia", 10), len(stories))
        dia["lote"] = stories[i:fim]
        prox_story = fim % len(stories)
        videos = P.ler_json(VIDEOS, [])
        feitos = {v["video"] for v in videos if v.get("tipo") == "REELS"}
        novos = [r for r in plano["reels_novos"] if r["video"] not in feitos]
        if novos:
            dia["reel"] = {"video": novos[0]["video"], "legenda": novos[0]["legenda"], "tipo": "REELS"}
            prox_reel = reg["proximo_reel_story"]
        else:
            lista = plano["reels_nos_stories"]
            j = reg["proximo_reel_story"] % len(lista)
            dia["reel"] = {"video": lista[j], "tipo": "STORIES"}
            prox_reel = (j + 1) % len(lista)
        dia.setdefault("feitos", [])
    else:
        prox_story = prox_reel = None

    print(f"Hoje sai: {dia['reel']['video']} ({'feed' if dia['reel']['tipo'] == 'REELS' else 'stories'}) "
          f"+ {len(dia['lote'])} stories ({dia['lote'][0]} até {dia['lote'][-1]}).")
    if teste:
        print("Teste: nada foi publicado.")
        return
    if not plano.get("ativo"):
        print("Desligado (ativo: false). Nada publicado.")
        return
    if hoje < plano.get("comecar_em", "0000"):
        print(f"Começa em {plano.get('comecar_em')}. Nada publicado hoje.")
        return
    if prox_story is not None:
        reg["proximo_story"], reg["proximo_reel_story"] = prox_story, prox_reel
    reg["dias"][hoje] = dia
    P.gravar_json(REG, reg)

    feitos = {f["item"] for f in dia["feitos"]}
    pendentes = ([] if dia["reel"]["video"] in feitos else ["reel"]) + [a for a in dia["lote"] if a not in feitos]
    print(f"Faltam {len(pendentes)} publicações hoje; cabem {vagas} no limite agora.")
    for item in pendentes[:vagas]:
        if item == "reel":
            r = dia["reel"]
            leg = open(r["legenda"], encoding="utf-8").read().strip() if r["tipo"] == "REELS" else None
            mid = publicar_video(ig, tk, cfg, f"{base}/{r['video']}", r["tipo"], leg)
            nome = r["video"]
            vids = P.ler_json(VIDEOS, [])
            vids.append({"video": r["video"], "tipo": r["tipo"], "id": mid, "quando": agora()})
            P.gravar_json(VIDEOS, vids)
        else:
            url = f"{base}/stories-destaques/{item}"
            P.esperar_url(url)
            c = P.api("POST", f"{ig}/media", {"image_url": url, "media_type": "STORIES", "access_token": tk}, cfg)
            P.esperar_container(c["id"], tk, cfg)
            mid = P.api("POST", f"{ig}/media_publish", {"creation_id": c["id"], "access_token": tk}, cfg).get("id")
            nome = item
        dia["feitos"].append({"item": nome, "id": mid, "quando": agora()})
        reg["dias"][hoje] = dia
        P.gravar_json(REG, reg)
        print(f"Publicado: {nome} (id {mid})")
        time.sleep(90)  # ritmo bem calmo entre uma publicação e outra
    feitos = {f["item"] for f in dia["feitos"]}
    if dia["reel"]["video"] in feitos and all(a in feitos for a in dia["lote"]):
        dia["concluido"] = True
        for d in sorted(reg["dias"])[:-30]:
            reg["dias"].pop(d, None)
        reg["dias"][hoje] = dia
        P.gravar_json(REG, reg)
        print("Rotina de hoje concluída.")
    else:
        print("Faltou parte; a próxima rodada do dia termina.")


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"), teste=len(sys.argv) > 2 and sys.argv[2] == "teste")
