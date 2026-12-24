from omadisk.operations import JobTimer


def test_format_under_an_hour():
    assert JobTimer.format(0) == "0:00"
    assert JobTimer.format(7) == "0:07"
    assert JobTimer.format(65) == "1:05"


def test_format_over_an_hour():
    assert JobTimer.format(3661) == "1:01:01"


def test_pause_banks_elapsed():
    timer = JobTimer()
    timer.start()
    timer.pause()
    assert timer.elapsed >= 0
    assert not timer.running
    assert timer.stop() == timer.elapsed


class TestBarPercentTime:
    def test_percent_and_elapsed_in_bar(self):
        from PySide6.QtWidgets import QApplication

        from omadisk.operations import OperationsStrip
        QApplication.instance() or QApplication([])
        strip = OperationsStrip()
        strip.show_job("Resizing Games")
        strip.set_progress(42, "Step 2 of 5")
        assert "42%" in strip.bar.format()
        assert "0:00" in strip.bar.format()
        strip.show_job("Checking filesystem")
        strip._tick()
        assert "Working" in strip.bar.format()
        assert "0:00" in strip.bar.format()
