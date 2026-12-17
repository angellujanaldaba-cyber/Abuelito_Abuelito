import unittest
from unittest.mock import patch, MagicMock
import json
import os
import lifecycle as app


def plan(address, actions):
    return {"resource_changes": [{"address": address, "mode": "managed",
                                  "change": {"actions": actions}}]}


class Tests(unittest.TestCase):
    def test_ecr(self):
        with self.assertRaises(SystemExit):
            app.guard(plan("aws_ecr_repository.app", ["delete"]), True, {app.DATABASE})

    def test_replace(self):
        with self.assertRaises(SystemExit):
            app.guard(plan(app.DATABASE, ["delete","create"]), False, set())

    def test_other(self):
        with self.assertRaises(SystemExit):
            app.guard(plan("aws_vpc.other", ["delete"]), True, {"aws_vpc.other"})

    def test_valid(self):
        app.guard(plan(app.DATABASE, ["delete"]), True, {app.DATABASE})
        app.guard(plan(app.DATABASE, ["create"]), False, set())

    def test_partial(self):
        with self.assertRaises(SystemExit):
            app.guard(plan(app.DATABASE, ["delete"]), True, {app.DATABASE,"aws_instance.app"})

    def test_empty(self):
        with self.assertRaises(SystemExit):
            app.restore({})

    def test_snapshot(self):
        def snap(n):
            return dict(DBSnapshotIdentifier="abuelito-academic-final-"+n, Encrypted=True,
                        Engine="postgres", SnapshotCreateTime=n, Status="available")
        items = {s["DBSnapshotIdentifier"]:s for s in (snap("2"),snap("1"))}
        self.assertEqual(app.restore(items),"abuelito-academic-final-2")
        items["abuelito-academic-final-2"]["Status"]="creating"
        with self.assertRaises(SystemExit):
            app.restore(items)

    @patch.dict(os.environ, CLOUDFLARE_ZONE_ID="a"*32, CLOUDFLARE_API_TOKEN="mock")
    @patch("lifecycle.urlopen")
    def test_other_dns(self, mock):
        stream = MagicMock()
        stream.read.return_value=json.dumps({"success":True,"result":[{"type":"CNAME","name":app.DOMAIN}]})
        mock.return_value.__enter__.return_value=stream
        with self.assertRaises(SystemExit):
            app.dns("1.2.3.4","remove")
        self.assertEqual(mock.call_count,1)
