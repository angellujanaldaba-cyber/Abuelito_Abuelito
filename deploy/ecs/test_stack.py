import os
import unittest
from unittest.mock import patch
from stack import build


class StackTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, WEB_DIGEST='sha256:'+'a'*64, MIG_DIGEST='sha256:'+'b'*64):
            cls.resources = list(build()['Resources'].values())

    def one(self, kind):
        [resource] = [r for r in self.resources if r['Type'] == 'AWS::'+kind]
        return resource

    def test_storage(self):
        db = self.one('RDS::DBInstance')
        self.assertTrue(db['Properties']['StorageEncrypted'])
        self.assertFalse(db['Properties']['PubliclyAccessible'])
        self.assertEqual(db['DeletionPolicy'], 'Snapshot')
        self.assertFalse(any(r['Type'].startswith('AWS::IAM::') for r in self.resources))

    def test_release(self):
        task = self.one('ECS::TaskDefinition')['Properties']
        self.assertEqual(task['RuntimePlatform']['CpuArchitecture'], 'ARM64')
        items = {x['Name']:x for x in task['ContainerDefinitions']}
        self.assertEqual(items['WEB']['DependsOn'],[dict(ContainerName='MIG', Condition='SUCCESS')])
        self.assertEqual([x['Name'] for x in items['WEB']['Secrets']], ['WEB_PASSWORD'])
        self.assertFalse(items['MIG']['Essential'])
        for key, letter in [('MIG','b'),('WEB','a')]:
            self.assertTrue(items[key]['Image'].endswith('@sha256:'+letter*64))
        self.assertEqual(self.one('ECS::Service')['Properties']['LoadBalancers'][0]['ContainerName'],'WEB')

    def test_https(self):
        listeners = [r['Properties'] for r in self.resources if r['Type'].endswith('::Listener')]
        self.assertTrue(any(x['Protocol']=='HTTPS' and x['Certificates'] for x in listeners))
        self.assertTrue(any(x['DefaultActions'][0]['Type']=='redirect' for x in listeners))
