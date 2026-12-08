"""Outils internet pour Cyber AI — recherche web, lecture de pages, finance, CVE, actualités."""
import html as html_mod
import json
import logging
import re
from datetime import datetime, timezone
from uuid import UUID

import httpx
from pydantic import Field
from sqlalchemy.orm import Session

from orchestrator.tools import Tool, ToolArgs, register

logger = logging.getLogger("personal_ai_core.tools.web")

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
}
_TIMEOUT = 20


def _strip_tags(text: str) -> str:
    text = re.sub(r'<script[^>]*>.*?</script>', '', text, flags=re.S)
    text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.S)
    text = re.sub(r'<[^>]+>', ' ', text)
    text = html_mod.unescape(text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


# ---------------------------------------------------------------------------
# web.search — Recherche DuckDuckGo
# ---------------------------------------------------------------------------

class WebSearchArgs(ToolArgs):
    query: str = Field(min_length=1, max_length=500, description="Requete de recherche")
    max_results: int = Field(default=5, ge=1, le=10, description="Nombre de resultats")


def _search_brave(query: str, max_results: int) -> dict | None:
    """Recherche via Brave Search API si une cle est configuree. None sinon."""
    from core.config import settings
    if not settings.brave_api_key:
        return None
    try:
        r = httpx.get(
            "https://api.search.brave.com/res/v1/web/search",
            params={"q": query, "count": max_results},
            headers={"Accept": "application/json",
                     "X-Subscription-Token": settings.brave_api_key.get_secret_value()},
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        data = r.json()
        results = []
        for item in (data.get("web", {}).get("results") or [])[:max_results]:
            results.append({
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "snippet": _strip_tags(item.get("description", ""))[:300],
            })
        return {"results": results, "count": len(results), "source": "brave"}
    except Exception as exc:
        return {"error": str(exc)[:300], "source": "brave"}


def _search_duckduckgo(query: str, max_results: int) -> dict:
    """Fallback best-effort via DuckDuckGo (peut etre bloque par un CAPTCHA)."""
    try:
        r = httpx.post(
            "https://html.duckduckgo.com/html/",
            data={"q": query},
            headers={**_HEADERS, "Content-Type": "application/x-www-form-urlencoded"},
            timeout=_TIMEOUT,
            follow_redirects=True,
        )
        if "bots use" in r.text.lower() or "confirm this search" in r.text.lower():
            return {"error": "Recherche web indisponible (DuckDuckGo bloque les requetes automatiques). "
                             "Configure BRAVE_API_KEY pour une recherche fiable, ou utilise web.read sur une URL precise.",
                    "source": "duckduckgo"}
        results = []
        for m in re.finditer(
            r'<a rel="nofollow"[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>'
            r'.*?<a class="result__snippet"[^>]*>(.*?)</a>',
            r.text, re.S,
        ):
            if len(results) >= max_results:
                break
            url = html_mod.unescape(m.group(1))
            title = _strip_tags(m.group(2))
            snippet = _strip_tags(m.group(3))
            if url and title:
                results.append({"title": title, "url": url, "snippet": snippet})
        if not results:
            return {"error": "Aucun resultat (DuckDuckGo). Configure BRAVE_API_KEY pour une recherche fiable.",
                    "source": "duckduckgo"}
        return {"results": results, "count": len(results), "source": "duckduckgo"}
    except Exception as exc:
        return {"error": str(exc)[:300], "source": "duckduckgo"}


def _web_search(_s: Session, _uid: UUID, args: WebSearchArgs) -> dict:
    brave = _search_brave(args.query, args.max_results)
    if brave is not None and brave.get("results"):
        return brave
    return _search_duckduckgo(args.query, args.max_results)


register(Tool("web.search", "Recherche sur internet (Brave si configure, sinon DuckDuckGo).",
              WebSearchArgs, _web_search, needs_session=False))


# ---------------------------------------------------------------------------
# web.read — Lire une page web
# ---------------------------------------------------------------------------

class WebReadArgs(ToolArgs):
    url: str = Field(min_length=5, max_length=2000, description="URL de la page")
    max_chars: int = Field(default=5000, ge=100, le=15000, description="Limite de caracteres")


def _web_read(_s: Session, _uid: UUID, args: WebReadArgs) -> dict:
    try:
        r = httpx.get(args.url, headers=_HEADERS, timeout=_TIMEOUT, follow_redirects=True)
        r.raise_for_status()
        ct = r.headers.get("content-type", "")
        if "html" in ct:
            title_m = re.search(r'<title[^>]*>(.*?)</title>', r.text, re.S | re.I)
            title = _strip_tags(title_m.group(1)) if title_m else ""
            page = r.text
            for tag in ("nav", "header", "footer", "aside", "script", "style", "noscript"):
                page = re.sub(rf'<{tag}[^>]*>.*?</{tag}>', '', page, flags=re.S | re.I)
            body_m = re.search(r'<body[^>]*>(.*?)</body>', page, re.S | re.I)
            raw = body_m.group(1) if body_m else page
            text = _strip_tags(raw)[:args.max_chars]
            return {"title": title, "text": text, "url": args.url, "length": len(text)}
        elif "json" in ct:
            data = r.text[:args.max_chars]
            return {"content_type": "json", "data": data, "url": args.url}
        else:
            return {"content_type": ct, "text": r.text[:args.max_chars], "url": args.url}
    except Exception as exc:
        return {"error": str(exc)[:300]}


register(Tool("web.read", "Lit et extrait le texte d'une page web.",
              WebReadArgs, _web_read, needs_session=False))


# ---------------------------------------------------------------------------
# web.news — Actualités via DuckDuckGo
# ---------------------------------------------------------------------------

class WebNewsArgs(ToolArgs):
    query: str = Field(min_length=1, max_length=500, description="Sujet des actualites")
    max_results: int = Field(default=5, ge=1, le=10, description="Nombre d'articles")


def _web_news(_s: Session, _uid: UUID, args: WebNewsArgs) -> dict:
    try:
        r = httpx.get(
            "https://duckduckgo.com/news.js",
            params={"q": args.query, "o": "json", "l": "fr-fr"},
            headers=_HEADERS, timeout=_TIMEOUT, follow_redirects=True,
        )
        r.raise_for_status()
        data = r.json()
        articles = []
        for item in data.get("results", [])[:args.max_results]:
            articles.append({
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "source": item.get("source", ""),
                "date": item.get("date", ""),
                "snippet": item.get("excerpt", "")[:300],
            })
        return {"articles": articles, "count": len(articles)}
    except Exception as exc:
        return {"error": str(exc)[:300]}


register(Tool("web.news", "Recherche d'actualites recentes sur un sujet.",
              WebNewsArgs, _web_news, needs_session=False))


# ---------------------------------------------------------------------------
# finance.crypto — Prix crypto via CoinGecko
# ---------------------------------------------------------------------------

class FinanceCryptoArgs(ToolArgs):
    coin: str = Field(min_length=1, max_length=100,
                      description="Nom ou ID CoinGecko (bitcoin, ethereum, solana, etc.)")
    currency: str = Field(default="usd", max_length=10, description="Devise : usd, eur, gbp")


def _finance_crypto(_s: Session, _uid: UUID, args: FinanceCryptoArgs) -> dict:
    try:
        r = httpx.get(
            "https://api.coingecko.com/api/v3/simple/price",
            params={
                "ids": args.coin.lower(),
                "vs_currencies": args.currency.lower(),
                "include_24hr_change": "true",
                "include_market_cap": "true",
            },
            headers=_HEADERS, timeout=_TIMEOUT,
        )
        r.raise_for_status()
        data = r.json()
        coin_data = data.get(args.coin.lower())
        if not coin_data:
            return {"error": f"Crypto '{args.coin}' introuvable. Utilisez l'ID CoinGecko (ex: bitcoin, ethereum)."}
        cur = args.currency.lower()
        return {
            "coin": args.coin.lower(),
            "price": coin_data.get(cur),
            "currency": cur,
            "change_24h_pct": coin_data.get(f"{cur}_24h_change"),
            "market_cap": coin_data.get(f"{cur}_market_cap"),
        }
    except Exception as exc:
        return {"error": str(exc)[:300]}


register(Tool("finance.crypto", "Prix en temps reel d'une cryptomonnaie (via CoinGecko).",
              FinanceCryptoArgs, _finance_crypto, needs_session=False))


# ---------------------------------------------------------------------------
# finance.stock — Prix action via Yahoo Finance
# ---------------------------------------------------------------------------

class FinanceStockArgs(ToolArgs):
    symbol: str = Field(min_length=1, max_length=20,
                        description="Symbole boursier (AAPL, MSFT, TSLA, BTC-USD, etc.)")


def _finance_stock(_s: Session, _uid: UUID, args: FinanceStockArgs) -> dict:
    try:
        sym = args.symbol.upper()
        r = httpx.get(
            f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}",
            params={"interval": "1d", "range": "5d"},
            headers=_HEADERS,
            timeout=_TIMEOUT,
        )
        r.raise_for_status()
        data = r.json()
        result = data.get("chart", {}).get("result", [])
        if not result:
            return {"error": f"Symbole '{sym}' introuvable."}
        meta = result[0].get("meta", {})
        return {
            "symbol": sym,
            "price": meta.get("regularMarketPrice"),
            "previous_close": meta.get("chartPreviousClose"),
            "currency": meta.get("currency", "USD"),
            "exchange": meta.get("exchangeName", ""),
            "name": meta.get("shortName", sym),
        }
    except Exception as exc:
        return {"error": str(exc)[:300]}


register(Tool("finance.stock", "Prix en temps reel d'une action ou indice boursier.",
              FinanceStockArgs, _finance_stock, needs_session=False))


# ---------------------------------------------------------------------------
# cve.search — Recherche de vulnérabilités CVE (NIST NVD)
# ---------------------------------------------------------------------------

class CveSearchArgs(ToolArgs):
    keyword: str = Field(default="", max_length=200,
                         description="Mot-cle de recherche (produit, technologie)")
    cve_id: str = Field(default="", max_length=20,
                        description="ID CVE specifique (ex: CVE-2024-1234)")
    max_results: int = Field(default=5, ge=1, le=10, description="Nombre de resultats")


def _cve_search(_s: Session, _uid: UUID, args: CveSearchArgs) -> dict:
    try:
        params: dict = {"resultsPerPage": args.max_results}
        if args.cve_id:
            params["cveId"] = args.cve_id.upper()
        elif args.keyword:
            params["keywordSearch"] = args.keyword
        else:
            return {"error": "Fournissez keyword ou cve_id."}

        r = httpx.get(
            "https://services.nvd.nist.gov/rest/json/cves/2.0",
            params=params, headers=_HEADERS, timeout=20,
        )
        r.raise_for_status()
        data = r.json()
        cves = []
        for item in data.get("vulnerabilities", []):
            cve = item.get("cve", {})
            descs = cve.get("descriptions", [])
            desc = next((d["value"] for d in descs if d.get("lang") == "en"), "")
            if not desc:
                desc = descs[0]["value"] if descs else ""

            metrics = cve.get("metrics", {})
            score = None
            severity = None
            for key in ("cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
                if key in metrics and metrics[key]:
                    cvss = metrics[key][0].get("cvssData", {})
                    score = cvss.get("baseScore")
                    severity = cvss.get("baseSeverity")
                    break

            cves.append({
                "id": cve.get("id", ""),
                "description": desc[:500],
                "score": score,
                "severity": severity,
                "published": cve.get("published", "")[:10],
                "modified": cve.get("lastModified", "")[:10],
            })
        return {"cves": cves, "total": data.get("totalResults", 0)}
    except Exception as exc:
        return {"error": str(exc)[:300]}


register(Tool("cve.search", "Recherche de vulnerabilites CVE dans la base NIST NVD.",
              CveSearchArgs, _cve_search, needs_session=False))


# ---------------------------------------------------------------------------
# datetime.now — Date et heure actuelles
# ---------------------------------------------------------------------------

class DateTimeNowArgs(ToolArgs):
    timezone_offset: int = Field(default=0, ge=-12, le=14,
                                 description="Decalage horaire UTC (ex: 1 pour Paris en hiver, 2 en ete)")


def _datetime_now(_s: Session, _uid: UUID, args: DateTimeNowArgs) -> dict:
    from datetime import timedelta
    utc = datetime.now(timezone.utc)
    local = utc + timedelta(hours=args.timezone_offset)
    return {
        "utc": utc.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "local": local.strftime("%Y-%m-%d %H:%M:%S") + f" UTC{args.timezone_offset:+d}",
        "timestamp": int(utc.timestamp()),
        "day_of_week": local.strftime("%A"),
    }


register(Tool("datetime.now", "Date et heure actuelles.",
              DateTimeNowArgs, _datetime_now, needs_session=False))


# ---------------------------------------------------------------------------
# whois.lookup — Info domaine
# ---------------------------------------------------------------------------

class WhoisLookupArgs(ToolArgs):
    domain: str = Field(min_length=3, max_length=255, description="Nom de domaine (ex: google.com)")


def _whois_lookup(_s: Session, _uid: UUID, args: WhoisLookupArgs) -> dict:
    import subprocess
    try:
        proc = subprocess.run(
            ["whois", args.domain], capture_output=True, text=True, timeout=10,
        )
        output = proc.stdout[:5000] if proc.stdout else proc.stderr[:2000]
        return {"domain": args.domain, "raw": output}
    except FileNotFoundError:
        return {"error": "Commande whois non disponible sur ce serveur."}
    except subprocess.TimeoutExpired:
        return {"error": "Timeout whois."}


register(Tool("whois.lookup", "Informations WHOIS d'un nom de domaine.",
              WhoisLookupArgs, _whois_lookup, needs_session=False))


# ---------------------------------------------------------------------------
# dns.lookup — Résolution DNS
# ---------------------------------------------------------------------------

class DnsLookupArgs(ToolArgs):
    domain: str = Field(min_length=1, max_length=255, description="Nom de domaine")
    record_type: str = Field(default="A", max_length=10, description="Type: A, AAAA, MX, NS, TXT, CNAME, SOA")


def _dns_lookup(_s: Session, _uid: UUID, args: DnsLookupArgs) -> dict:
    import subprocess
    allowed = {"A", "AAAA", "MX", "NS", "TXT", "CNAME", "SOA", "PTR", "SRV"}
    rtype = args.record_type.upper()
    if rtype not in allowed:
        return {"error": f"Type invalide. Valeurs: {', '.join(sorted(allowed))}"}
    try:
        proc = subprocess.run(
            ["dig", "+short", args.domain, rtype],
            capture_output=True, text=True, timeout=10,
        )
        records = [line.strip() for line in proc.stdout.strip().split("\n") if line.strip()]
        return {"domain": args.domain, "type": rtype, "records": records}
    except FileNotFoundError:
        return {"error": "Commande dig non disponible."}
    except subprocess.TimeoutExpired:
        return {"error": "Timeout DNS."}


register(Tool("dns.lookup", "Resolution DNS d'un domaine (A, MX, NS, TXT, etc.).",
              DnsLookupArgs, _dns_lookup, needs_session=False))


# ---------------------------------------------------------------------------
# ip.info — Infos géolocalisation IP
# ---------------------------------------------------------------------------

class IpInfoArgs(ToolArgs):
    ip: str = Field(min_length=1, max_length=45, description="Adresse IP (v4 ou v6), ou vide pour l'IP publique")


def _ip_info(_s: Session, _uid: UUID, args: IpInfoArgs) -> dict:
    try:
        url = f"http://ip-api.com/json/{args.ip}" if args.ip else "http://ip-api.com/json/"
        r = httpx.get(url, timeout=_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        if data.get("status") == "fail":
            return {"error": data.get("message", "IP invalide")}
        return {
            "ip": data.get("query"),
            "country": data.get("country"),
            "region": data.get("regionName"),
            "city": data.get("city"),
            "isp": data.get("isp"),
            "org": data.get("org"),
            "as": data.get("as"),
            "lat": data.get("lat"),
            "lon": data.get("lon"),
            "timezone": data.get("timezone"),
        }
    except Exception as exc:
        return {"error": str(exc)[:300]}


register(Tool("ip.info", "Geolocalisation et infos d'une adresse IP.",
              IpInfoArgs, _ip_info, needs_session=False))


# ---------------------------------------------------------------------------
# http.headers — En-têtes HTTP d'un site
# ---------------------------------------------------------------------------

class HttpHeadersArgs(ToolArgs):
    url: str = Field(min_length=5, max_length=2000, description="URL a analyser")


def _http_headers(_s: Session, _uid: UUID, args: HttpHeadersArgs) -> dict:
    try:
        r = httpx.head(args.url, headers=_HEADERS, timeout=_TIMEOUT, follow_redirects=True)
        headers = {k: v for k, v in r.headers.items()}
        security = {}
        for h in ("strict-transport-security", "content-security-policy", "x-frame-options",
                   "x-content-type-options", "x-xss-protection", "referrer-policy",
                   "permissions-policy"):
            if h in r.headers:
                security[h] = r.headers[h][:200]
        return {
            "url": str(r.url),
            "status": r.status_code,
            "server": r.headers.get("server", ""),
            "headers": headers,
            "security_headers": security,
            "missing_security": [h for h in ("strict-transport-security", "content-security-policy",
                                              "x-frame-options", "x-content-type-options")
                                 if h not in r.headers],
        }
    except Exception as exc:
        return {"error": str(exc)[:300]}


register(Tool("http.headers", "Analyse les en-tetes HTTP et securite d'un site.",
              HttpHeadersArgs, _http_headers, needs_session=False))


# ---------------------------------------------------------------------------
# calc.evaluate — Calculatrice
# ---------------------------------------------------------------------------

class CalcArgs(ToolArgs):
    expression: str = Field(min_length=1, max_length=500,
                            description="Expression mathematique (ex: 2**10, sqrt(144), sin(pi/4))")


def _calc_evaluate(_s: Session, _uid: UUID, args: CalcArgs) -> dict:
    import math
    allowed = {
        "abs", "round", "min", "max", "sum", "len", "int", "float",
        "pow", "sqrt", "log", "log2", "log10", "exp",
        "sin", "cos", "tan", "asin", "acos", "atan", "atan2",
        "pi", "e", "inf", "ceil", "floor", "factorial",
        "degrees", "radians", "hypot", "gcd",
    }
    safe_globals = {"__builtins__": {}}
    for name in allowed:
        if hasattr(math, name):
            safe_globals[name] = getattr(math, name)
        elif hasattr(__builtins__, name) if isinstance(__builtins__, dict) else hasattr(__builtins__, name):
            safe_globals[name] = eval(name)
    safe_globals["pi"] = math.pi
    safe_globals["e"] = math.e
    try:
        result = eval(args.expression, safe_globals, {})
        return {"expression": args.expression, "result": result}
    except Exception as exc:
        return {"error": f"Erreur de calcul: {exc}"}


register(Tool("calc.evaluate", "Calculatrice : evalue une expression mathematique.",
              CalcArgs, _calc_evaluate, needs_session=False))
