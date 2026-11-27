"""Transferência de imagens de instalação a partir dos servidores oficiais."""

import hashlib
import os
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Optional


_WINDOWS_PROVIDERS = {"microsoft", "windows10", "windows11"}
_MEDIA_TOOLS = {
    "windows10": "https://go.microsoft.com/fwlink/?LinkId=2265055",
    "windows11": "https://go.microsoft.com/fwlink/?linkid=2156295",
}
_LINUX_HOSTS = {
    "ubuntu": {"releases.ubuntu.com"},
    "debian": {"cdimage.debian.org"},
}
_MIB = 1024 ** 2
_GIB = 1024 ** 3
_SECTOR = 2048


def is_allowed_iso_url(url: str, provider: str) -> bool:
    """Também usada nos redirecionamentos; cada provedor tem origens próprias."""
    try:
        if not isinstance(url, str) or "\\" in url or any(ord(ch) < 32 for ch in url):
            return False
        parsed = urllib.parse.urlsplit(url)
        if (parsed.scheme != "https" or parsed.port not in (None, 443)
                or parsed.username is not None or parsed.password is not None):
            return False
        host = (parsed.hostname or "").lower().rstrip(".")
        if provider in _WINDOWS_PROVIDERS:
            return any(host == root or host.endswith("." + root)
                       for root in ("microsoft.com", "windowsupdate.com"))
        if provider == "debian" and (host == "ftp.acc.umu.se" or host.endswith(".ftp.acc.umu.se")):
            return parsed.path.startswith("/debian-cd/")
        return host in _LINUX_HOSTS.get(provider, ())
    except (TypeError, ValueError):
        return False


def is_allowed_microsoft_https_url(url: str) -> bool:
    return is_allowed_iso_url(url, "microsoft")


class _ProviderRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, provider):
        self.provider = provider

    def redirect_request(self, request, fp, code, message, headers, new_url):
        resolved_url = urllib.parse.urljoin(request.full_url, new_url)
        if not is_allowed_iso_url(resolved_url, self.provider):
            raise urllib.error.HTTPError(resolved_url, code,
                                         "Redirecionamento para fora dos servidores oficiais.",
                                         headers, fp)
        return super().redirect_request(request, fp, code, message, headers, resolved_url)


def build_iso_opener(provider: str):
    return urllib.request.build_opener(_ProviderRedirectHandler(provider))


class ISODownloader:
    def __init__(self):
        self._cancel_event = threading.Event()

    def prepare_download(self):
        """Limpa o cancelamento antes de publicar uma nova tarefa como ativa."""
        self._cancel_event.clear()

    def cancel(self):
        self._cancel_event.set()

    @property
    def cancelled(self):
        return self._cancel_event.is_set()

    def check_cancel(self):
        if self.cancelled:
            raise InterruptedError("Download cancelado.")

    def _transfer(self, response, stream, total_size, progress_callback, digest, media_tool):
        started = time.monotonic()
        # Tanto a ISO híbrida de Linux quanto a ISO UDF do Windows trazem um
        # descritor no setor 16. Isso também detecta páginas de erro com HTTP 200.
        prefix = response.read(16 * _SECTOR + 6)
        self.check_cancel()
        if media_tool and not prefix.startswith(b"MZ"):
            raise ValueError("O servidor não enviou a ferramenta de criação de mídia.")
        if not media_tool and prefix[16 * _SECTOR + 1:] not in (b"CD001", b"BEA01", b"NSR02", b"NSR03"):
            raise ValueError("O servidor não retornou uma imagem ISO de instalação válida.")

        last_progress = 0
        downloaded = 0
        chunk = prefix
        # Uma leitura curta deixa o cancelamento responder mesmo em links lentos.
        read_chunk = getattr(response, "read1", response.read)
        while chunk:
            self.check_cancel()
            stream.write(chunk)
            if digest is not None:
                digest.update(chunk)
            downloaded += len(chunk)
            now = time.monotonic()
            if progress_callback and (now - last_progress >= 0.2 or downloaded == total_size):
                elapsed = max(0.001, now - started)
                pct = downloaded / total_size if total_size else 0.0
                progress_callback(pct, downloaded / _GIB, total_size / _GIB, downloaded / _MIB / elapsed)
                last_progress = now
            self.check_cancel()
            chunk = read_chunk(_MIB)

        if total_size and downloaded != total_size:
            raise IOError(f"Download incompleto: foram recebidos {downloaded} de {total_size} bytes.")

    def download_file(
        self,
        url: str,
        dest_path: str,
        progress_callback: Optional[Callable[[float, float, float, float], None]] = None,
        expected_sha256: Optional[str] = None,
        *,
        provider: str = "microsoft",
    ) -> bool:
        return self._download(url, dest_path, progress_callback, expected_sha256, provider, False)

    def download_media_tool(self, provider, dest_path, progress_callback=None):
        return self._download(_MEDIA_TOOLS[provider], dest_path, progress_callback, None, provider, True)

    def _download(self, url, dest_path, progress_callback, expected_sha256, provider, media_tool):
        if not is_allowed_iso_url(url, provider):
            raise ValueError("O link não pertence a um servidor HTTPS permitido para este sistema.")

        expected = str(expected_sha256 or "").strip().lower()
        if expected and (len(expected) != 64 or any(char not in "0123456789abcdef" for char in expected)):
            raise ValueError("O SHA-256 precisa conter exatamente 64 caracteres hexadecimais.")
        digest = hashlib.sha256() if expected else None

        target = os.path.abspath(os.fspath(dest_path))
        request = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) CommandCenterBoost",
            "Accept-Encoding": "identity",
        })
        part_path = None
        try:
            self.check_cancel()
            with build_iso_opener(provider).open(request, timeout=20) as response:
                self.check_cancel()
                if response.status != 200 or response.headers.get("Content-Range"):
                    raise IOError("O servidor não enviou o arquivo completo.")
                media_type = response.headers.get("Content-Type", "").lower()
                if media_type.startswith(("text/", "application/json", "application/xml")):
                    raise ValueError("O servidor retornou uma página em vez da imagem ISO.")
                total_size = int(response.headers.get("Content-Length", 0) or 0)
                with tempfile.NamedTemporaryFile(dir=os.path.dirname(target), suffix=".part.exe" if media_tool else ".part",
                                                 delete=False) as stream:
                    part_path = stream.name
                    self._transfer(response, stream, total_size, progress_callback, digest, media_tool)

            self.check_cancel()
            if expected and digest.hexdigest() != expected:
                raise ValueError("O SHA-256 da ISO não corresponde ao valor esperado.")
            if media_tool:
                signature = subprocess.run(
                    [os.path.join(os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe"),
                     "-NoProfile", "-NonInteractive", "-Command",
                     "$ErrorActionPreference='Stop'; "
                     "Import-Module (Join-Path $PSHOME 'Modules\\Microsoft.PowerShell.Security\\Microsoft.PowerShell.Security.psd1'); "
                     "$s=Get-AuthenticodeSignature -LiteralPath $env:CCB_VERIFY_DOWNLOAD; "
                     "if ($s.Status -ne 'Valid' -or "
                     "$s.SignerCertificate.GetNameInfo('SimpleName',$false) -ne 'Microsoft Corporation') { exit 1 }"],
                    env={**os.environ, "CCB_VERIFY_DOWNLOAD": part_path}, timeout=40,
                    creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True,
                )
                if signature.returncode:
                    raise ValueError("O Windows não confirmou a assinatura da Microsoft na ferramenta.")
            self.check_cancel()
            os.replace(part_path, target)
            part_path = None
            return True
        except (OSError, ValueError):
            if self.cancelled:
                return False
            raise
        finally:
            if part_path:
                try:
                    os.remove(part_path)
                except FileNotFoundError:
                    pass
