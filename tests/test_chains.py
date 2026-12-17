from omadisk.chains import Chain, ChainRunner, ChainStep


class TestChain:
    def test_plot_numbers_steps(self):
        chain = Chain(
            "Games drive",
            [
                ChainStep("Create partition", "50 GiB on sdc", lambda: (True, "ok")),
                ChainStep("Mount", "at /mnt/games", lambda: (True, "ok")),
            ],
        )
        assert chain.plot() == [
            "1. Create partition — 50 GiB on sdc",
            "2. Mount — at /mnt/games",
        ]

    def test_runner_stops_on_failure(self):
        ran = []
        chain = Chain(
            "Test",
            [
                ChainStep("One", "", lambda: (ran.append(1), (True, "ok"))[1]),
                ChainStep("Two", "", lambda: (False, "nope")),
                ChainStep("Three", "", lambda: (ran.append(3), (True, "ok"))[1]),
            ],
        )
        runner = ChainRunner(chain)
        failures = []
        runner.failed.connect(failures.append)
        runner.run()
        assert ran == [1]
        assert "Later steps did not run" in failures[0]

    def test_runner_completes(self):
        chain = Chain("Test", [ChainStep("One", "", lambda: (True, "ok"))])
        runner = ChainRunner(chain)
        done = []
        runner.finished_ok.connect(done.append)
        runner.run()
        assert done == ["Test complete — 1 steps."]
