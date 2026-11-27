"""Legacy native window for the Windows bootable USB tool."""


def run():
    import customtkinter as ctk
    from ui.views.boot_usb_view import BootUSBView

    ctk.set_appearance_mode("Dark")
    root = ctk.CTk()
    root.title("Otimizador Pro — Criar pendrive do Windows")
    root.geometry("1280x820")
    root.minsize(1024, 700)
    BootUSBView(root).pack(fill="both", expand=True)
    root.mainloop()