# SPDX-License-Identifier: GPL-2.0-only
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.append(str(Path(__file__).resolve().parents[1]))

with patch.dict(sys.modules, {name: Mock() for name in (
        'constants', 'diskutil', 'disktools', 'dmvutil', 'netutil', 'product',
        'upgrade', 'util', 'uicontroller', 'xcp', 'tui', 'tui.progress', 'snack')}):
    import hwsetup
    import netinterface


class TestInstallerDHCP(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        network = patch.object(netinterface, 'NETWORK_DIR', str(self.root))
        network.start()
        self.addCleanup(network.stop)
        hwsetup.netutil.scanConfiguration.side_effect = lambda: {
            'eth0': SimpleNamespace(hwaddr='00:11:22:33:44:55'),
            'eth1': SimpleNamespace(hwaddr='00:11:22:33:44:66'),
        }

    def read_config(self, name):
        config = netinterface.CaseConfigParser()
        with (self.root / (name + '.network')).open() as stream:
            config.read_file(stream)
        return config

    def test_bootstrap_all_except_ibft(self):
        hwsetup.diskutil.ibft_nic_macs.return_value = {'00:11:22:33:44:66'}
        for value in ('mac', 'duid'):
            with self.subTest(value=value):
                args = {'--dhcp_client_id': value}
                hwsetup.bring_up_network(None, 'all', 'dhcp',
                                         dhcp_client_id=hwsetup.parse_dhcp_client_id(args))
                self.assertEqual(self.read_config('eth0')['DHCPv4']['ClientIdentifier'], value)
                self.assertFalse((self.root / 'eth1.network').exists())

    def test_default_and_static(self):
        hwsetup.configureNetworking(None, 'eth0', 'dhcp',
                                    dhcp_client_id=hwsetup.parse_dhcp_client_id({}))
        default = self.read_config('eth0')
        self.assertEqual(default['Network']['DHCP'], 'yes')
        self.assertNotIn('DHCPv4', default)
        hwsetup.configureNetworking(None, 'eth0',
                                    'static:ip=192.0.2.2;netmask=255.255.255.0;gateway=192.0.2.1',
                                    dhcp_client_id='mac')
        self.assertNotIn('DHCPv4', self.read_config('eth0'))

    def test_vlan_appended_to_network(self):
        hwsetup.configureNetworking(None, 'eth0', 'dhcp', dhcp_client_id='mac')
        hwsetup.configureNetworking(None, 'eth0', 'dhcp:vlan=100', dhcp_client_id='mac')
        self.assertEqual(self.read_config('eth0')['Network']['VLAN'], 'eth0.100')
        self.assertEqual(self.read_config('eth0.100')['DHCPv4']['ClientIdentifier'], 'mac')

    def test_invalid_client_id(self):
        for value in (None, '', 'invalid'):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'dhcp_client_id'):
                hwsetup.parse_dhcp_client_id({'--dhcp_client_id': value})
