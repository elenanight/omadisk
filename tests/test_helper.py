import io
import json

from omadisk.helper import PrivilegedHelper


class TestHelper:
    def test_unknown_action_refused(self, monkeypatch, capsys):
        plan = {"steps": [{"name": "Nope", "action": "rm_rf"}]}
        monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(plan)))
        assert PrivilegedHelper.run() == 1
        report = json.loads(capsys.readouterr().out)
        assert report == {
            "step": "Nope",
            "ok": False,
            "message": "Unknown action rm_rf.",
        }
