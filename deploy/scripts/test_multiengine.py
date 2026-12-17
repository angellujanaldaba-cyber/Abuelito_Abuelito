import io
import json
import os
import sys
import unittest
from unittest.mock import patch
import cloudflare_dns as dns


class RoutingTests(unittest.TestCase):
    ecs = "abuelito-ecs-dev-123.us-east-1.elb.amazonaws.com"
    eks = "abuelito-eks-123.us-east-1.elb.amazonaws.com"

    def test_engine_isolation(self):
        for name, valid, invalid in [('ecs', self.ecs, self.eks), ('eks', self.eks, self.ecs)]:
            self.assertEqual(dns.validate_target(valid, name), valid)
            with self.assertRaises(ValueError):
                dns.validate_target(invalid, name)

    def check(self, records, expected=''):
        with patch.dict(os.environ, CLOUDFLARE_ZONE_ID='a'*32, CLOUDFLARE_API_TOKEN='dummy',
                        EXPECTED_ALB=expected), patch.object(sys, 'argv', ['dns','check','--engine','ecs']), \
             patch.object(dns, 'urlopen', return_value=io.StringIO(json.dumps(
                 dict(success=True, result=records)))) as client:
            try:
                dns.main()
            finally:
                self.assertEqual([c.args[0].method for c in client.call_args_list], ['GET'])

    def test_check_does_not_write(self):
        self.check([])
        self.check([dict(type='CNAME', name=dns.NAME, content=self.ecs)], self.ecs)

    def test_existing_dns(self):
        for target in [dict(type='A', content='192.0.2.1'),dict(type='CNAME', content=self.eks),
                       dict(type='CNAME', content=self.ecs, proxied=True)]:
            with self.assertRaises(SystemExit):
                self.check([dict(target, name=dns.NAME)], self.ecs)
        with self.assertRaises(SystemExit):
            self.check([dict(type='CNAME', name=dns.NAME, content=self.ecs)])
