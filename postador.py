#!/usr/bin/env python3
"""
Postador do Instagram do Questão Exata.

Usa SOMENTE a API oficial da Meta: "Instagram API com login do Instagram"
(graph.instagram.com, publicação de conteúdo). Não precisa de Página do Facebook.
Nada de robô de navegador nem biblioteca não oficial: é isso que protege a conta.

Comandos:
  python postador.py previa            -> gera as imagens de prévia de todas as questões da fila em previas/
  python postador.py previa DT-0007    -> gera a prévia só dessa questão
  python postador.py testar            -> confere se o token e o ID do Instagram funcionam (não publica nada)
  python postador.py preparar          -> escolhe a próxima questão e gera as imagens em posts/ (não publica)
  python postador.py publicar URL_BASE -> publica no Instagram o que o "preparar" deixou pronto
  python postador.py renovar           -> renova o token (vale 60 dias; o GitHub renova toda semana)

Segredo (fica no GitHub, em Settings > Secrets, nunca neste arquivo):
  IG_ACCESS_TOKEN  -> o token gerado no painel da Meta (botão "Generate token")

Como o token do Instagram vale 60 dias, o postador o renova sozinho toda semana.
O token renovado fica em registro/token.enc, CRIPTOGRAFADO com uma chave que sai do
segredo IG_ACCESS_TOKEN. Sem o segredo, o arquivo é inútil para quem olhar o repositório.
"""

import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont

RAIZ = os.path.dirname(os.path.abspath(__file__))
CAMINHO_CONFIG = os.path.join(RAIZ, "config.json")
CAMINHO_FILA = os.path.join(RAIZ, "fila", "questoes.json")
CAMINHO_REGISTRO = os.path.join(RAIZ, "registro", "publicadas.json")
CAMINHO_PENDENTE = os.path.join(RAIZ, "registro", "pendente.json")
CAMINHO_TOKEN = os.path.join(RAIZ, "registro", "token.enc")
CAMINHO_TOKEN_INFO = os.path.join(RAIZ, "registro", "token-info.json")
PASTA_POSTS = os.path.join(RAIZ, "posts")
PASTA_PREVIAS = os.path.join(RAIZ, "previas")
PASTA_FONTES = os.path.join(RAIZ, "fontes")

LARGURA, ALTURA = 1080, 1350  # formato retrato 4:5, o que mais aparece no feed
MARGEM = 72


# ----------------------------------------------------------------- utilidades

def ler_json(caminho, padrao):
    if not os.path.exists(caminho):
        return padrao
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def gravar_json(caminho, dados):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
        f.write("\n")


def config():
    return ler_json(CAMINHO_CONFIG, {})


def fila():
    return ler_json(CAMINHO_FILA, [])


def registro():
    return ler_json(CAMINHO_REGISTRO, [])


def agora(cfg):
    return datetime.now(ZoneInfo(cfg.get("fuso_horario", "America/Sao_Paulo")))


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


_fontes = {}


def fonte(peso, tamanho):
    chave = (peso, tamanho)
    if chave not in _fontes:
        arquivo = {
            "regular": "Inter-Regular.otf",
            "medio": "Inter-Medium.otf",
            "semi": "Inter-SemiBold.otf",
            "negrito": "Inter-Bold.otf",
            "extra": "Inter-ExtraBold.otf",
        }[peso]
        _fontes[chave] = ImageFont.truetype(os.path.join(PASTA_FONTES, arquivo), tamanho)
    return _fontes[chave]


def quebrar(texto, f, largura):
    """Quebra o texto em linhas que cabem na largura, respeitando os parágrafos."""
    linhas = []
    for paragrafo in texto.replace("\r", "").split("\n"):
        palavras = paragrafo.split()
        if not palavras:
            linhas.append("")
            continue
        atual = ""
        for p in palavras:
            teste = p if not atual else atual + " " + p
            if f.getlength(teste) <= largura:
                atual = teste
            else:
                if atual:
                    linhas.append(atual)
                # palavra maior que a linha inteira (raro): corta
                while f.getlength(p) > largura:
                    corte = len(p)
                    while corte > 1 and f.getlength(p[:corte]) > largura:
                        corte -= 1
                    linhas.append(p[:corte])
                    p = p[corte:]
                atual = p
        linhas.append(atual)
    return linhas


def altura_linha(f):
    return int(f.size * 1.38)


# ----------------------------------------------------------------- desenho

class Tela:
    """Quadro no visual da marca: degradê roxo-azul com grade leve, igual aos posts do perfil."""

    def __init__(self, cfg):
        self.cfg = cfg
        c = cfg["cores"]
        self.cor = {k: hex_rgb(v) for k, v in c.items() if isinstance(v, str) and v.startswith("#")}
        self.img = fundo_marca(self.cor)
        self.d = ImageDraw.Draw(self.img)

    def translucido(self, caixa, raio, preenchimento, contorno=None, largura=2):
        camada = Image.new("RGBA", self.img.size, (0, 0, 0, 0))
        ImageDraw.Draw(camada).rounded_rectangle(caixa, radius=raio, fill=preenchimento,
                                                 outline=contorno, width=largura)
        self.img.alpha_composite(camada)
        self.d = ImageDraw.Draw(self.img)

    def cabecalho(self, codigo, pagina, total):
        d, cor = self.d, self.cor
        x, y = MARGEM, 60
        logo_marca(self.img, x, y, 56)
        self.d = d = ImageDraw.Draw(self.img)
        f = fonte("negrito", 34)
        d.text((x + 74, y + 8), self.cfg.get("nome_exibicao", "Questão Exata"), font=f, fill=cor["texto"])
        if codigo:
            fc = fonte("semi", 28)
            w = fc.getlength(codigo) + 44
            x2 = LARGURA - MARGEM - w
            self.translucido((x2, y + 2, LARGURA - MARGEM, y + 54), 26, (255, 255, 255, 38),
                             (255, 255, 255, 110), 2)
            self.d.text((x2 + 22, y + 11), codigo, font=fc, fill=cor["texto"])
        if total > 1:
            fp = fonte("medio", 24)
            t = f"{pagina}/{total}"
            self.d.text((LARGURA / 2 - fp.getlength(t) / 2, ALTURA - 82), t, font=fp, fill=cor["texto_suave"])

    def etiquetas(self, q, y):
        cor = self.cor
        info = " · ".join(str(v) for v in [q.get("banca"), q.get("ano"), q.get("orgao"), q.get("cargo")] if v)
        f = fonte("medio", 28)
        for linha in quebrar(info, f, LARGURA - 2 * MARGEM)[:2]:
            self.d.text((MARGEM, y), linha, font=f, fill=cor["texto_suave"])
            y += 40
        materia = q.get("materia", "")
        assunto = q.get("assunto", "")
        rotulo = materia + (f" — {assunto}" if assunto else "")
        if rotulo:
            fm = fonte("semi", 28)
            linhas = quebrar(rotulo, fm, LARGURA - 2 * MARGEM - 48)[:2]
            alt = 26 + 40 * len(linhas)
            larg = max(fm.getlength(l) for l in linhas) + 48
            y += 8
            self.translucido((MARGEM, y, MARGEM + larg, y + alt), 18, (255, 255, 255, 34),
                             (255, 255, 255, 90), 2)
            yy = y + 13
            for l in linhas:
                self.d.text((MARGEM + 24, yy), l, font=fm, fill=cor["destaque"])
                yy += 40
            y += alt
        return y + 30

    def rodape(self, texto):
        """Rodapé como nos posts: @perfil à esquerda e a pílula clara à direita."""
        cor = self.cor
        y = ALTURA - 104
        self.d.text((MARGEM, y + 14), self.cfg.get("perfil", "@questaoexata"), font=fonte("medio", 26),
                    fill=cor["texto_suave"])
        fp = fonte("semi", 28)
        w = fp.getlength(texto) + 56
        x2 = LARGURA - MARGEM - w
        self.translucido((x2, y, LARGURA - MARGEM, y + 58), 29, (236, 238, 248, 235))
        self.d.text((x2 + 28, y + 13), texto, font=fp, fill=cor["destaque_texto"])

    def pilula_site(self, y):
        cor = self.cor
        site = self.cfg.get("site", "questaoexata.com.br")
        fp = fonte("negrito", 36)
        w = fp.getlength(site) + 80
        x = LARGURA / 2 - w / 2
        self.translucido((x, y, x + w, y + 76), 38, cor["pilula"] + (255,), (255, 255, 255, 140), 2)
        self.d.text((x + 40, y + 17), site, font=fp, fill=(255, 255, 255))

    def bloco_texto(self, linhas, f, y, cor_txt=None):
        for l in linhas:
            if l:
                self.d.text((MARGEM, y), l, font=f, fill=cor_txt or self.cor["texto"])
            y += altura_linha(f)
        return y

    def salvar(self, caminho):
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        self.img.convert("RGB").save(caminho, "JPEG", quality=93, optimize=True, progressive=False)


_fundo_cache = {}


def fundo_marca(cor):
    """Degradê diagonal roxo -> azul, brilho rosado embaixo e grade bem leve (cache por cores)."""
    chave = (cor["grad_inicio"], cor["grad_fim"], cor["brilho"])
    if chave not in _fundo_cache:
        w, h = LARGURA, ALTURA
        pequeno = Image.new("RGB", (w // 6, h // 6))
        px = pequeno.load()
        a, b, g = cor["grad_inicio"], cor["grad_fim"], cor["brilho"]
        pw, ph = pequeno.size
        for j in range(ph):
            for i in range(pw):
                t = min(1.0, max(0.0, (i / pw) * 0.55 + (j / ph) * 0.45))
                r = [a[k] + (b[k] - a[k]) * t for k in range(3)]
                dx, dy = i / pw - 0.05, j / ph - 0.95
                gl = max(0.0, 1 - (dx * dx + dy * dy) ** 0.5 / 0.75) ** 2 * 0.55
                px[i, j] = tuple(int(r[k] + (g[k] - r[k]) * gl) for k in range(3))
        base = pequeno.resize((w, h), Image.BICUBIC).convert("RGBA")
        grade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dg = ImageDraw.Draw(grade)
        for x in range(0, w, 54):
            dg.line((x, 0, x, h), fill=(255, 255, 255, 13), width=1)
        for y in range(0, h, 54):
            dg.line((0, y, w, y), fill=(255, 255, 255, 13), width=1)
        base.alpha_composite(grade)
        _fundo_cache[chave] = base
    return _fundo_cache[chave].copy()


def logo_marca(img, x, y, lado):
    """Selo da marca: quadrado arredondado azul com a estrela de quatro pontas branca."""
    esc = 4
    L = lado * esc
    selo = Image.new("RGBA", (L, L), (0, 0, 0, 0))
    grad = Image.new("RGBA", (L, L))
    gp = grad.load()
    c1, c2 = (124, 92, 255), (34, 200, 255)
    for j in range(L):
        for i in range(0, L):
            t = (i + j) / (2 * L)
            gp[i, j] = tuple(int(c1[k] + (c2[k] - c1[k]) * t) for k in range(3)) + (255,)
    mascara = Image.new("L", (L, L), 0)
    ImageDraw.Draw(mascara).rounded_rectangle((0, 0, L - 1, L - 1), radius=int(L * 0.24), fill=255)
    selo.paste(grad, (0, 0), mascara)
    ds = ImageDraw.Draw(selo)
    cx = cy = L / 2
    R, r = L * 0.32, L * 0.075
    import math
    estrela = []
    for k in range(200):
        t = math.pi * 2 * k / 200
        c, s_ = math.cos(t), math.sin(t)
        estrela.append((cx + R * (c ** 3 if c >= 0 else -((-c) ** 3)) * 1.0 + r * c,
                        cy + R * (s_ ** 3 if s_ >= 0 else -((-s_) ** 3)) * 1.0 + r * s_))
    ds.polygon(estrela, fill=(255, 255, 255, 255))
    selo = selo.resize((lado, lado), Image.LANCZOS)
    img.alpha_composite(selo, (int(x), int(y)))


def alternativas_da(q):
    if q.get("tipo") == "certo_errado":
        return None
    alts = q.get("alternativas") or {}
    if isinstance(alts, list):
        return [(chr(65 + i), t) for i, t in enumerate(alts)]
    return sorted(alts.items())


def medir_alternativas(alts, f, largura):
    """Devolve a altura total e as linhas de cada alternativa."""
    blocos = []
    total = 0
    for letra, texto in alts:
        linhas = quebrar(texto, f, largura - 84)
        h = max(64, altura_linha(f) * len(linhas)) + 22
        blocos.append((letra, linhas, h))
        total += h
    return total, blocos


def desenhar_alternativas(tela, blocos, f, y):
    d, cor = tela.d, tela.cor
    for letra, linhas, h in blocos:
        camada = Image.new("RGBA", tela.img.size, (0, 0, 0, 0))
        ImageDraw.Draw(camada).ellipse((MARGEM, y, MARGEM + 58, y + 58), fill=(255, 255, 255, 40),
                                       outline=(255, 255, 255, 150), width=2)
        tela.img.alpha_composite(camada)
        tela.d = d = ImageDraw.Draw(tela.img)
        fl = fonte("negrito", 28)
        d.text((MARGEM + 29 - fl.getlength(letra) / 2, y + 12), letra, font=fl, fill=cor["texto"])
        yy = y + max(0, (58 - altura_linha(f)) // 2) if len(linhas) == 1 else y
        for l in linhas:
            d.text((MARGEM + 84, yy), l, font=f, fill=cor["texto"])
            yy += altura_linha(f)
        y += h
    return y


def desenhar_certo_errado(tela, y):
    d, cor = tela.d, tela.cor
    f = fonte("extra", 40)
    larg = (LARGURA - 2 * MARGEM - 32) // 2
    for i, t in enumerate(["CERTO", "ERRADO"]):
        x = MARGEM + i * (larg + 32)
        tela.translucido((x, y, x + larg, y + 100), 24, (255, 255, 255, 36), (255, 255, 255, 150), 3)
        tela.d.text((x + larg / 2 - f.getlength(t) / 2, y + 26), t, font=f, fill=cor["texto"])
    return y + 100


def dividir_em_frases(texto):
    return [p for p in re.split(r"(?<=[\.\;\:\?\!])\s+", texto) if p]


def gerar_slides(q, cfg, pasta):
    """Gera as imagens do carrossel de uma questão. Devolve a lista de caminhos."""
    largura_txt = LARGURA - 2 * MARGEM
    topo_conteudo_estimado = 330  # cabeçalho + etiquetas
    base = ALTURA - 150
    alts = alternativas_da(q)
    enunciado = q["enunciado"].strip()

    plano = []  # cada item: ("enunciado", linhas, fonte) / ("alts", blocos, fonte) / ...

    # 1) tenta tudo num slide só, diminuindo a letra até 30 px
    coube = False
    for tam in range(52, 29, -2):
        f = fonte("regular", tam)
        linhas = quebrar(enunciado, f, largura_txt)
        h = len(linhas) * altura_linha(f) + 36
        if alts:
            fa = fonte("regular", max(28, tam - 4))
            ha, blocos = medir_alternativas(alts, fa, largura_txt)
            h += ha
        else:
            h += 100
        if topo_conteudo_estimado + h <= base:
            plano.append(("tudo", linhas, f, blocos if alts else None, fa if alts else None))
            coube = True
            break

    if not coube:
        # 2) enunciado em um ou mais slides, alternativas em outro
        f = fonte("regular", 36)
        frases = dividir_em_frases(enunciado)
        pedaco, pedacos = "", []
        for fr in frases:
            teste = (pedaco + " " + fr).strip()
            h = len(quebrar(teste, f, largura_txt)) * altura_linha(f)
            limite = base - (topo_conteudo_estimado if not pedacos else 200)
            if h <= limite:
                pedaco = teste
            else:
                if pedaco:
                    pedacos.append(pedaco)
                pedaco = fr
        if pedaco:
            pedacos.append(pedaco)
        if alts:
            for tam in range(38, 25, -2):
                fa = fonte("regular", tam)
                ha, blocos = medir_alternativas(alts, fa, largura_txt)
                if 230 + ha <= base:
                    break
        else:
            ha, blocos, fa = 100, None, None
        # se o último pedaço do enunciado cabe junto com as alternativas, junta os dois
        ultimo = quebrar(pedacos[-1], f, largura_txt) if pedacos else []
        juntar = False
        if len(pedacos) > 1:
            for tam in ([34, 32, 30, 28] if alts else [0]):
                if alts:
                    fa2 = fonte("regular", tam)
                    ha2, blocos2 = medir_alternativas(alts, fa2, largura_txt)
                else:
                    fa2, ha2, blocos2 = None, 100, None
                if 226 + len(ultimo) * altura_linha(f) + 36 + ha2 <= base:
                    juntar, fa, ha, blocos = True, fa2, ha2, blocos2
                    break
        for p in (pedacos[:-1] if juntar else pedacos):
            plano.append(("enunciado", quebrar(p, f, largura_txt), f))
        if juntar:
            plano.append(("tudo", ultimo, f, blocos, fa))
        elif alts:
            plano.append(("alts", blocos, fa))
        else:
            plano.append(("ce",))

    plano.append(("chamada",))
    if cfg.get("mostrar_gabarito_no_carrossel") and q.get("gabarito"):
        plano.append(("gabarito",))

    total = len(plano)
    caminhos = []
    for i, item in enumerate(plano, start=1):
        t = Tela(cfg)
        t.cabecalho(q.get("codigo", ""), i, total)
        tipo = item[0]
        if tipo in ("tudo", "enunciado") and i == 1:
            y = t.etiquetas(q, 150)
        else:
            y = 170
        if tipo == "tudo":
            _, linhas, f, blocos, fa = item
            if i > 1:
                t.d.text((MARGEM, y), "continuação", font=fonte("medio", 26), fill=t.cor["texto_suave"])
                y += 56
            y = t.bloco_texto(linhas, f, y) + 36
            if blocos:
                desenhar_alternativas(t, blocos, fa, y)
            else:
                desenhar_certo_errado(t, y)
            t.rodape("Arraste para o lado  →")
        elif tipo == "enunciado":
            _, linhas, f = item
            if i > 1:
                t.d.text((MARGEM, y), "continuação", font=fonte("medio", 26), fill=t.cor["texto_suave"])
                y += 56
            t.bloco_texto(linhas, f, y)
            t.rodape("Arraste para o lado  →")
        elif tipo == "alts":
            _, blocos, fa = item
            t.d.text((MARGEM, y), "Alternativas", font=fonte("negrito", 34), fill=t.cor["texto"])
            desenhar_alternativas(t, blocos, fa, y + 70)
            t.rodape("Arraste para o lado  →")
        elif tipo == "ce":
            t.d.text((MARGEM, y), "Julgue o item:", font=fonte("negrito", 40), fill=t.cor["texto"])
            desenhar_certo_errado(t, y + 90)
            t.rodape("Arraste para o lado  →")
        elif tipo == "chamada":
            desenhar_chamada(t, q, cfg)
        elif tipo == "gabarito":
            desenhar_gabarito(t, q)
        caminho = os.path.join(pasta, f"{i:02d}.jpg")
        t.salvar(caminho)
        caminhos.append(caminho)
    return caminhos


def desenhar_chamada(t, q, cfg):
    cor = t.cor
    y = 330
    f1 = fonte("extra", 92)
    for i, l in enumerate(quebrar("Qual é a sua resposta?", f1, LARGURA - 2 * MARGEM)):
        t.d.text((MARGEM, y), l, font=f1, fill=cor["destaque"] if i else cor["texto"])
        y += 110
    y += 24
    pede = "Comente a alternativa que você marcaria." if alternativas_da(q) else "Comente: CERTO ou ERRADO?"
    f2 = fonte("medio", 40)
    for l in quebrar(pede, f2, LARGURA - 2 * MARGEM):
        t.d.text((MARGEM, y), l, font=f2, fill=cor["texto_suave"])
        y += 56
    y += 60
    caixa_h = 210
    t.translucido((MARGEM, y, LARGURA - MARGEM, y + caixa_h), 32, (255, 255, 255, 34), (255, 255, 255, 110), 2)
    t.d.text((MARGEM + 44, y + 40), "Gabarito comentado na", font=fonte("medio", 36), fill=cor["texto"])
    t.d.text((MARGEM + 44, y + 92), "Lupa do Fiscal", font=fonte("extra", 64), fill=cor["destaque"])
    t.pilula_site(y + caixa_h + 56)
    t.rodape("Link na bio")


def desenhar_gabarito(t, q):
    d, cor = t.d, t.cor
    d.text((MARGEM, 380), "Gabarito", font=fonte("medio", 48), fill=cor["texto_suave"])
    d.text((MARGEM, 450), str(q["gabarito"]), font=fonte("extra", 200), fill=cor["destaque"])
    t.rodape("Explicação completa na Lupa do Fiscal  ·  link na bio")


# ----------------------------------------------------------------- legenda

MODELOS_LEGENDA = [
    "Questão {banca}{ano} de {materia} 🧠\n\nVocê acertaria? Comente a resposta que você marcaria 👇\n\n"
    "O gabarito comentado está na Lupa do Fiscal, no site {site} (link na bio).\n\nCódigo: {codigo}",
    "Treino rápido de {materia} ✍️\n\n{banca_frase}Resolva e deixe sua resposta nos comentários.\n\n"
    "Quer conferir? Procure o código {codigo} no {site} e veja a Lupa do Fiscal (link na bio).",
    "Desafio do dia: {materia} 🎯\n\n{banca_frase}Arraste, pense e comente sua resposta antes de olhar o gabarito.\n\n"
    "Gabarito e comentário: {site}, código {codigo}. Link na bio.",
    "Será que você mata essa? 🔎\n\n{materia}{assunto_frase}. {banca_frase}\n"
    "Responda nos comentários e salve para revisar.\n\nResolução na Lupa do Fiscal: {site} (código {codigo}).",
]


def hashtags(q, cfg, semente):
    rnd = random.Random(semente)
    tags = list(cfg.get("hashtags_fixas", []))
    tags += cfg.get("hashtags_por_banca", {}).get(str(q.get("banca", "")).upper(), [])
    tags += cfg.get("hashtags_por_materia", {}).get(q.get("materia", ""), [])
    extras = list(cfg.get("hashtags_extras_rotativas", []))
    rnd.shuffle(extras)
    tags += extras
    vistos, final = set(), []
    for t in tags:
        if t.lower() not in vistos:
            vistos.add(t.lower())
            final.append(t)
    return final[: cfg.get("max_hashtags", 8)]


def legenda(q, cfg, indice):
    banca = q.get("banca", "")
    ano = q.get("ano", "")
    dados = {
        "banca": banca,
        "ano": f" {ano}" if ano else "",
        "materia": q.get("materia", "concurso"),
        "assunto_frase": f" ({q['assunto']})" if q.get("assunto") else "",
        "banca_frase": f"Banca {banca}{(' ' + str(ano)) if ano else ''}{(', ' + q['orgao']) if q.get('orgao') else ''}. " if banca else "",
        "site": cfg.get("site", "questaoexata.com.br"),
        "codigo": q.get("codigo", ""),
    }
    texto = MODELOS_LEGENDA[indice % len(MODELOS_LEGENDA)].format(**dados)
    texto = re.sub(r"[ \t]+", " ", texto).strip()
    return texto + "\n\n" + " ".join(hashtags(q, cfg, q.get("codigo", "") + str(indice)))


# ----------------------------------------------------------------- API oficial

def api(metodo, caminho, params, cfg, sem_versao=False):
    versao = "" if sem_versao else (cfg.get("versao_api") or "")
    if _eh_token_facebook(params.get("access_token", "")):
        # Token do Login Unificado (token de usuário do sistema, começa com EAA): API do Facebook.
        versao = versao or "v21.0"
        base = "https://graph.facebook.com/" + versao + "/"
    else:
        base = "https://graph.instagram.com/" + (versao + "/" if versao else "")
    dados = urllib.parse.urlencode(params).encode()
    url = base + caminho
    if metodo == "GET":
        req = urllib.request.Request(url + "?" + dados.decode(), method="GET")
    else:
        req = urllib.request.Request(url, data=dados, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        corpo = e.read().decode(errors="replace")
        try:
            erro = json.loads(corpo).get("error", {})
            msg = erro.get("message", corpo)
        except Exception:
            msg = corpo
        raise SystemExit(f"Erro da API do Instagram ({e.code}): {msg}")


# ----------------------------------------------------------------- token (60 dias, renovado sozinho)

def _chave(segredo):
    import base64
    import hashlib
    return base64.urlsafe_b64encode(hashlib.sha256(("questao-exata|" + segredo).encode()).digest())


def _mascarar(valor):
    # Esconde o valor nos registros do GitHub Actions, caso algo o imprima por engano.
    if os.environ.get("GITHUB_ACTIONS") == "true" and valor:
        print(f"::add-mask::{valor}")


def _limpar_token(valor):
    # Tira espaços, quebras de linha e aspas que às vezes vêm junto ao colar.
    v = re.sub(r"\s+", "", valor or "")
    return v.strip("\"'")


def _eh_token_facebook(tk):
    return str(tk or "").startswith("EAA")


def id_conta_fixo(cfg):
    return (os.environ.get("IG_USER_ID", "").strip() or str(cfg.get("ig_user_id") or "").strip())


def formato_token(tk):
    # Diz só o tipo do token, sem mostrar o valor.
    if tk.startswith("IG"):
        return "login do Instagram (começa com IG)"
    if tk.startswith("EAA"):
        return "token do Facebook (começa com EAA)"
    return f"formato desconhecido ({len(tk)} caracteres)"


def obter_token():
    segredo = _limpar_token(os.environ.get("IG_ACCESS_TOKEN", ""))
    if not segredo:
        raise SystemExit("Falta o segredo IG_ACCESS_TOKEN no GitHub (Settings > Secrets and variables > Actions).")
    if os.path.exists(CAMINHO_TOKEN):
        try:
            from cryptography.fernet import Fernet
            with open(CAMINHO_TOKEN, "rb") as f:
                tk = Fernet(_chave(segredo)).decrypt(f.read().strip()).decode()
            _mascarar(tk)
            return tk
        except Exception:
            # Se o segredo foi trocado por um token novo, o arquivo antigo não abre: usa o segredo.
            pass
    return segredo


def guardar_token(tk, expira_em_segundos, cfg):
    from cryptography.fernet import Fernet
    segredo = _limpar_token(os.environ["IG_ACCESS_TOKEN"])
    with open(CAMINHO_TOKEN, "wb") as f:
        f.write(Fernet(_chave(segredo)).encrypt(tk.encode()) + b"\n")
    h = agora(cfg)
    gravar_json(CAMINHO_TOKEN_INFO, {
        "renovado_em": h.isoformat(timespec="seconds"),
        "vence_em": (h + timedelta(seconds=int(expira_em_segundos))).isoformat(timespec="seconds"),
        "obs": "O token fica só criptografado em token.enc. Este arquivo guarda apenas as datas."})


def segredos():
    cfg = config()
    tk = obter_token()
    ig = id_conta_fixo(cfg)
    if not ig and not _eh_token_facebook(tk):
        ig = str(api("GET", "me", {"fields": "user_id", "access_token": tk}, cfg).get("user_id", ""))
    if not ig:
        raise SystemExit("Não consegui descobrir o ID da conta do Instagram com esse token.")
    return ig, tk


def cmd_renovar():
    cfg = config()
    tk = obter_token()
    if _eh_token_facebook(tk):
        print("Este token (usuário do sistema da Meta) não vence; não precisa renovar.")
        return
    info = ler_json(CAMINHO_TOKEN_INFO, {}) or {}
    if info.get("renovado_em"):
        desde = agora(cfg) - datetime.fromisoformat(info["renovado_em"])
        if desde < timedelta(hours=25):
            print("O token foi renovado há menos de um dia; a Meta só deixa renovar depois de 24 h.")
            return
    try:
        r = api("GET", "refresh_access_token", {"grant_type": "ig_refresh_token", "access_token": tk},
                cfg, sem_versao=True)
    except SystemExit as e:
        vence = info.get("vence_em")
        perto = (not vence) or (datetime.fromisoformat(vence) - agora(cfg) < timedelta(days=10))
        print("Não consegui renovar agora:", e)
        if perto and info:
            raise SystemExit("O token está perto de vencer e a renovação falhou. Gere um token novo no painel da Meta.")
        print("Tento de novo na próxima semana.")
        return
    novo = r.get("access_token", "")
    if not novo:
        raise SystemExit("A Meta não devolveu um token novo.")
    _mascarar(novo)
    guardar_token(novo, r.get("expires_in", 5184000), cfg)
    print("Token renovado. Vale até", ler_json(CAMINHO_TOKEN_INFO, {}).get("vence_em"))


def esperar_container(cid, tk, cfg):
    for _ in range(10):
        r = api("GET", cid, {"fields": "status_code,status", "access_token": tk}, cfg)
        st = r.get("status_code")
        if st == "FINISHED":
            return
        if st in ("ERROR", "EXPIRED"):
            raise SystemExit(f"A Meta recusou a imagem ({st}): {r.get('status', '')}")
        time.sleep(20)
    raise SystemExit("A Meta demorou demais para processar a imagem.")


def cmd_testar():
    cfg = config()
    tk = obter_token()
    _mascarar(tk)
    print("Tipo do token:", formato_token(tk), "| tamanho:", len(tk))
    if _eh_token_facebook(tk):
        ig = id_conta_fixo(cfg)
        if not ig:
            raise SystemExit("Falta o ID da conta do Instagram (ig_user_id no config.json).")
        conta = api("GET", ig, {"fields": "username,name,followers_count,media_count", "access_token": tk}, cfg)
        conta["account_type"] = "BUSINESS"
    else:
        conta = api("GET", "me", {"fields": "user_id,username,name,account_type,followers_count,media_count",
                                  "access_token": tk}, cfg)
        ig = str(conta.get("user_id", ""))
    print("Conta conectada:", "@" + str(conta.get("username")), "|", conta.get("name"),
          "| tipo:", conta.get("account_type"), "| seguidores:", conta.get("followers_count"),
          "| posts:", conta.get("media_count"))
    lim = api("GET", f"{ig}/content_publishing_limit", {"fields": "config,quota_usage", "access_token": tk}, cfg)
    print("Uso do limite de publicação (24 h):", json.dumps(lim.get("data", lim), ensure_ascii=False))
    info = ler_json(CAMINHO_TOKEN_INFO, {}) or {}
    if _eh_token_facebook(tk):
        print("Token de usuário do sistema: não vence.")
    elif info.get("vence_em"):
        print("Token renovado em", info.get("renovado_em"), "e válido até", info.get("vence_em"))
    else:
        print("Token ainda não renovado pelo postador; a primeira renovação roda na próxima segunda-feira.")
    print("Tudo certo. Nada foi publicado.")


# ----------------------------------------------------------------- fila e regras

def proxima_questao(cfg):
    ja = {r["codigo"] for r in registro()}
    for q in fila():
        if q.get("exemplo"):
            continue
        if q.get("codigo") and q["codigo"] not in ja and q.get("enunciado"):
            return q
    return None


def pode_postar_agora(cfg):
    if not cfg.get("ativo"):
        return False, "Postador pausado (\"ativo\": false no config.json)."
    h = agora(cfg)
    reg = registro()
    hoje = [r for r in reg if r.get("data", "")[:10] == h.strftime("%Y-%m-%d")]
    if len(hoje) >= cfg.get("max_posts_por_dia", 2):
        return False, f"Já saíram {len(hoje)} posts hoje (limite {cfg.get('max_posts_por_dia', 2)})."
    if reg:
        ultimo = datetime.fromisoformat(reg[-1]["data"])
        if h - ultimo < timedelta(hours=cfg.get("intervalo_minimo_horas", 5)):
            return False, "O último post foi há pouco tempo; esperando o intervalo mínimo."
    return True, ""


def saida_github(chave, valor):
    arq = os.environ.get("GITHUB_OUTPUT")
    if arq:
        with open(arq, "a", encoding="utf-8") as f:
            f.write(f"{chave}={valor}\n")


def cmd_previa(codigo=None):
    cfg = config()
    itens = [q for q in fila() if not codigo or q.get("codigo") == codigo]
    if not itens:
        raise SystemExit("Nenhuma questão encontrada na fila.")
    for idx, q in enumerate(itens):
        pasta = os.path.join(PASTA_PREVIAS, q.get("codigo", f"q{idx}"))
        for velho in (os.listdir(pasta) if os.path.isdir(pasta) else []):
            os.remove(os.path.join(pasta, velho))
        caminhos = gerar_slides(q, cfg, pasta)
        with open(os.path.join(pasta, "legenda.txt"), "w", encoding="utf-8") as f:
            f.write(legenda(q, cfg, len(registro()) + idx))
        print(q.get("codigo"), "->", len(caminhos), "imagens")


def cmd_preparar():
    cfg = config()
    ok, motivo = pode_postar_agora(cfg)
    if not ok:
        print(motivo)
        saida_github("tem_post", "false")
        return
    q = proxima_questao(cfg)
    if not q:
        print("A fila acabou: não há questão nova para publicar. Acrescente questões em fila/questoes.json.")
        saida_github("tem_post", "false")
        return
    atraso = random.randint(0, int(cfg.get("atraso_aleatorio_max_minutos", 80)))
    if os.environ.get("SEM_ATRASO") != "1" and atraso:
        print(f"Esperando {atraso} min para o horário não ficar sempre igual...")
        time.sleep(atraso * 60)
    pasta = os.path.join(PASTA_POSTS, q["codigo"])
    caminhos = gerar_slides(q, cfg, pasta)
    gravar_json(CAMINHO_PENDENTE, {
        "codigo": q["codigo"],
        "imagens": [os.path.relpath(c, RAIZ).replace(os.sep, "/") for c in caminhos],
        "legenda": legenda(q, cfg, len(registro())),
    })
    print("Pronto para publicar:", q["codigo"], f"({len(caminhos)} imagens)")
    saida_github("tem_post", "true")


def esperar_url(url):
    for _ in range(12):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30) as r:
                if r.status == 200:
                    return
        except Exception:
            pass
        time.sleep(10)
    raise SystemExit(f"A imagem não ficou acessível na internet: {url}")


def cmd_publicar(url_base):
    cfg = config()
    if not cfg.get("ativo"):
        raise SystemExit("Postador pausado; nada publicado.")
    pend = ler_json(CAMINHO_PENDENTE, None)
    if not pend:
        raise SystemExit("Não há post preparado.")
    if pend["codigo"] in {r["codigo"] for r in registro()}:
        raise SystemExit("Essa questão já foi publicada; não repito.")
    ig, tk = segredos()

    lim = api("GET", f"{ig}/content_publishing_limit", {"fields": "quota_usage,config", "access_token": tk}, cfg)
    uso = (lim.get("data") or [{}])[0].get("quota_usage", 0)
    if uso >= 25:  # muito abaixo do limite da Meta; trava de segurança
        raise SystemExit(f"Trava de segurança: {uso} publicações pela API nas últimas 24 h.")

    urls = [url_base.rstrip("/") + "/" + c for c in pend["imagens"]]
    for u in urls:
        esperar_url(u)

    if len(urls) == 1:
        c = api("POST", f"{ig}/media", {"image_url": urls[0], "caption": pend["legenda"], "access_token": tk}, cfg)
        cid = c["id"]
    else:
        filhos = []
        for u in urls:
            c = api("POST", f"{ig}/media", {"image_url": u, "is_carousel_item": "true", "access_token": tk}, cfg)
            filhos.append(c["id"])
            time.sleep(3)
        for f in filhos:
            esperar_container(f, tk, cfg)
        c = api("POST", f"{ig}/media", {"media_type": "CAROUSEL", "children": ",".join(filhos),
                                        "caption": pend["legenda"], "access_token": tk}, cfg)
        cid = c["id"]
    esperar_container(cid, tk, cfg)
    pub = api("POST", f"{ig}/media_publish", {"creation_id": cid, "access_token": tk}, cfg)
    mid = pub["id"]
    link = ""
    try:
        link = api("GET", mid, {"fields": "permalink", "access_token": tk}, cfg).get("permalink", "")
    except SystemExit:
        pass
    reg = registro()
    reg.append({"codigo": pend["codigo"], "data": agora(cfg).isoformat(timespec="seconds"),
                "media_id": mid, "link": link, "imagens": len(urls)})
    gravar_json(CAMINHO_REGISTRO, reg)
    os.remove(CAMINHO_PENDENTE)
    print("Publicado!", pend["codigo"], link)


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        print(__doc__)
    elif args[0] == "previa":
        cmd_previa(args[1] if len(args) > 1 else None)
    elif args[0] == "testar":
        cmd_testar()
    elif args[0] == "preparar":
        cmd_preparar()
    elif args[0] == "publicar":
        cmd_publicar(args[1])
    elif args[0] == "renovar":
        cmd_renovar()
    else:
        print(__doc__)
