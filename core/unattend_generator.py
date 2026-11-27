import os
import re
import tempfile
import xml.etree.ElementTree as ET
from xml.dom import minidom
from typing import Dict, Any


class UnattendGenerator:
    """Gerador de arquivos autounattend.xml para Windows 10 e Windows 11."""

    def generate(self, options: Dict[str, Any]) -> str:
        win_version = options.get("win_version", "11")
        arch = options.get("arch", "amd64")
        username = options.get("username", "Gamer")
        password = options.get("password", "")
        computer_name = options.get("computer_name", "PC-OTIMIZADO")

        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,19}", str(username)) or str(username).endswith((".", " ")):
            raise ValueError("O nome da conta não é válido.")
        if not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,13}[A-Za-z0-9])?", str(computer_name)):
            raise ValueError("O nome do computador não é válido.")
        if len(str(password)) > 128:
            raise ValueError("A senha pode ter no máximo 128 caracteres.")

        bypass_requirements = options.get("bypass_requirements", True)
        bypass_nro = options.get("bypass_nro", True)
        prevent_bitlocker = options.get("prevent_bitlocker", True)

        wipe_disk_0 = options.get("wipe_disk_0", False)

        disable_telemetry = options.get("disable_telemetry", True)
        disable_smartscreen = options.get("disable_smartscreen", False)
        disable_defender = options.get("disable_defender", False)
        disable_uac = options.get("disable_uac", False)
        disable_tips = options.get("disable_tips", True)

        dark_mode = options.get("dark_mode", True)
        taskbar_left = options.get("taskbar_left", True)
        disable_widgets = options.get("disable_widgets", True)
        disable_chat = options.get("disable_chat", True)
        classic_context_menu = options.get("classic_context_menu", True)
        show_file_extensions = options.get("show_file_extensions", True)

        enable_ultimate_perf = options.get("enable_ultimate_perf", True)
        gamer_tweaks = options.get("gamer_tweaks", True)
        disable_vbs = options.get("disable_vbs", False)
        disable_driver_updates = options.get("disable_driver_updates", True)
        remove_bloatware = options.get("remove_bloatware", True)
        install_network_driver = bool(options.get("install_network_driver", False))
        install_video_driver = bool(options.get("install_video_driver", False))

        winget_apps = list(options.get("winget_apps", []))

        root = ET.Element("unattend", {"xmlns": "urn:schemas-microsoft-com:unattend"})

        # =============================================================
        # PASS 1: windowsPE
        # =============================================================
        settings_pe = ET.SubElement(root, "settings", {"pass": "windowsPE"})

        comp_intl = ET.SubElement(settings_pe, "component", {
            "name": "Microsoft-Windows-International-Core-WinPE",
            "processorArchitecture": arch,
            "publicKeyToken": "31bf3856ad364e35",
            "language": "neutral",
            "versionScope": "nonSxS",
            "xmlns:wcm": "http://schemas.microsoft.com/WMIConfig/2002/State",
            "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
        })
        ET.SubElement(comp_intl, "InputLocale").text = "0416:00010416"
        ET.SubElement(comp_intl, "SystemLocale").text = "pt-BR"
        ET.SubElement(comp_intl, "UILanguage").text = "pt-BR"
        ET.SubElement(comp_intl, "UserLocale").text = "pt-BR"

        comp_setup = ET.SubElement(settings_pe, "component", {
            "name": "Microsoft-Windows-Setup",
            "processorArchitecture": arch,
            "publicKeyToken": "31bf3856ad364e35",
            "language": "neutral",
            "versionScope": "nonSxS",
            "xmlns:wcm": "http://schemas.microsoft.com/WMIConfig/2002/State",
            "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
        })

        user_data = ET.SubElement(comp_setup, "UserData")
        ET.SubElement(user_data, "AcceptEula").text = "true"

        pe_cmds = []
        if bypass_requirements and win_version == "11":
            pe_cmds.extend([
                'reg add "HKLM\\SYSTEM\\Setup\\LabConfig" /v BypassTPMCheck /t REG_DWORD /d 1 /f',
                'reg add "HKLM\\SYSTEM\\Setup\\LabConfig" /v BypassSecureBootCheck /t REG_DWORD /d 1 /f',
                'reg add "HKLM\\SYSTEM\\Setup\\LabConfig" /v BypassRAMCheck /t REG_DWORD /d 1 /f',
                'reg add "HKLM\\SYSTEM\\Setup\\LabConfig" /v BypassCPUCheck /t REG_DWORD /d 1 /f',
                'reg add "HKLM\\SYSTEM\\Setup\\LabConfig" /v BypassStorageCheck /t REG_DWORD /d 1 /f',
            ])

        if prevent_bitlocker:
            pe_cmds.append('reg add "HKLM\\SYSTEM\\CurrentControlSet\\Control\\BitLocker" /v PreventDeviceEncryption /t REG_DWORD /d 1 /f')

        if pe_cmds:
            run_sync_pe = ET.SubElement(comp_setup, "RunSynchronous")
            for idx, cmd in enumerate(pe_cmds, start=1):
                sync_cmd = ET.SubElement(run_sync_pe, "RunSynchronousCommand", {"wcm:action": "add"})
                ET.SubElement(sync_cmd, "Order").text = str(idx)
                ET.SubElement(sync_cmd, "Path").text = f"cmd.exe /c {cmd}"
                ET.SubElement(sync_cmd, "Description").text = f"WinPE Setup Configuration {idx}"

        if wipe_disk_0:
            disk_config = ET.SubElement(comp_setup, "DiskConfiguration")
            disk = ET.SubElement(disk_config, "Disk", {"wcm:action": "add"})
            ET.SubElement(disk, "DiskID").text = "0"
            ET.SubElement(disk, "WillWipeDisk").text = "true"
            create_parts = ET.SubElement(disk, "CreatePartitions")
            modify_parts = ET.SubElement(disk, "ModifyPartitions")

            cp1 = ET.SubElement(create_parts, "CreatePartition", {"wcm:action": "add"})
            ET.SubElement(cp1, "Order").text = "1"
            ET.SubElement(cp1, "Size").text = "300"
            ET.SubElement(cp1, "Type").text = "EFI"

            mp1 = ET.SubElement(modify_parts, "ModifyPartition", {"wcm:action": "add"})
            ET.SubElement(mp1, "Order").text = "1"
            ET.SubElement(mp1, "PartitionID").text = "1"
            ET.SubElement(mp1, "Format").text = "FAT32"
            ET.SubElement(mp1, "Label").text = "System"

            cp2 = ET.SubElement(create_parts, "CreatePartition", {"wcm:action": "add"})
            ET.SubElement(cp2, "Order").text = "2"
            ET.SubElement(cp2, "Size").text = "16"
            ET.SubElement(cp2, "Type").text = "MSR"

            cp3 = ET.SubElement(create_parts, "CreatePartition", {"wcm:action": "add"})
            ET.SubElement(cp3, "Order").text = "3"
            ET.SubElement(cp3, "Extend").text = "true"
            ET.SubElement(cp3, "Type").text = "Primary"

            mp3 = ET.SubElement(modify_parts, "ModifyPartition", {"wcm:action": "add"})
            ET.SubElement(mp3, "Order").text = "2"
            ET.SubElement(mp3, "PartitionID").text = "3"
            ET.SubElement(mp3, "Format").text = "NTFS"
            ET.SubElement(mp3, "Label").text = "Windows"
            ET.SubElement(mp3, "Letter").text = "C"

            image_install = ET.SubElement(comp_setup, "ImageInstall")
            os_image = ET.SubElement(image_install, "OSImage")
            install_to = ET.SubElement(os_image, "InstallTo")
            ET.SubElement(install_to, "DiskID").text = "0"
            ET.SubElement(install_to, "PartitionID").text = "3"

        # =============================================================
        # PASS 2: specialize
        # =============================================================
        settings_spec = ET.SubElement(root, "settings", {"pass": "specialize"})
        comp_shell_spec = ET.SubElement(settings_spec, "component", {
            "name": "Microsoft-Windows-Shell-Setup",
            "processorArchitecture": arch,
            "publicKeyToken": "31bf3856ad364e35",
            "language": "neutral",
            "versionScope": "nonSxS",
            "xmlns:wcm": "http://schemas.microsoft.com/WMIConfig/2002/State",
            "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
        })
        ET.SubElement(comp_shell_spec, "ComputerName").text = computer_name
        ET.SubElement(comp_shell_spec, "TimeZone").text = "E. South America Standard Time"

        run_sync_spec = ET.SubElement(comp_shell_spec, "RunSynchronous")
        spec_cmds = []

        if bypass_nro:
            spec_cmds.append('reg add "HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\OOBE" /v BypassNRO /t REG_DWORD /d 1 /f')

        if prevent_bitlocker:
            spec_cmds.append('reg add "HKLM\\SYSTEM\\CurrentControlSet\\Control\\BitLocker" /v PreventDeviceEncryption /t REG_DWORD /d 1 /f')

        if disable_telemetry:
            spec_cmds.extend([
                'reg add "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\DataCollection" /v AllowTelemetry /t REG_DWORD /d 0 /f',
                'reg add "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\Windows Search" /v AllowCortana /t REG_DWORD /d 0 /f',
                'reg add "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\Windows Search" /v DisableWebSearch /t REG_DWORD /d 1 /f',
                'reg add "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\Windows Search" /v ConnectedSearchUseWeb /t REG_DWORD /d 0 /f',
                'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\AdvertisingInfo" /v Enabled /t REG_DWORD /d 0 /f',
            ])

        if disable_tips:
            spec_cmds.extend([
                'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager" /v SoftLandingEnabled /t REG_DWORD /d 0 /f',
                'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager" /v SubscribedContent-338388Enabled /t REG_DWORD /d 0 /f',
                'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager" /v SubscribedContent-338389Enabled /t REG_DWORD /d 0 /f',
                'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\ContentDeliveryManager" /v SubscribedContent-353696Enabled /t REG_DWORD /d 0 /f',
            ])

        if disable_smartscreen:
            spec_cmds.append('reg add "HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Explorer" /v SmartScreenEnabled /t REG_SZ /d "Off" /f')

        if disable_defender:
            spec_cmds.extend([
                'reg add "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows Defender" /v DisableAntiSpyware /t REG_DWORD /d 1 /f',
                'reg add "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows Defender\\Real-Time Protection" /v DisableRealtimeMonitoring /t REG_DWORD /d 1 /f',
            ])

        if disable_uac:
            spec_cmds.append('reg add "HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Policies\\System" /v EnableLUA /t REG_DWORD /d 0 /f')

        if disable_driver_updates:
            spec_cmds.append('reg add "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\WindowsUpdate" /v ExcludeWUDriversInQualityUpdate /t REG_DWORD /d 1 /f')

        if dark_mode:
            spec_cmds.extend([
                'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize" /v AppsUseLightTheme /t REG_DWORD /d 0 /f',
                'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize" /v SystemUsesLightTheme /t REG_DWORD /d 0 /f',
            ])

        if win_version == "11":
            if taskbar_left:
                spec_cmds.append('reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced" /v TaskbarAl /t REG_DWORD /d 0 /f')
            if disable_widgets:
                spec_cmds.append('reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced" /v TaskbarDa /t REG_DWORD /d 0 /f')
            if disable_chat:
                spec_cmds.append('reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced" /v TaskbarMn /t REG_DWORD /d 0 /f')
            if classic_context_menu:
                spec_cmds.append('reg add "HKCU\\Software\\Classes\\CLSID\\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}\\InprocServer32" /f /ve')

        if show_file_extensions:
            spec_cmds.extend([
                'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced" /v HideFileExt /t REG_DWORD /d 0 /f',
                'reg add "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced" /v Hidden /t REG_DWORD /d 1 /f',
            ])

        if gamer_tweaks:
            spec_cmds.extend([
                'reg add "HKCU\\System\\GameConfigStore" /v GameDVR_Enabled /t REG_DWORD /d 0 /f',
                'reg add "HKLM\\SOFTWARE\\Policies\\Microsoft\\Windows\\GameDVR" /v AllowGameDVR /t REG_DWORD /d 0 /f',
                'powercfg -h off',
            ])

        if disable_vbs:
            spec_cmds.extend([
                'reg add "HKLM\\SYSTEM\\CurrentControlSet\\Control\\DeviceGuard" /v EnableVirtualizationBasedSecurity /t REG_DWORD /d 0 /f',
                'reg add "HKLM\\SYSTEM\\CurrentControlSet\\Control\\DeviceGuard\\Scenarios\\HypervisorEnforcedCodeIntegrity" /v Enabled /t REG_DWORD /d 0 /f',
            ])

        if enable_ultimate_perf:
            spec_cmds.append('powercfg -duplicatescheme e9a42b02-d5df-448d-aa00-03f14749eb61')

        for idx, cmd in enumerate(spec_cmds, start=1):
            sc = ET.SubElement(run_sync_spec, "RunSynchronousCommand", {"wcm:action": "add"})
            ET.SubElement(sc, "Order").text = str(idx)
            ET.SubElement(sc, "Path").text = f"cmd.exe /c {cmd}"
            ET.SubElement(sc, "Description").text = f"Specialize Optimization {idx}"

        # Driver packages are copied from sources\\$OEM$\\$1 to C:\\CCBDrivers during Setup.
        # Stage them in auditSystem so Plug and Play can match the installed hardware.
        driver_paths = []
        if install_network_driver:
            driver_paths.append(("1", r"C:\CCBDrivers\CommandCenterBoost\Network"))
        if install_video_driver:
            driver_paths.append((str(len(driver_paths) + 1), r"C:\CCBDrivers\CommandCenterBoost\Video"))
        if driver_paths:
            settings_audit = ET.SubElement(root, "settings", {"pass": "auditSystem"})
            comp_drivers = ET.SubElement(settings_audit, "component", {
                "name": "Microsoft-Windows-PnpCustomizationsNonWinPE",
                "processorArchitecture": arch,
                "publicKeyToken": "31bf3856ad364e35",
                "language": "neutral",
                "versionScope": "nonSxS",
                "xmlns:wcm": "http://schemas.microsoft.com/WMIConfig/2002/State",
                "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
            })
            driver_paths_element = ET.SubElement(comp_drivers, "DriverPaths")
            for key, path in driver_paths:
                entry = ET.SubElement(driver_paths_element, "PathAndCredentials", {
                    "wcm:action": "add",
                    "wcm:keyValue": key,
                })
                ET.SubElement(entry, "Path").text = path

        # =============================================================
        # PASS 3: oobeSystem
        # =============================================================
        settings_oobe = ET.SubElement(root, "settings", {"pass": "oobeSystem"})
        comp_shell_oobe = ET.SubElement(settings_oobe, "component", {
            "name": "Microsoft-Windows-Shell-Setup",
            "processorArchitecture": arch,
            "publicKeyToken": "31bf3856ad364e35",
            "language": "neutral",
            "versionScope": "nonSxS",
            "xmlns:wcm": "http://schemas.microsoft.com/WMIConfig/2002/State",
            "xmlns:xsi": "http://www.w3.org/2001/XMLSchema-instance",
        })

        oobe = ET.SubElement(comp_shell_oobe, "OOBE")
        ET.SubElement(oobe, "HideEULAPage").text = "true"
        ET.SubElement(oobe, "HideLocalAccountScreen").text = "true"
        ET.SubElement(oobe, "HideOEMRegistrationScreens").text = "true"
        ET.SubElement(oobe, "HideOnlineAccountScreens").text = "true"
        ET.SubElement(oobe, "HideWirelessSetupInOOBE").text = "true"
        ET.SubElement(oobe, "ProtectYourPC").text = "3"

        user_accounts = ET.SubElement(comp_shell_oobe, "UserAccounts")
        local_accounts = ET.SubElement(user_accounts, "LocalAccounts")
        local_acc = ET.SubElement(local_accounts, "LocalAccount", {"wcm:action": "add"})
        ET.SubElement(local_acc, "Name").text = username
        ET.SubElement(local_acc, "DisplayName").text = username
        ET.SubElement(local_acc, "Group").text = "Administrators"
        ET.SubElement(local_acc, "Description").text = "Conta de Administrador Local"

        pwd_elem = ET.SubElement(local_acc, "Password")
        ET.SubElement(pwd_elem, "Value").text = password
        ET.SubElement(pwd_elem, "PlainText").text = "true"

        first_logon = ET.SubElement(comp_shell_oobe, "FirstLogonCommands")
        fl_order = 1

        # PnPUtil is a second, matching-device pass after the desktop profile is created.
        for enabled, label, folder in (
            (install_network_driver, "Instalar drivers de rede e Wi-Fi", "Network"),
            (install_video_driver, "Instalar drivers de vídeo AMD/NVIDIA", "Video"),
        ):
            if not enabled:
                continue
            driver_cmd = (
                'cmd.exe /c pnputil.exe /add-driver '
                f'"%SystemDrive%\\CCBDrivers\\CommandCenterBoost\\{folder}\\*.inf" '
                '/subdirs /install'
            )
            driver_command = ET.SubElement(first_logon, "SynchronousCommand", {"wcm:action": "add"})
            ET.SubElement(driver_command, "Order").text = str(fl_order)
            ET.SubElement(driver_command, "CommandLine").text = driver_cmd
            ET.SubElement(driver_command, "Description").text = label
            fl_order += 1

        if remove_bloatware:
            ps_debloat = (
                "powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "
                "\"Get-AppxPackage -AllUsers *BingNews* | Remove-AppxPackage; "
                "Get-AppxPackage -AllUsers *Clipchamp* | Remove-AppxPackage; "
                "Get-AppxPackage -AllUsers *Spotify* | Remove-AppxPackage; "
                "Get-AppxPackage -AllUsers *XboxGamingOverlay* | Remove-AppxPackage; "
                "Get-AppxPackage -AllUsers *Solitaire* | Remove-AppxPackage; "
                "Get-AppxPackage -AllUsers *Cortana* | Remove-AppxPackage; "
                "Get-AppxPackage -AllUsers *Todos* | Remove-AppxPackage\""
            )
            cmd_fl = ET.SubElement(first_logon, "SynchronousCommand", {"wcm:action": "add"})
            ET.SubElement(cmd_fl, "Order").text = str(fl_order)
            ET.SubElement(cmd_fl, "CommandLine").text = ps_debloat
            ET.SubElement(cmd_fl, "Description").text = "Debloat Windows Apps"
            fl_order += 1

        for app_id in winget_apps:
            clean_id = str(app_id).strip()
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,119}", clean_id):
                continue
            winget_cmd = (
                f"cmd.exe /c winget install --id {clean_id} --silent "
                "--accept-package-agreements --accept-source-agreements"
            )
            cmd_winget = ET.SubElement(first_logon, "SynchronousCommand", {"wcm:action": "add"})
            ET.SubElement(cmd_winget, "Order").text = str(fl_order)
            ET.SubElement(cmd_winget, "CommandLine").text = winget_cmd
            ET.SubElement(cmd_winget, "Description").text = f"Install {clean_id}"
            fl_order += 1

        raw_xml = ET.tostring(root, encoding="utf-8")
        parsed = minidom.parseString(raw_xml)
        return parsed.toprettyxml(indent="  ", encoding="utf-8").decode("utf-8")

    def save_to_file(self, file_path: str, options: Dict[str, Any]) -> str:
        content = self.generate(options)
        destination = os.path.abspath(os.fspath(file_path))
        parent = os.path.dirname(destination) or os.curdir
        descriptor, temporary_path = tempfile.mkstemp(prefix=".autounattend-", suffix=".tmp", dir=parent)
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_path, destination)
            return destination
        finally:
            try:
                if os.path.exists(temporary_path):
                    os.remove(temporary_path)
            except OSError:
                pass
