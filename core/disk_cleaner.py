import ctypes
import fnmatch
import os
import shutil
from typing import Any, Dict, List, Optional, Tuple

SHERB_NOCONFIRMATION = 0x00000001
SHERB_NOPROGRESSUI = 0x00000002
SHERB_NOSOUND = 0x00000004
E_UNEXPECTED = -2147418113


class CleanTarget:
    def __init__(
        self,
        key: str,
        name: str,
        description: str,
        paths: List[str],
        *,
        default_selected: bool = True,
        file_patterns: Optional[List[str]] = None,
    ):
        self.key = key
        self.name = name
        self.description = description
        self.paths = [os.path.abspath(path) for path in paths if path and os.path.isabs(path)]
        self.default_selected = default_selected
        self.file_patterns = file_patterns or []


class DiskCleaner:
    def __init__(self, target_user_profile: Optional[str] = None):
        environment_profile = os.environ.get("USERPROFILE", "")
        supplied_profile = os.path.abspath(target_user_profile) if target_user_profile else ""
        same_user = bool(
            supplied_profile
            and environment_profile
            and os.path.normcase(supplied_profile) == os.path.normcase(os.path.abspath(environment_profile))
        )

        if supplied_profile and not same_user:
            local_app_data = os.path.join(supplied_profile, "AppData", "Local")
            user_temp = os.path.join(local_app_data, "Temp")
        else:
            local_app_data = os.environ.get("LOCALAPPDATA", "")
            user_temp = os.environ.get("TEMP", "")

        windir = os.environ.get("WINDIR", r"C:\Windows")
        program_data = os.environ.get("PROGRAMDATA", r"C:\ProgramData")

        self.targets = [
            CleanTarget(
                "user_temp",
                "Arquivos Temporários do Usuário",
                "Arquivos temporários do perfil original que iniciou o aplicativo.",
                [user_temp],
            ),
            CleanTarget(
                "windows_temp",
                "Arquivos Temporários do Windows",
                "Arquivos temporários mantidos pelo sistema operacional em C:\\Windows\\Temp.",
                [os.path.join(windir, "Temp")],
            ),
            CleanTarget(
                "windows_prefetch",
                "Cache do Prefetch do Windows",
                "Cache de pré-carregamento; limpá-lo pode deixar a próxima inicialização mais lenta.",
                [os.path.join(windir, "Prefetch")],
                default_selected=False,
            ),
            CleanTarget(
                "windows_update",
                "Cache de Downloads do Windows Update",
                "Arquivos de instalação de atualizações já baixadas pelo Windows Update.",
                [os.path.join(windir, "SoftwareDistribution", "Download")],
            ),
            CleanTarget(
                "thumbnails",
                "Cache de Miniaturas (Thumbnails)",
                "Somente arquivos thumbcache_*.db; os demais arquivos do Explorer são preservados.",
                [os.path.join(local_app_data, "Microsoft", "Windows", "Explorer")],
                file_patterns=["thumbcache_*.db"],
            ),
            CleanTarget(
                "browser_chrome",
                "Cache do Google Chrome",
                "Arquivos temporários e dados de navegação do Chrome (perfil padrão).",
                [os.path.join(local_app_data, "Google", "Chrome", "User Data", "Default", "Cache", "Cache_Data")],
            ),
            CleanTarget(
                "browser_edge",
                "Cache do Microsoft Edge",
                "Arquivos de cache e imagens temporárias do Edge (perfil padrão).",
                [os.path.join(local_app_data, "Microsoft", "Edge", "User Data", "Default", "Cache", "Cache_Data")],
            ),
            CleanTarget(
                "browser_brave",
                "Cache do Brave Browser",
                "Cache de navegação do Brave (perfil padrão).",
                [os.path.join(local_app_data, "BraveSoftware", "Brave-Browser", "User Data", "Default", "Cache", "Cache_Data")],
            ),
            CleanTarget(
                "browser_opera",
                "Cache do Opera / Opera GX",
                "Cache temporário dos perfis padrão do Opera e Opera GX.",
                [
                    os.path.join(local_app_data, "Opera Software", "Opera Stable", "Cache", "Cache_Data"),
                    os.path.join(local_app_data, "Opera Software", "Opera GX Stable", "Cache", "Cache_Data"),
                ],
            ),
            CleanTarget(
                "crash_dumps",
                "Relatórios de Erros e Crash Dumps",
                "Logs e despejos de memória gerados por falhas de programas.",
                [
                    os.path.join(local_app_data, "CrashDumps"),
                    os.path.join(program_data, "Microsoft", "Windows", "WER"),
                ],
            ),
        ]

    @staticmethod
    def _matching_files(folder: str, patterns: List[str]):
        for root, dirs, files in os.walk(folder, followlinks=False):
            dirs[:] = [name for name in dirs if not os.path.islink(os.path.join(root, name))]
            for name in files:
                if any(fnmatch.fnmatch(name.lower(), pattern.lower()) for pattern in patterns):
                    path = os.path.join(root, name)
                    if not os.path.islink(path):
                        yield path

    def _get_dir_size_and_count(
        self,
        folder: str,
        file_patterns: Optional[List[str]] = None,
    ) -> Tuple[int, int]:
        total_size = 0
        file_count = 0
        if not os.path.exists(folder):
            return 0, 0

        try:
            if file_patterns:
                files = self._matching_files(folder, file_patterns)
                for path in files:
                    try:
                        total_size += os.path.getsize(path)
                        file_count += 1
                    except OSError:
                        continue
                return total_size, file_count

            for root, dirs, files in os.walk(folder, followlinks=False):
                dirs[:] = [name for name in dirs if not os.path.islink(os.path.join(root, name))]
                for name in files:
                    try:
                        path = os.path.join(root, name)
                        if not os.path.islink(path):
                            total_size += os.path.getsize(path)
                            file_count += 1
                    except OSError:
                        continue
        except OSError:
            pass
        return total_size, file_count

    def scan(self) -> Dict[str, Dict[str, Any]]:
        results = {}
        for target in self.targets:
            total_bytes = 0
            total_files = 0
            for path in target.paths:
                if os.path.isdir(path):
                    size, count = self._get_dir_size_and_count(path, target.file_patterns)
                    total_bytes += size
                    total_files += count
            results[target.key] = {
                "name": target.name,
                "description": target.description,
                "bytes": total_bytes,
                "mb": round(total_bytes / (1024 * 1024), 2),
                "gb": round(total_bytes / (1024 ** 3), 2),
                "files": total_files,
                "default_selected": target.default_selected,
            }
        return results

    def clean(self, selected_keys: Optional[List[str]] = None, empty_recycle_bin: bool = False) -> Dict[str, Any]:
        if selected_keys is None:
            selected_keys = [target.key for target in self.targets if target.default_selected]

        freed_bytes = 0
        deleted_files = 0
        failed_files = 0

        for target in self.targets:
            if target.key not in selected_keys:
                continue

            for path in target.paths:
                if not os.path.isdir(path):
                    continue

                if target.file_patterns:
                    for file_path in self._matching_files(path, target.file_patterns):
                        try:
                            size = os.path.getsize(file_path)
                            os.remove(file_path)
                            freed_bytes += size
                            deleted_files += 1
                        except OSError:
                            failed_files += 1
                    continue

                try:
                    for item in os.listdir(path):
                        item_path = os.path.join(path, item)
                        try:
                            if os.path.islink(item_path) or os.path.isfile(item_path):
                                size = os.path.getsize(item_path)
                                os.remove(item_path)
                                freed_bytes += size
                                deleted_files += 1
                            elif os.path.isdir(item_path):
                                size, count = self._get_dir_size_and_count(item_path)
                                shutil.rmtree(item_path, ignore_errors=True)
                                if not os.path.exists(item_path):
                                    freed_bytes += size
                                    deleted_files += count
                                else:
                                    after_size, after_count = self._get_dir_size_and_count(item_path)
                                    freed_bytes += max(0, size - after_size)
                                    deleted_files += max(0, count - after_count)
                                    failed_files += 1
                        except OSError:
                            failed_files += 1
                except OSError:
                    failed_files += 1

        recycle_bin_ok = False
        if empty_recycle_bin:
            try:
                result = ctypes.windll.shell32.SHEmptyRecycleBinW(
                    None,
                    None,
                    SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND,
                )
                recycle_bin_ok = result in (0, E_UNEXPECTED)
            except Exception:
                recycle_bin_ok = False

        return {
            "freed_bytes": freed_bytes,
            "freed_mb": round(freed_bytes / (1024 * 1024), 2),
            "freed_gb": round(freed_bytes / (1024 ** 3), 2),
            "deleted_files": deleted_files,
            "failed_files": failed_files,
            "recycle_bin_requested": bool(empty_recycle_bin),
            "recycle_bin_emptied": recycle_bin_ok,
        }
