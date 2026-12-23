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
