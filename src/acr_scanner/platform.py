"""E-commerce platform detection: the platform rows of the audit's fingerprint table, nothing else."""
from __future__ import annotations

import re

# settings that name a method only to switch it off (PayPal disable-funding lists, flags set to false)
OFF_SETTINGS = re.compile(r"disable-funding=[^&\"'\s]*|disableFunding[\"']?\s*[:=]\s*\[[^\]]*\]|"
                          r"[\"']?[\w-]*(?:klarna|apple_?pay|google_?pay|amazon_?pay|paypal|afterpay|affirm|bancontact|ideal|blik|sofort|"
                          r"giropay|venmo|cashapp|link|accept_[\w]+|ecwid_id)[\w-]*[\"']?\s*[:=]\s*(?:false|0|\"\"|''|null)\b", re.I)

PLATFORMS = [
    ("Shopify", r"cdn\.shopify\.com|myshopify\.com|Shopify\.theme|x-shopify"),
    ("Fourthwall", r"cdn\.fourthwall\.com|imgproxy\.fourthwall\.com"),
    ("Salesforce Commerce Cloud", r"demandware|dwstatic|/on/demandware\.store|dwanonymous|dwsid"),
    ("Magento / Adobe Commerce", r"Magento_|mage/cookies|static/version\d+|requirejs-config|x-magento|mage-cache"),
    ("BigCommerce", r"bigcommerce|cdn\d*\.bcapp|stencil-utils|BCData"),
    ("WooCommerce", r"woocommerce|wc-ajax|wp-content/plugins/woo"),
    ("PrestaShop", r"prestashop|/modules/ps_|var prestashop"),
    ("Shopware", r"(?<!fa-)shopware|sw-cache|/bundles/storefront/"),
    ("Oxid", r"oxid-?esales|oxideshop|\boxstyle\b|/out/(flow|wave)/src"),
    ("JTL-Shop", r"jtl-shop|jtl_token|JTLSHOP"),
    ("Gambio", r"gambio"),
    ("Shoptet", r"shoptet"),
    ("IdoSell", r"idosell|iai-shop"),
    ("Upgates", r"upgates"),
    ("Dandomain / Scannet", r"dandomain|scannet"),
    ("Lightspeed", r"lightspeedhq|seoshop|webshopapp"),
    ("Centra", r"centra\.com|centra-checkout|centra\.cdn"),
    ("Norce / Storm", r"norce\.(io|tech)|stormcommerce"),
    ("Litium", r"litium"),
    ("Vue Storefront / Alokai", r"vuestorefront|alokai|\bvsf-[a-z]"),
    ("SAP Commerce (Hybris)", r"hybris|/_ui/responsive|yacceleratorstorefront"),
    ("commercetools", r"commercetools"),
    ("VTEX", r"vteximg|vtexassets|vtex\.com|vtexcommercestable"),
    ("Nuvemshop / Tiendanube", r"nuvemshop|tiendanube"),
    ("Tray", r"tray\.com\.br|traycorp"),
    ("Wix", r"wixstatic|_wix|x-wix"),
    ("Squarespace", r"(?<!fa-)squarespace"),
    ("Imweb", r"imweb\.me|imwebapis\.com|cdn\.imweb"),
    ("Duda", r"irp\.cdn-website\.com|dudaone|multiscreensite"),
    ("GoDaddy Website Builder", r"img1\.wsimg\.com|godaddy-?sites|websites\.godaddy"),
    ("Cafe24", r"cafe24|echosting\.cafe24|ec-base-"),
    ("Godomall (NHN Commerce)", r"godomall|nhn-commerce"),
    ("SmartEtailing", r"(?<!cafe24)smartetailing|/product/[a-z0-9-]+-\d+-1\.htm"),
    ("Rain POS", r"rainpos|rain-pos|quiltstorewebsites|rainretail"),
    ("Ecwid", r"app\.ecwid\.com|ecwid\.com/script|Ecwid\.OnAPILoaded|ecwid-store"),
    ("Spryker", r"spryker"),
    ("Sylius", r"sylius"),
    ("Optimizely Commerce / Episerver", r"episerver|optimizely\.commerce|/episerver/"),
    ("Sitecore", r"sitecore"),
    ("Kentico", r"kentico"),
    ("Umbraco", r"umbraco"),
    ("WordPress", r"wp-content|wp-json"),
    ("Drupal", r"(?<!fa-)drupal|/sites/default/files"),
]

SAAS = {"Shopify", "BigCommerce", "Nuvemshop / Tiendanube", "Tray", "Wix", "Squarespace", "Cafe24",
        "Godomall (NHN Commerce)", "Duda", "GoDaddy Website Builder", "Imweb", "Shoptet", "IdoSell", "Ecwid",
        "Fourthwall"}
NOT_SHOP = {"WordPress", "Drupal", "Sitecore", "Kentico", "Umbraco", "Optimizely Commerce / Episerver"}


def detect(blob: str) -> list[str]:
    """Platforms whose fingerprint appears in the page HTML, headers and cookie names, in table order."""
    blob = OFF_SETTINGS.sub(" ", blob or "")
    return [name for name, pat in PLATFORMS if re.search(pat, blob, re.I)]


def is_commerce_platform(names: list[str]) -> bool:
    """At least one detected platform is an e-commerce platform (not only a CMS)."""
    return any(n not in NOT_SHOP for n in names)
