"""Names a person would say for drives, from model strings."""

from omadisk.drives import Drive


class DriveNames:
    """Maps model prefixes to makers: ST is Seagate, DT is Toshiba."""

    MAKERS = (
        ("ST", "Seagate"),
        ("Seagate", "Seagate"),
        ("DT", "Toshiba"),
        ("MQ", "Toshiba"),
        ("TOSHIBA", "Toshiba"),
        ("WDC", "Western Digital"),
        ("WD", "Western Digital"),
        ("HGST", "HGST"),
        ("HUA", "HGST"),
        ("HUS", "HGST"),
        ("Samsung", "Samsung"),
        ("MZ", "Samsung"),
        ("SanDisk", "SanDisk"),
        ("KINGSTON", "Kingston"),
        ("Crucial", "Crucial"),
        ("CT", "Crucial"),
        ("PNY", "PNY"),
        ("Lexar", "Lexar"),
        ("Transcend", "Transcend"),
        ("Memorex", "Memorex"),
        ("Ventoy", "Ventoy"),
        ("USB", "USB"),
    )

    @classmethod
    def maker(cls, model: str | None) -> str | None:
        text = (model or "").strip()
        for prefix, maker in cls.MAKERS:
            if text.upper().startswith(prefix.upper()):
                return maker
        return None

    @classmethod
    def friendly(cls, drive: Drive) -> str:
        if drive.name.startswith("nbd"):
            return f"Virtual disk · /dev/{drive.name}"
        maker = cls.maker(drive.model)
        if maker is not None:
            if drive.transport == "usb":
                if maker == "USB":
                    return f"USB drive · /dev/{drive.name}"
                kind = "USB drive"
            elif drive.kind == "SSD":
                kind = "SSD"
            else:
                kind = "HDD"
            return f"{maker} {kind} · /dev/{drive.name}"
        if drive.model:
            return f"{drive.model} · /dev/{drive.name}"
        return f"/dev/{drive.name}"

    @classmethod
    def short(cls, drive: Drive) -> str:
        if drive.name.startswith("nbd"):
            return "Virtual disk"
        maker = cls.maker(drive.model)
        if maker is not None:
            if drive.transport == "usb":
                return f"{maker} USB drive" if maker != "USB" else "USB drive"
            return f"{maker} {drive.kind}"
        return drive.model or drive.name
