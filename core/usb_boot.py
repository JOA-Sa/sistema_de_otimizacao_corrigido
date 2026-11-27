import os
import re
import shutil
import subprocess
import json
import sys
import tempfile
import psutil
from typing import List, Dict, Any, Callable
from core.unattend_generator import UnattendGenerator

NO_WINDOW = 0x08000000


class USBManager:
    """Gerenciador de unidades USB removiveis para criacao de midia bootavel e injecao de autounattend.xml."""

    def __init__(self):
        self.unattend_gen = UnattendGenerator()

    @staticmethod
    def _normalize_drive_letter(value: str) -> str:
        match = re.fullmatch(r"\s*([A-Za-z]):?\\?\s*", str(value or ""))
        if not match:
            raise ValueError("Informe uma letra de unidade válida, como E:. ")
        return match.group(1).upper()

    @staticmethod
    def inspect_driver_folder(folder_path: str) -> Dict[str, Any]:
        folder = os.path.realpath(os.path.expanduser(str(folder_path or "")))
        if not os.path.isdir(folder):
            raise ValueError("Selecione uma pasta de drivers válida.")

        inf_count = 0
        file_count = 0
        size_bytes = 0
        for root, dirs, files in os.walk(folder, followlinks=False):
            dirs[:] = [name for name in dirs if not os.path.islink(os.path.join(root, name))]
            for name in files:
                path = os.path.join(root, name)
                if os.path.islink(path):
                    continue
                try:
                    size_bytes += os.path.getsize(path)
                    file_count += 1
                    inf_count += int(name.lower().endswith(".inf"))
                except OSError:
                    continue

        if inf_count == 0:
            raise ValueError("Essa pasta não contém arquivos .INF. Extraia o pacote do fabricante antes de selecioná-la.")
        return {"path": folder, "inf_count": inf_count, "file_count": file_count, "size_bytes": size_bytes}

    def copy_driver_packages(self, drive_path: str, driver_sources: Dict[str, str], progress_callback=None):
        packages = [(key, path) for key, path in (driver_sources or {}).items() if key in ("Network", "Video") and path]
        if not packages:
            return {"file_count": 0, "size_bytes": 0}

        drive_letter = self._normalize_drive_letter(drive_path)
        drive_path = f"{drive_letter}:\\"

        inspected = [(key, self.inspect_driver_folder(path)) for key, path in packages]
        usb_root = os.path.realpath(os.path.abspath(drive_path))
        for _, info in inspected:
            try:
                if os.path.commonpath([usb_root, info["path"]]) == usb_root:
                    raise ValueError("A pasta de origem dos drivers não pode ficar dentro do pendrive de destino.")
            except ValueError as exc:
                if "não pode ficar" in str(exc):
                    raise

        target_root = os.path.join(drive_path, "sources", "$OEM$", "$1", "CCBDrivers", "CommandCenterBoost")
        os.makedirs(target_root, exist_ok=True)
        total_files = sum(info["file_count"] for _, info in inspected)
        copied_files = 0
        total_bytes = sum(info["size_bytes"] for _, info in inspected)
        if shutil.disk_usage(drive_path).free < total_bytes:
            raise RuntimeError("Não há espaço livre suficiente no pendrive para copiar os drivers selecionados.")

        for key, info in inspected:
            destination_root = os.path.join(target_root, key)
            # Replace only this tool's staged copy so an old driver folder cannot be mixed in.
            if os.path.isdir(destination_root):
                shutil.rmtree(destination_root)
            os.makedirs(destination_root, exist_ok=True)
            source_root = info["path"]
            for root, dirs, files in os.walk(source_root, followlinks=False):
                dirs[:] = [name for name in dirs if not os.path.islink(os.path.join(root, name))]
                relative = os.path.relpath(root, source_root)
                target_dir = destination_root if relative == "." else os.path.join(destination_root, relative)
                os.makedirs(target_dir, exist_ok=True)
                for name in files:
                    source = os.path.join(root, name)
                    if os.path.islink(source):
                        continue
                    target = os.path.join(target_dir, name)
                    try:
                        shutil.copy2(source, target)
                        copied_files += 1
                        if progress_callback:
                            progress_callback(
                                "Copiando drivers de " + ("rede/Wi-Fi" if key == "Network" else "vídeo") +
                                " · " + str(copied_files) + "/" + str(total_files) + " arquivos",
                                copied_files / max(1, total_files),
                            )
                    except OSError as exc:
                        raise RuntimeError("Não foi possível copiar o pacote de driver: " + name) from exc

        return {"file_count": copied_files, "size_bytes": total_bytes}

    def list_usb_drives(self) -> List[Dict[str, Any]]:
        drives = []
        try:
            ps_cmd = (
                "Get-Disk | Where-Object { $_.Bustype -eq 'USB' } | ForEach-Object { "
                "$disk = $_; "
                "Get-Partition -DiskNumber $disk.Number | Where-Object { $_.DriveLetter } | ForEach-Object { "
                "$part = $_; "
                "$vol = Get-Volume -DriveLetter $part.DriveLetter; "
                "[PSCustomObject]@{ "
                "DriveLetter = $part.DriveLetter; "
                "FriendlyName = $disk.FriendlyName; "
                "FileSystem = $vol.FileSystem; "
                "Size = $disk.Size; "
                "SizeRemaining = $vol.SizeRemaining; "
                "HealthStatus = $disk.HealthStatus; "
                "VolumeId = $vol.UniqueId; "
                "DiskUniqueId = $disk.UniqueId; "
                "SerialNumber = $disk.SerialNumber; "
                "DiskNumber = $disk.Number "
                "} } } | ConvertTo-Json"
            )
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                timeout=20,
                creationflags=NO_WINDOW,
            )
            if res.returncode == 0 and res.stdout.strip():
                data = json.loads(res.stdout)
                if isinstance(data, dict):
                    data = [data]
                for item in data:
                    letter = str(item.get("DriveLetter", "")).upper()
                    if letter:
                        size_bytes = int(item.get("Size", 0))
                        free_bytes = int(item.get("SizeRemaining", 0))
                        drives.append({
                            "letter": f"{letter}:",
                            "path": f"{letter}:\\",
                            "name": item.get("FriendlyName", "Dispositivo USB"),
                            "fs": item.get("FileSystem", "FAT32"),
                            "total_gb": round(size_bytes / (1024 ** 3), 2),
                            "free_gb": round(free_bytes / (1024 ** 3), 2),
                            "is_usb": True,
                            "volume_id": item.get("VolumeId"),
                            "unique_id": item.get("DiskUniqueId"),
                            "serial_number": item.get("SerialNumber"),
                            "disk_number": item.get("DiskNumber"),
                        })
        except Exception:
            pass

        if not drives:
            for part in psutil.disk_partitions(all=False):
                if "removable" in part.opts.lower():
                    if part.mountpoint.upper().startswith("C:"):
                        continue
                    try:
                        usage = psutil.disk_usage(part.mountpoint)
                        drives.append({
                            "letter": part.device.rstrip("\\"),
                            "path": part.mountpoint,
                            "name": "Unidade Removível",
                            "fs": part.fstype,
                            "total_gb": round(usage.total / (1024 ** 3), 2),
                            "free_gb": round(usage.free / (1024 ** 3), 2),
                            "is_usb": True,
                        })
                    except Exception:
                        continue

        return drives

    def inject_unattend(self, drive_path: str, options: Dict[str, Any]) -> str:
        drive_letter = self._normalize_drive_letter(drive_path)
        drive_path = f"{drive_letter}:\\"
        if not os.path.exists(drive_path):
            raise FileNotFoundError(f"A unidade {drive_path} não foi encontrada.")

        target_file = os.path.join(drive_path, "autounattend.xml")
        self.unattend_gen.save_to_file(target_file, options)
        return target_file

    def _get_drive_filesystem(self, drive_path: str) -> str:
        letter = self._normalize_drive_letter(drive_path)
        ps_cmd = f"(Get-Volume -DriveLetter {letter}).FileSystem"
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=NO_WINDOW,
        )
        if res.returncode != 0:
            raise RuntimeError("Não foi possível confirmar o sistema de arquivos do pendrive.")
        filesystem = res.stdout.strip().upper()
        if filesystem not in ("FAT32", "NTFS", "EXFAT"):
            raise RuntimeError("O Windows informou um sistema de arquivos desconhecido para o pendrive.")
        return filesystem

    def format_drive(self, drive_letter: str, filesystem: str = "FAT32", label: str = "WIN_BOOT") -> bool:
        clean_letter = str(drive_letter or "").strip()
        if not re.fullmatch(r"[A-Za-z]", clean_letter):
            raise ValueError("Informe somente uma letra de unidade, como E.")
        clean_letter = clean_letter.upper()
        filesystem = str(filesystem or "").upper()
        if filesystem not in ("FAT32", "NTFS", "EXFAT"):
            raise ValueError("Sistema de arquivos não permitido.")
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", str(label or "")):
            raise ValueError("O rótulo da unidade não é válido.")
        ps_cmd = f"Format-Volume -DriveLetter {clean_letter} -FileSystem {filesystem} -NewFileSystemLabel '{label}' -Force -Confirm:$false"
        res = subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            # Formatting can legitimately take a long time.
            creationflags=NO_WINDOW,
        )
        return res.returncode == 0

    @staticmethod
    def _split_large_install_image(source_file: str, destination_dir: str, progress_callback=None):
        """Create FAT32-compatible SWM files, converting a large ESD when needed."""
        source_name = os.path.basename(source_file)
        staging_root = tempfile.mkdtemp(prefix="ccb-install-image-")
        try:
            split_source = source_file
            if source_name.lower().endswith(".esd"):
                info = shutil.disk_usage(staging_root)
                staging_required = os.path.getsize(source_file) * 2 + 1024 * 1024 * 1024
                if info.free < staging_required:
                    raise RuntimeError("Não há espaço livre suficiente no disco do Windows para converter install.esd temporariamente.")
                if progress_callback:
                    progress_callback("Convertendo install.esd para WIM antes de dividir…", 0.52)
                info_result = subprocess.run(
                    ["dism", "/Get-WimInfo", f"/WimFile:{source_file}", "/English"],
                    capture_output=True,
                    text=True,
                    timeout=300,
                    creationflags=NO_WINDOW,
                )
                if info_result.returncode != 0:
                    raise RuntimeError("O DISM não conseguiu ler install.esd: " + (info_result.stderr or info_result.stdout)[-1200:])
                indexes = sorted({int(value) for value in re.findall(r"(?m)^\s*Index\s*:\s*(\d+)\s*$", info_result.stdout)})
                if not indexes:
                    raise RuntimeError("Não foi possível identificar as edições contidas em install.esd.")

                split_source = os.path.join(staging_root, "install.wim")
                for index, image_index in enumerate(indexes, start=1):
                    export_result = subprocess.run(
                        [
                            "dism", "/Export-Image", f"/SourceImageFile:{source_file}",
                            f"/SourceIndex:{image_index}", f"/DestinationImageFile:{split_source}",
                            "/Compress:max", "/CheckIntegrity", "/English",
                        ],
                        capture_output=True,
                        text=True,
                        timeout=3600,
                        creationflags=NO_WINDOW,
                    )
                    if export_result.returncode != 0:
                        raise RuntimeError("Falha ao converter uma edição de install.esd: " + (export_result.stderr or export_result.stdout)[-1200:])
                    if progress_callback:
                        progress_callback(f"Convertendo edição {index}/{len(indexes)} de install.esd…", 0.53 + 0.12 * (index / len(indexes)))

            split_base = os.path.join(staging_root, "install.swm")
            split_result = subprocess.run(
                [
                    "dism", "/Split-Image", f"/ImageFile:{split_source}",
                    f"/SWMFile:{split_base}", "/FileSize:3800", "/CheckIntegrity", "/English",
                ],
                capture_output=True,
                text=True,
                timeout=3600,
                creationflags=NO_WINDOW,
            )
            if split_result.returncode != 0:
                raise RuntimeError("Falha ao dividir a imagem do Windows para FAT32: " + (split_result.stderr or split_result.stdout)[-1200:])

            split_files = sorted(
                (os.path.join(staging_root, name) for name in os.listdir(staging_root) if re.fullmatch(r"install\d*\.swm", name, re.IGNORECASE)),
                key=lambda path: (0 if path.lower().endswith("install.swm") else int(re.search(r"install(\d+)\.swm$", path, re.IGNORECASE).group(1))),
            )
            if not split_files:
                raise RuntimeError("O DISM terminou sem criar os arquivos install*.swm.")
            destination_drive = os.path.splitdrive(os.path.abspath(destination_dir))[0]
            if destination_drive:
                volume_path = destination_drive + os.sep
                split_bytes = sum(os.path.getsize(path) for path in split_files)
                if shutil.disk_usage(volume_path).free < split_bytes:
                    raise RuntimeError("Não há espaço livre suficiente no pendrive para gravar install*.swm.")
            os.makedirs(destination_dir, exist_ok=True)
            for path in split_files:
                shutil.copy2(path, os.path.join(destination_dir, os.path.basename(path)))
        finally:
            shutil.rmtree(staging_root, ignore_errors=True)

    def create_bootable_from_iso(
        self,
        iso_path: str,
        drive_path: str,
        unattend_options: Dict[str, Any] = None,
        progress_callback: Callable[[str, float], None] = None,
        driver_sources: Dict[str, str] = None,
        destination_validator: Callable[[], Any] = None,
    ) -> bool:
        if not os.path.isfile(iso_path):
            raise FileNotFoundError(f"Arquivo ISO não encontrado: {iso_path}")

        drive_letter = self._normalize_drive_letter(drive_path)
        drive_path = f"{drive_letter}:\\"

        if progress_callback:
            progress_callback("Montando imagem ISO do Windows...", 0.1)

        escaped_iso = os.path.abspath(iso_path).replace("'", "''")
        mount_attempted = False
        try:
            mount_attempted = True
            mount_cmd = f"(Mount-DiskImage -ImagePath '{escaped_iso}' -PassThru | Get-Volume).DriveLetter"
            res = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", mount_cmd],
                capture_output=True,
                text=True,
                timeout=90,
                creationflags=NO_WINDOW,
            )
            iso_letter = res.stdout.strip()
            if res.returncode != 0 or not re.fullmatch(r"[A-Za-z]:?", iso_letter):
                mount_cmd = f"Mount-DiskImage -ImagePath '{escaped_iso}'; (Get-DiskImage -ImagePath '{escaped_iso}' | Get-Volume).DriveLetter"
                res = subprocess.run(
                    ["powershell", "-NoProfile", "-NonInteractive", "-Command", mount_cmd],
                    capture_output=True,
                    text=True,
                    timeout=90,
                    creationflags=NO_WINDOW,
                )
                iso_letter = res.stdout.strip()
            if res.returncode != 0 or not re.fullmatch(r"[A-Za-z]:?", iso_letter):
                raise RuntimeError("Não foi possível montar a imagem ISO.")

            iso_drive = f"{iso_letter[0].upper()}:\\"
            # The local file picker can also be used to reopen a downloaded Linux ISO.
            sources = os.path.join(iso_drive, "sources")
            if not os.path.isfile(os.path.join(sources, "boot.wim")) or not any(
                os.path.isfile(os.path.join(sources, image))
                for image in ("install.wim", "install.esd", "install.swm")
            ):
                raise ValueError("Selecione uma ISO de instalação do Windows para criar este pendrive.")
            target_fs = self._get_drive_filesystem(drive_path)
            if target_fs != "FAT32":
                raise ValueError("Para criar uma mídia UEFI compatível, formate o pendrive em FAT32 antes de copiar os arquivos.")

            if progress_callback:
                progress_callback(f"ISO montada em {iso_drive} (Destino: {target_fs}). Coletando arquivos...", 0.2)

            all_files = []
            for root, dirs, files in os.walk(iso_drive, followlinks=False):
                dirs[:] = [name for name in dirs if not os.path.islink(os.path.join(root, name))]
                for f in files:
                    source_file = os.path.join(root, f)
                    if not os.path.islink(source_file):
                        all_files.append(source_file)

            total_files = len(all_files)
            if total_files == 0:
                raise RuntimeError("A imagem ISO não contém arquivos legíveis.")

            total_bytes = sum(os.path.getsize(path) for path in all_files)
            fat32_limit = 4 * 1024 * 1024 * 1024 - 1
            unsupported_large_files = [
                path for path in all_files
                if os.path.getsize(path) > fat32_limit
                and os.path.basename(path).lower() not in ("install.wim", "install.esd")
            ]
            if unsupported_large_files:
                raise RuntimeError("A ISO contém um arquivo maior que o limite do FAT32 que não pode ser dividido automaticamente: " + os.path.basename(unsupported_large_files[0]))
            driver_bytes = 0
            for folder in (driver_sources or {}).values():
                driver_bytes += self.inspect_driver_folder(folder)["size_bytes"]
            free_bytes = shutil.disk_usage(drive_path).free
            required_bytes = total_bytes + driver_bytes + 256 * 1024 * 1024
            if free_bytes < required_bytes:
                raise RuntimeError(
                    f"Espaço insuficiente no pendrive: livres {free_bytes / (1024 ** 3):.2f} GB; "
                    f"estimativa necessária {required_bytes / (1024 ** 3):.2f} GB."
                )

            if destination_validator:
                destination_validator()

            for idx, src_file in enumerate(all_files, start=1):
                rel_path = os.path.relpath(src_file, iso_drive)
                dest_file = os.path.join(drive_path, rel_path)
                os.makedirs(os.path.dirname(dest_file), exist_ok=True)

                file_size = os.path.getsize(src_file)

                is_large_install = (
                    file_size > fat32_limit
                    and os.path.basename(src_file).lower() in ("install.wim", "install.esd")
                )
                if is_large_install:
                    self._split_large_install_image(src_file, os.path.dirname(dest_file), progress_callback)
                else:
                    shutil.copy2(src_file, dest_file)

                if progress_callback and idx % 20 == 0:
                    pct = 0.2 + (0.7 * (idx / total_files))
                    progress_callback(f"Copiando ({idx}/{total_files}): {rel_path}", pct)

            if driver_sources:
                if progress_callback:
                    progress_callback("Preparando drivers offline para a instalação do Windows…", 0.91)
                self.copy_driver_packages(
                    drive_path,
                    driver_sources,
                    lambda message, percent: progress_callback(message, 0.91 + 0.06 * percent)
                    if progress_callback else None,
                )

            if unattend_options:
                if progress_callback:
                    progress_callback("Injetando arquivo autounattend.xml na raiz do pendrive…", 0.98)
                self.inject_unattend(drive_path, unattend_options)

            if progress_callback:
                progress_callback("Mídia bootável criada com sucesso!", 1.0)

            return True

        finally:
            if mount_attempted:
                dismount_cmd = f"Dismount-DiskImage -ImagePath '{escaped_iso}'"
                active_exception = sys.exc_info()[0]
                try:
                    cleanup_result = subprocess.run(
                        ["powershell", "-NoProfile", "-NonInteractive", "-Command", dismount_cmd],
                        capture_output=True,
                        text=True,
                        timeout=90,
                        creationflags=NO_WINDOW,
                    )
                    if cleanup_result.returncode != 0 and active_exception is None:
                        raise RuntimeError("A mídia foi copiada, mas o Windows não conseguiu desmontar a ISO.")
                except Exception as cleanup_error:
                    if active_exception is None:
                        raise RuntimeError("Não foi possível desmontar a imagem ISO do Windows.") from cleanup_error
