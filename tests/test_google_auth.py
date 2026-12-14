from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from google.oauth2.credentials import Credentials

from foundry_crew.google_auth import SCOPE, cached_token, main, save
from foundry_crew.settings import google_access_token


class GoogleAuthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("foundry_crew.google_auth.google_directory",
                                return_value=self.directory))
        self.output = StringIO()
        self.enterContext(redirect_stderr(self.output))
        self.enterContext(redirect_stdout(self.output))
        self.creds = Credentials("fake-access", refresh_token="fake-refresh",
                                 expiry=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=1),
                                 client_id="test", client_secret="dummy", scopes=[SCOPE])

    @patch("foundry_crew.google_auth.InstalledAppFlow.run_local_server")
    def test_login_and_reuse(self, login) -> None:
        config = {"installed": {"client_id": "test", "client_secret": "dummy",
                                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                                "token_uri": "https://oauth2.googleapis.com/token"}}
        (self.directory / "client.json").write_text(json.dumps(config))
        login.return_value = self.creds
        self.assertEqual(main(), 0)
        self.assertEqual(login.call_args.kwargs["host"], "127.0.0.1")
        self.assertEqual(cached_token(self.directory), "fake-access")
        self.assertNotIn("fake-", self.output.getvalue())

    @patch("foundry_crew.google_auth.InstalledAppFlow.run_local_server")
    def test_missing_or_web_client(self, login) -> None:
        self.assertEqual(main(), 1)
        (self.directory / "client.json").write_text('{"web": {}}')
        self.assertEqual(main(), 1)
        login.assert_not_called()

    @patch.object(Credentials, "refresh", autospec=True)
    def test_refresh_and_persist(self, refresh) -> None:
        save(self.directory, self.creds)
        path = self.directory / "token.json"
        data = json.loads(path.read_text())
        data["expiry"] = "2000-01-01T00:00:00Z"
        path.write_text(json.dumps(data))

        def renew(creds: Credentials, request: object) -> None:
            creds.token = "renewed"
            creds.expiry = None

        refresh.side_effect = renew
        self.assertEqual(cached_token(self.directory), "renewed")
        self.assertEqual(json.loads(path.read_text())["token"], "renewed")

    def test_missing_cache(self) -> None:
        with self.assertRaisesRegex(ValueError, "google-login"):
            cached_token(self.directory)

    @patch.dict("os.environ", {"GOOGLE_ACCESS_TOKEN": "manual"})
    def test_override(self) -> None:
        self.assertEqual(google_access_token(), "manual")
