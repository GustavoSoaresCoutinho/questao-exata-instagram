"""Publica um vídeo pronto (Reel e/ou story) no @questaoexata pela API oficial.
Uso: python reels/publicar_video.py <url_base_raw>   (lê reels/pedido.json)"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import postador as P

def esperar(cid, tk, cfg):
    for _ in range(40):
        r = P.api("GET", cid, {"fields": "status_code,status", "access_token": tk}, cfg)
        st = r.get("status_code")
        print("processando:", st)
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise SystemExit(f"A Meta recusou o vídeo ({st}): {r.get('status', '')}")
        time.sleep(15)
    raise SystemExit("A Meta demorou demais para processar o vídeo.")

def main():
    base = sys.argv[1].rstrip("/")
    cfg = P.config()
    ped = json.load(open("reels/pedido.json", encoding="utf-8"))
    tk = P.obter_token()
    ig = P.id_conta_fixo(cfg)
    url = f"{base}/{ped['video']}"
    lim = P.api("GET", f"{ig}/content_publishing_limit", {"fields": "quota_usage,config", "access_token": tk}, cfg)
    print("limite:", json.dumps(lim))
    open("registro/videos-limite.json", "w").write(json.dumps(lim))
    reg_path = "registro/videos-publicados.json"
    reg = json.load(open(reg_path, encoding="utf-8")) if os.path.exists(reg_path) else []
    for tipo in ped["publicar_como"]:
        if any(r.get("video") == ped["video"] and r.get("tipo") == tipo for r in reg):
            print("já publicado antes:", tipo); continue
        params = {"media_type": tipo, "video_url": url, "access_token": tk}
        if tipo == "REELS":
            params["caption"] = open(ped["legenda"], encoding="utf-8").read().strip()
            params["share_to_feed"] = "true"
            params["thumb_offset"] = str(ped.get("capa_ms", 0))
        c = P.api("POST", f"{ig}/media", params, cfg)
        esperar(c["id"], tk, cfg)
        pub = P.api("POST", f"{ig}/media_publish", {"creation_id": c["id"], "access_token": tk}, cfg)
        print("publicado", tipo, pub.get("id"))
        reg.append({"video": ped["video"], "tipo": tipo, "id": pub.get("id"), "quando": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})
        os.makedirs("registro", exist_ok=True)
        json.dump(reg, open(reg_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

try:
    main()
except BaseException as e:
    import traceback
    os.makedirs("registro", exist_ok=True)
    with open("registro/videos-erro.txt", "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + repr(e) + "\n" + traceback.format_exc() + "\n")
    raise
