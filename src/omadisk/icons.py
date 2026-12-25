from omadisk.drives import Drive, Partition


class Icons:
    HDD = "\U000f02ca"  # 󰋊 hard disk
    SSD = "\U000f061a"  # 󰘚 solid state disk
    USB = "\U000f0553"  # 󰕓 usb
    LOCK = "\U000f033e"  # 󰌾 lock
    PARTITION = "\U000f024b"  # 󰉋 folder-ish / partition
    HEALTH_OK = "\U000f05e0"  # 󰗠 check circle
    HEALTH_WARN = "\U000f0026"  # 󰀦 alert
    TEMP = "\U000f050f"  # 󰔏 thermometer
    REFRESH = "\uf021"  #  refresh (Font Awesome, in Nerd Font)
    MENU = "\uf0c9"  #  bars / hamburger (Font Awesome, in Nerd Font)
    DIALOG = "\U000f02ca"  # 󰋊 hard disk, the omadisk mark

    @classmethod
    def for_drive(cls, drive: Drive) -> str:
        if drive.transport == "usb":
            return cls.USB
        return cls.HDD if drive.rotational else cls.SSD

    @classmethod
    def for_partition(cls, part: Partition) -> str:
        if part.fstype == "crypto_LUKS":
            return cls.LOCK
        return cls.PARTITION
