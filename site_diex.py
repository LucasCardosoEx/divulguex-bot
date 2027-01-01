"""Manda um resumo do bot para o site do DiEx.

Só funciona com SITE_CHAVE no .env (a chave sai no painel de admin do site).
Sem ela, o bot continua igual. Nenhum erro daqui derruba o bot.
"""
import json
import logging
import os
import time
import urllib.error
import urllib.request

log = logging.getLogger("site")
SITE = "https://rydvehgbtjnfbrxffamu.supabase.co/rest/v1/rpc/dx_bot_enviar"
PUBLICA = "sb_publishable_cjgE7h2DKXNn7v4zriGKGQ_PNUsOjP5"  # a mesma que já está no site; não é segredo


def chave() -> str:
    return (os.getenv("SITE_CHAVE") or "").strip()


class Envio:
    def __init__(self, bot: str):
        self.bot = bot
        self.ultimo = {}    # tipo -> (texto enviado, quando)
        self.avisado = None  # último erro escrito no log, para não repetir

    def mandar(self, tipo: str, dados: list, repetir: int = 600) -> bool:
        """Envia se mudou, ou se faz mais de `repetir` segundos que foi a última vez.
        Demora o tempo da internet: chame fora do loop do Discord (asyncio.to_thread)."""
        texto = json.dumps(dados, ensure_ascii=False, sort_keys=True)
        antes = self.ultimo.get(tipo)
        if not chave() or (antes and antes[0] == texto and time.time() - antes[1] < repetir):
            return False
        corpo = json.dumps({"p_bot": self.bot, "p_chave": chave(), "p_tipo": tipo, "p_dados": dados}).encode()
        pedido = urllib.request.Request(SITE, corpo, {"apikey": PUBLICA, "Content-Type": "application/json",
                                                      "User-Agent": "DiExBot/1.0"})
        try:
            with urllib.request.urlopen(pedido, timeout=20):
                pass
        except urllib.error.HTTPError as erro:
            self._avisar(f"o site recusou ({erro.code}): {erro.read(300).decode('utf-8', 'replace')}")
            return False
        except Exception as erro:
            self._avisar(f"sem conexão com o site: {erro!r}")
            return False
        if self.avisado or not self.ultimo:
            log.info("Site do DiEx: enviando normalmente")
        self.avisado = None
        self.ultimo[tipo] = (texto, time.time())
        return True

    def _avisar(self, texto):
        if texto != self.avisado:
            log.warning("Site do DiEx: %s", texto)
        self.avisado = texto


# ===================== o que este bot manda =====================
def _numero(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def lives(bot) -> list:
    lista = []
    for plataforma, grupo in (("tw", bot.ao_vivo_twitch), ("yt", bot.ao_vivo_youtube)):
        for conta, live in grupo.items():
            lista.append({"conta": f"{plataforma}:{conta}", "plataforma": live["plataforma"], "nome": live["nome"],
                          "titulo": (live["titulo"] or "")[:200], "url": live["url"], "jogo": live["jogo"],
                          "espectadores": _numero(live["espectadores"]),
                          "inicio": live["inicio"].isoformat() if live["inicio"] else None,
                          "avatar": live.get("avatar")})
    return lista


def canais(servidores) -> list:
    """Canais cadastrados, para o admin dizer no site de quem é cada um."""
    mapa = {}
    for _, s in servidores:
        for login in s["twitch"]:
            mapa[f"tw:{login}"] = login
        for cid, nome in s["youtube"].items():
            mapa[f"yt:{cid}"] = nome if isinstance(nome, str) and nome else cid
    return [{"conta": c, "nome": n} for c, n in sorted(mapa.items())]


async def _rodar(bot, servidores):
    import asyncio
    await bot.wait_until_ready()
    await asyncio.sleep(25)  # deixa a primeira verificação terminar
    envio = Envio("lives")
    while not bot.is_closed():
        try:
            await asyncio.to_thread(envio.mandar, "lives", lives(bot), 600)
            await asyncio.to_thread(envio.mandar, "canais", canais(servidores()), 24 * 3600)
        except Exception:
            log.exception("Site do DiEx: não consegui montar os dados")
        await asyncio.sleep(60)


def iniciar(bot, servidores):
    import asyncio
    if not chave():
        log.info("Site do DiEx: desligado (falta SITE_CHAVE no .env)")
        return
    bot.tarefa_site = asyncio.create_task(_rodar(bot, servidores))
