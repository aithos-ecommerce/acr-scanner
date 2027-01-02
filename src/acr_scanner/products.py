"""Product pages: where to find them (home links, sitemap) and what their structured data says.

Copied from the Agent Commerce Ratings audit pipeline without behaviour change (parity is tested).
"""
from __future__ import annotations

import gzip
import html
import json
import random
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup


def jsonld_blocks(soup):
    out = []
    for sc in soup.find_all("script", attrs={"type": re.compile("ld\\+json", re.I)}):
        raw = sc.string or sc.get_text() or ""
        raw = raw.strip()
        if not raw:
            continue
        payload = raw
        for opening, closing in (("//<![CDATA[", "//]]>"), ("/*<![CDATA[*/", "/*]]>*/")):
            if raw.startswith(opening) and raw.endswith(closing):
                payload = raw[len(opening):-len(closing)]
                break
        try:
            data = json.loads(payload)
        except Exception:
            try:
                data = json.loads(re.sub(r"[\x00-\x1f]", " ", payload))
            except Exception:
                out.append({"_unparsable": raw[:200]})
                continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            d = stack.pop(0)
            if isinstance(d, dict):
                if "@graph" in d and isinstance(d["@graph"], list):
                    stack.extend(d["@graph"])
                out.append(d)
            elif isinstance(d, list):
                stack.extend(d)
    return out


def types_of(d):
    t = d.get("@type") if isinstance(d, dict) else None
    if isinstance(t, str):
        t = [t]
    if not isinstance(t, list):
        return t or []
    # JSON-LD often spells schema.org types with the full URL or a compact IRI.
    return [re.sub(r"^(?:https?://schema\.org/|schema:)(?=.)", "", name) if isinstance(name, str) else name
            for name in t]


def price_of(o):
    if o.get("price") not in (None, ""):
        return o.get("price")
    if o.get("lowPrice") not in (None, ""):
        return o.get("lowPrice")
    ps = o.get("priceSpecification")
    if isinstance(ps, list) and ps:
        ps = ps[0]
    if isinstance(ps, dict):
        return ps.get("price", "")
    return ""


def microdata_items(soup):
    """schema.org microdata (itemscope/itemprop) → JSON-LD-like dicts, top-level items only."""
    def tail(el):
        it = el.get("itemtype") or ""
        it = it.split()[0] if it.split() else ""
        return it.rstrip("/").rsplit("/", 1)[-1] if it else ""

    def value(el):
        if el.has_attr("itemscope"):
            return item(el)
        for a in ("content", "href", "src", "datetime", "value"):
            if el.get(a) not in (None, ""):
                return str(el.get(a)).strip()
        return el.get_text(" ", strip=True)[:300]

    def item(root):
        d = {"@type": tail(root)} if tail(root) else {}
        stack = list(root.find_all(True, recursive=False))
        while stack:
            el = stack.pop(0)
            props = (el.get("itemprop") or "").split()
            if props:
                v = value(el)
                for k in props:
                    if k in d:
                        d[k] = d[k] if isinstance(d[k], list) else [d[k]]
                        d[k].append(v)
                    else:
                        d[k] = v
            if not el.has_attr("itemscope"):
                stack[0:0] = list(el.find_all(True, recursive=False))
        return d

    return [item(el) for el in soup.find_all(attrs={"itemscope": True}) if not el.has_attr("itemprop")]


def product_summary(html_text, url):
    soup = BeautifulSoup(html_text, "html.parser")
    blocks = jsonld_blocks(soup)
    all_types = sorted({t for b in blocks for t in types_of(b)})
    cands = [b for b in blocks if set(types_of(b)) & {"Product", "ProductGroup", "IndividualProduct"}]
    # several Product blocks: prefer the one that carries offers or variants (the first is often a bare stub)
    prod = next((b for b in cands if b.get("offers") or b.get("hasVariant")), cands[0] if cands else None)
    meta = {}
    for prop in ("og:type", "og:title", "product:price:amount", "product:price:currency",
                 "og:price:amount", "product:availability", "og:availability"):
        m = soup.find("meta", attrs={"property": prop}) or soup.find("meta", attrs={"name": prop})
        if m and m.get("content"):
            meta[prop] = m["content"][:120]
    micro = bool(soup.find(attrs={"itemtype": re.compile("schema.org/Product", re.I)}))
    micro_src = False
    if not prod and micro:
        # no JSON-LD Product: read the microdata Product (VTEX, Magento 1, older themes)
        mcands = [m for m in microdata_items(soup) if set(types_of(m)) & {"Product", "ProductGroup", "IndividualProduct"}]
        prod = next((m for m in mcands if m.get("offers")), mcands[0] if mcands else None)
        micro_src = bool(prod)
    title = (soup.title.string or "").strip()[:140] if soup.title else ""
    res = {"url": url, "title": title, "jsonld_types": all_types, "microdata_product": micro, "meta": meta,
           "is_product": bool(prod) or micro or meta.get("og:type", "").lower() == "product"
                         or bool(meta.get("product:price:amount") or meta.get("og:price:amount"))}
    if prod:
        offers = prod.get("offers")
        hv = prod.get("hasVariant")
        variants = [v for v in (hv if isinstance(hv, list) else [hv]) if isinstance(v, dict)]
        variant = variants[0] if variants else {}
        if not offers:
            # Keep identifiers and offer details on the same variant.
            variant = next((v for v in variants if v.get("offers")), variant)
            offers = variant.get("offers")
        if isinstance(offers, dict) and offers.get("@type") == "AggregateOffer":
            offer_list = offers.get("offers") or [offers]
        else:
            offer_list = offers if isinstance(offers, list) else ([offers] if offers else [])
        o = offer_list[0] if offer_list else {}
        if not isinstance(o, dict):
            o = {}
        brand = prod.get("brand") or prod.get("Brand") or variant.get("brand")  # SmartEtailing writes "Brand"
        res["product"] = {
            "type": types_of(prod),
            "name": str(prod.get("name", ""))[:140],
            "brand": (brand.get("name") if isinstance(brand, dict) else brand) or "",
            "description": bool(prod.get("description")),
            "image": bool(prod.get("image")),
            "sku": prod.get("sku") or o.get("sku") or variant.get("sku") or "",
            # ProductGroup: identifiers usually sit on the variants
            "gtin": next((prod.get(k) or o.get(k) or variant.get(k) for k in ("gtin", "gtin13", "gtin12", "gtin14", "gtin8") if prod.get(k) or o.get(k) or variant.get(k)), ""),
            "mpn": prod.get("mpn") or variant.get("mpn") or "",
            "price": price_of(o),
            "currency": o.get("priceCurrency") or "",
            "availability": str(o.get("availability", "")).replace("https://schema.org/", "").replace("http://schema.org/", ""),
            "n_offers": len(offer_list),
            "variants": len(prod.get("hasVariant") or []) if isinstance(prod.get("hasVariant"), list) else 0,
            "aggregateRating": bool(prod.get("aggregateRating")),
            "review": bool(prod.get("review")),
            "shippingDetails": bool(o.get("shippingDetails")),
            "hasMerchantReturnPolicy": bool(o.get("hasMerchantReturnPolicy") or prod.get("hasMerchantReturnPolicy")),
            "priceValidUntil": o.get("priceValidUntil") or "",
        }
        if micro_src:
            res["product"]["source"] = "microdata"
        mp = meta.get("product:price:amount") or meta.get("og:price:amount")
        if mp and res["product"]["price"]:
            a, b = parse_price(mp), parse_price(res["product"]["price"])
            if a is not None and b is not None:
                res["product"]["price_meta"] = mp
                multi = res["product"]["n_offers"] > 1 or res["product"]["variants"] > 0  # sizes / variants: a gap is normal
                res["product"]["price_mismatch"] = (not multi) and abs(a - b) > 0.011 * max(a, b)
    return res


def parse_price(x):
    """'4,950' / '4.950,00' / '4950.00' / '15,90' → float; None when unreadable."""
    t = re.sub(r"[^\d.,]", "", str(x or ""))
    if not t:
        return None
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", "") if re.search(r",\d{3}$", t) else t.replace(",", ".")
    elif re.search(r"\.\d{3}$", t) and t.count(".") >= 1 and len(t.split(".")[0]) <= 3 and t.count(".") > 1:
        t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def candidate_product_links(html_text, base, domain):
    soup = BeautifulSoup(html_text, "html.parser")
    seen, out = set(), []
    pat = re.compile(r"/products?/[^/]+|/p/|/produkt/|/produit|/product-|-p-?\d|/item/|/artikel|/vare/|/zbozi|/detail|"
                     r"\.html?$|/dp/|/[a-z0-9-]+-\d{4,}(\.html?)?$|-d\d{5,}\.htm|/prod/|/sku/|[?&](uitem|item|product|pid|productid|sku)=", re.I)
    bad = re.compile(r"/(cart|basket|checkout|account|login|search|blog|news|pages?/|category|categories|"
                     r"collections?/?$|c/|kategorie|kategori|brands?/|wishlist|help|faq|contact|about|product-list|productlist|product-category|products?-catalog|articles?/|-pg\d+\.htm|"
                     r"terms|privacy|legal|stores?|kolekcie|kolekce|products/?$)\b|cookie|osobn|kosik|koszyk|"
                     r"nl-news|zapomenut|informace|podminky|podmienky|regulamin|handelsbetingelser|kontakt", re.I)
    for a in soup.find_all("a", href=True):
        u = urljoin(base, a["href"].split("#")[0])
        p = urlparse(u)
        if not p.netloc.endswith(domain.replace("www.", "")) or u in seen:
            continue
        seen.add(u)
        pq_ = p.path + ("?" + p.query if p.query else "")
        if pat.search(pq_) and not bad.search(pq_) and len(pq_) > 8:
            out.append(u)
    # product-looking paths first, generic .html pages after
    strong = re.compile(r"/products?/[^/]+|/p/|/produkt/|/produit|-p-?\d|/item/|/dp/|/sku/|[?&](pid|productid|sku)=|"
                        r"-d\d{5,}\.htm|/[a-z0-9-]+-\d{4,}(-\d)?(\.html?)?$", re.I)
    out.sort(key=lambda u: 0 if strong.search(urlparse(u).path + "?" + urlparse(u).query) else 1)
    return out[:25]


def slug_like_links(html_text, base, domain):
    """Last resort: one-segment paths with a long hyphenated slug (BigCommerce, many custom shops)."""
    soup = BeautifulSoup(html_text, "html.parser")
    out, seen = [], set()
    for a in soup.find_all("a", href=True):
        u = urljoin(base, a["href"].split("#")[0].split("?")[0])
        p = urlparse(u)
        if not p.netloc.endswith(domain.replace("www.", "")) or u in seen:
            continue
        seen.add(u)
        segs = [s for s in p.path.split("/") if s]
        if len(segs) == 1 and segs[0].count("-") >= 3 and not re.search(
                r"shop|blog|about|contact|terms|privacy|shipping|delivery|return|faq|gift|account|login|cart", segs[0], re.I):
            out.append(u)
    return out[:8]


def sitemap_product_links(f, sitemaps, base, domain):
    urls = []
    todo = list(sitemaps[:2]) or [urljoin(base, "/sitemap.xml")]
    for sm in todo[:2]:
        r = f.get(sm, label="sitemap", max_bytes=4_000_000, scored=True)
        txt = r.get("text", "")
        if r.get("status") != 200 or not txt:
            continue
        if not txt.lstrip().startswith("<"):
            try:
                txt = gzip.decompress(r.get("content", b"")).decode("utf-8", "ignore")
            except Exception:
                continue
        locs = [html.unescape(l) for l in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", txt)]
        product_child = False
        if "<sitemapindex" in txt:
            def pq(u):
                p = urlparse(u)
                return p.path + "?" + p.query
            child = [l for l in locs if re.search(r"(^|[/=_?.&-])(products?|produkt\w*|produits?|items?|catalog\w*|goods|varer?|artikel\w*|zbozi|towar\w*)([/=_?.&-]|$|\d)", pq(l), re.I)]
            child.sort(key=lambda l: bool(re.search(r"section|categor|brand|tag|image|kategor", pq(l), re.I)))
            product_child = bool(child)
            child = child or locs[:1]
            if child:
                r2 = f.get(child[0], label="sitemap (enfant)", max_bytes=6_000_000, scored=True)
                t2 = r2.get("text", "")
                if t2 and not t2.lstrip().startswith("<"):
                    try:
                        t2 = gzip.decompress(r2.get("content", b"")).decode("utf-8", "ignore")
                    except Exception:
                        pass
                locs = [html.unescape(l) for l in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", t2)]
        if product_child:
            prod = [l for l in locs if not re.search(r"\.(jpg|jpeg|png|webp|gif)(\?|$)", l, re.I)]
        else:
            prod = [l for l in locs if re.search(r"/products?/|/p/|/produkt|-p-?\d|\.html$|/item/|/vare/|/zbozi|/detail", urlparse(l).path, re.I)]
        urls.extend(prod or [])
        if urls:
            break
    random.shuffle(urls)
    return urls[:10]
