"""Catálogo x64. Os links temporários do Windows são obtidos no momento do pedido."""

import json
import re
import time
from urllib.parse import urlsplit

from core.iso_downloader import build_iso_opener, is_allowed_iso_url


CATALOG = {
    "windows11": {"label": "Windows 11", "family": "windows", "filename": "Windows_11_pt-BR_x64.iso"},
    "windows10": {"label": "Windows 10", "family": "windows", "filename": "Windows_10_pt-BR_x64.iso"},
    "ubuntu": {"label": "Ubuntu Desktop LTS", "family": "linux", "filename": "Ubuntu_Desktop_LTS_amd64.iso"},
    "debian": {"label": "Debian netinst", "family": "linux", "filename": "Debian_netinst_amd64.iso"},
}

_LINUX = {
    "ubuntu": ("https://releases.ubuntu.com/26.04/", r"ubuntu-([0-9.]+)-desktop-amd64\.iso"),
    "debian": ("https://cdimage.debian.org/debian-cd/current/amd64/iso-cd/", r"debian-([0-9.]+)-amd64-netinst\.iso"),
}


def resolve_iso(provider, check_cancel):
    check_cancel()
    if provider not in CATALOG:
        raise ValueError("Sistema desconhecido.")
    if provider not in _LINUX:
        return _windows_iso(provider, check_cancel)
    base, pattern = _LINUX[provider]
    with build_iso_opener(provider).open(base + "SHA256SUMS", timeout=15) as response:
        manifest = response.read(128 * 1024).decode("utf-8")
    check_cancel()
    versions = []
    for line in manifest.splitlines():
        fields = line.split()
        if len(fields) != 2 or not re.fullmatch("[0-9a-fA-F]{64}", fields[0]):
            continue
        name = fields[1].lstrip("*")
        match = re.fullmatch(pattern, name)
        if match:
            versions.append((tuple(map(int, match[1].split("."))), name, fields[0]))
    if not versions:
        raise ValueError("O distribuidor ainda não publicou a imagem esperada no catálogo.")
    _, name, sha256 = max(versions)
    return base + name, sha256


# Run the publisher's own two-step form in an isolated WebView2 control. The
# remote document never receives the application's pywebview API.
_READ_FORM = r"""
(() => {
  if (location.hostname !== 'www.microsoft.com' || document.readyState !== 'complete') return null;
  if (/access denied|request rejected/i.test(document.title)) return {error: true};
  const anchors = document.querySelectorAll('a[href]');
  const checksum = Array.from(document.querySelectorAll('tr')).find(row =>
    /(?:Brazilian Portuguese|Portuguese\s*\(Brazil\))\s*64.bit/i.test(row.cells[0]?.textContent || ''))
    ?.cells[1]?.textContent.trim();
  for (const a of anchors) {
    const u = new URL(a.href, document.baseURI);
    if (!/\.iso$/i.test(u.pathname) || !/x64/i.test(u.pathname)) continue;
    if (checksum && /^[a-f0-9]{64}$/i.test(checksum)) return {url: u.href, hash: checksum};
  }
  if (document.querySelector('[data-ccb-submitted]') && [...document.querySelectorAll('#errorModalMessage')].some(e =>
      e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden' && e.textContent.trim()))
    return {error: true};
  function choose(id, submit, matches) {
    const select = document.getElementById(id);
    const button = document.getElementById(submit);
    if (!select || !button || select.dataset.ccbSubmitted) return;
    const option = Array.from(select.options).find(o => matches(o.textContent.trim()) && o.value !== 'null');
    if (!option) return;
    select.dataset.ccbSubmitted = '1';
    select.value = option.value;
    select.dispatchEvent(new Event('change', {bubbles: true}));
    button.click();
  }
  choose('product-edition', 'submit-product-edition', t => /Windows (?:10|11)/i.test(t) && !/arm/i.test(t));
  choose('product-languages', 'submit-sku', t => /Brazilian Portuguese|Portuguese\s*\(Brazil(?:ian)?\)|Português\s*\(Brasil\)/i.test(t));
  return null;
})()
"""


def _windows_iso(provider, check_cancel):
    import webview
    from Microsoft.Web.WebView2.WinForms import WebView2
    from System import Action

    form = webview.windows[0].native
    deadline = time.monotonic() + 240
    slug = "windows10ISO" if provider == "windows10" else "windows11"
    page = "https://www.microsoft.com/en-us/software-download/" + slug
    browser = None

    def ui(fn):
        result = []
        def call():
            try:
                result.append((True, fn()))
            except Exception as exc:
                result.append((False, exc))
        form.Invoke(Action(call))
        ok, value = result[0]
        if not ok:
            raise value
        return value

    def wait():
        check_cancel()
        if time.monotonic() > deadline:
            raise TimeoutError("A Microsoft demorou para gerar o link.")
        time.sleep(0.4)

    def await_task(task):
        while not task.IsCompleted:
            wait()
        return task.GetAwaiter().GetResult()

    def initialize():
        nonlocal browser
        browser = WebView2()
        browser.CreationProperties = form.webview.CreationProperties
        browser.Visible = False
        form.Controls.Add(browser)
        _ = browser.Handle
        return browser.EnsureCoreWebView2Async(None)

    def navigate():
        core = browser.CoreWebView2
        core.Settings.IsWebMessageEnabled = False
        core.Settings.AreHostObjectsAllowed = False
        core.Settings.AreDefaultScriptDialogsEnabled = False
        if provider == "windows10":
            # The Windows browser page offers the Media Creation Tool. The
            # platform-neutral ISO catalogue is the one that lists disk images.
            core.Settings.UserAgent = "CommandCenterBoost/1.5 (ISO catalog; WebView2)"
        def restrict(sender, args):
            if urlsplit(str(args.Uri)).hostname != "www.microsoft.com":
                args.Cancel = True
        def block_popup(sender, args):
            args.Handled = True
        core.NavigationStarting += restrict
        core.NewWindowRequested += block_popup
        core.Navigate(page)

    try:
        await_task(ui(initialize))
        ui(navigate)
        while True:
            wait()
            raw = await_task(ui(lambda: browser.CoreWebView2.ExecuteScriptAsync(_READ_FORM)))
            item = json.loads(raw or "null")
            if not item:
                continue
            if item.get("error"):
                raise ValueError("A Microsoft não liberou o link da ISO. Tente novamente ou baixe a ferramenta oficial abaixo.")
            url = item.get("url", "")
            checksum = item.get("hash", "")
            if not is_allowed_iso_url(url, provider) or not re.fullmatch("[0-9a-fA-F]{64}", checksum):
                raise ValueError("Não foi possível confirmar a origem e o SHA-256 desta ISO do Windows.")
            return url, checksum
    finally:
        if browser is not None and not form.IsDisposed:
            ui(browser.Dispose)
