from acr_scanner.platform import detect, is_commerce_platform


def test_detects_fourthwall_asset_hosts():
    names = detect("<script src='https://cdn.fourthwall.com/store.js'></script> imgproxy.fourthwall.com")
    assert names == ["Fourthwall"]
    assert is_commerce_platform(names)


def test_bare_fourthwall_link_is_not_a_platform_fingerprint():
    assert detect('<a href="https://fourthwall.com">powered by</a>') == []
