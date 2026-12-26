import datetime
import email.utils
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

BASE_URL = "https://centralrobotica.github.io/"
LIMIT = 40


def fetch_text(url: str) -> str:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (CentralRoboticaRSS/1.0)"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")


def extract_json_object(js_text: str) -> dict:
    match = re.search(r"=\s*(\{.*\})\s*;?\s*$", js_text.strip(), re.DOTALL)
    if not match:
        raise ValueError("Não foi possível encontrar objeto JSON no JS.")
    return json.loads(match.group(1))


def to_rfc2822(date_str: str) -> str:
    if not date_str:
        return email.utils.format_datetime(datetime.datetime.now(datetime.timezone.utc))
    try:
        dt = datetime.datetime.fromisoformat(date_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=datetime.timezone.utc)
        return email.utils.format_datetime(dt)
    except Exception:
        return email.utils.format_datetime(datetime.datetime.now(datetime.timezone.utc))


def main():
    now_ts = int(datetime.datetime.now(datetime.timezone.utc).timestamp())

    indice_js = None
    for idx_url in (
        f"{BASE_URL}dados/indice.js?t={now_ts}",
        f"{BASE_URL}indice.js?t={now_ts}",
    ):
        try:
            indice_js = fetch_text(idx_url)
            if "CR_INDICE" in indice_js:
                break
        except Exception:
            continue

    if not indice_js:
        raise RuntimeError("Não foi possível baixar indice.js.")

    indice = extract_json_object(indice_js)

    meses = sorted(indice.get("meses", {}).keys())
    if not meses:
        raise RuntimeError("Nenhum mês encontrado em CR_INDICE.")

    mes_atual = meses[-1]  # ex: "2026-12"
    versao = urllib.parse.quote(str(indice.get("atualizado", now_ts)))

    dados_js = None
    for candidate in (
        f"{BASE_URL}dados/meses/{mes_atual}.js?v={versao}",
        f"{BASE_URL}dados/{mes_atual.replace('-', '_')}.js?v={versao}",
        f"{BASE_URL}{mes_atual.replace('-', '_')}.js?v={versao}",
    ):
        try:
            dados_js = fetch_text(candidate)
            if "CR_DADOS" in dados_js:
                break
        except Exception:
            continue

    if not dados_js:
        raise RuntimeError(f"Não foi possível baixar os dados de {mes_atual}.")

    dados_mes = extract_json_object(dados_js)

    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = "Central Robótica"
    ET.SubElement(channel, "link").text = BASE_URL
    ET.SubElement(channel, "description").text = "Notícias de robótica traduzidas para português"
    ET.SubElement(channel, "language").text = "pt-BR"

    items = []
    for dia in sorted(dados_mes.keys(), reverse=True):
        noticias = dados_mes.get(dia, [])
        if not isinstance(noticias, list):
            continue
        for n in noticias:
            items.append(n)
            if len(items) >= LIMIT:
                break
        if len(items) >= LIMIT:
            break

    for n in items:
        item = ET.SubElement(channel, "item")
        titulo = n.get("t") or "Sem título"
        link = n.get("u") or BASE_URL
        img = (n.get("i") or "").strip()
        texto = n.get("rx") or n.get("r") or ""
        fonte = n.get("f") or ""
        data_pub = to_rfc2822(n.get("d") or "")

        ET.SubElement(item, "title").text = titulo
        ET.SubElement(item, "link").text = link
        guid = ET.SubElement(item, "guid", isPermaLink="false")
        guid.text = str(n.get("id") or link)
        ET.SubElement(item, "pubDate").text = data_pub

        if fonte:
            ET.SubElement(item, "author").text = fonte

        desc_parts = []
        if img:
            safe_img = html.escape(img, quote=True)
            desc_parts.append(f'<p><img src="{safe_img}" alt=""></p>')
            ET.SubElement(item, "enclosure", url=img, type="image/jpeg")

        if texto:
            safe_texto = html.escape(texto).replace("\n", "<br>")
            desc_parts.append(f"<p>{safe_texto}</p>")

        ET.SubElement(item, "description").text = "".join(desc_parts)

    tree = ET.ElementTree(rss)
    ET.indent(tree, space="  ")
    tree.write("feed.xml", encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    main()
