from omadisk.drives import Drive
from omadisk.names import DriveNames


def drive(model, kind="HDD", transport="sata"):
    return Drive(
        name="sda",
        size="1.8T",
        model=model,
        serial=None,
        transport=transport,
        removable=False,
        rotational=(kind == "HDD"),
    )


class TestDriveNames:
    def test_seagate(self):
        assert DriveNames.friendly(drive("ST2000LM007-1R8174")) == (
            "Seagate HDD · /dev/sda"
        )

    def test_toshiba_and_western_digital(self):
        assert DriveNames.maker("DT01ACA100") == "Toshiba"
        assert DriveNames.maker("WDC WD10EZEX") == "Western Digital"

    def test_crucial_ssd(self):
        assert DriveNames.short(drive("CT1000MX500", kind="SSD")) == "Crucial SSD"

    def test_unknown_model_falls_back(self):
        assert DriveNames.friendly(drive("Mystery 9000")) == ("Mystery 9000 · /dev/sda")
