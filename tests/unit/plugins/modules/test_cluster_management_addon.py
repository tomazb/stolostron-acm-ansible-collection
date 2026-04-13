from __future__ import (absolute_import, division, print_function)
__metaclass__ = type

import unittest
from unittest.mock import MagicMock, patch

import ansible_collections.stolostron.core.plugins.modules.cluster_management_addon as cma

MODULE_PATH = 'ansible_collections.stolostron.core.plugins.modules.cluster_management_addon'


class TestExecuteModule(unittest.TestCase):
    def _make_module(self, addon_name='cluster-proxy', state='present',
                     wait=False, timeout=60):
        module = MagicMock()
        module.params = {
            'hub_kubeconfig': '/path/to/kubeconfig',
            'addon_name': addon_name,
            'wait': wait,
            'timeout': timeout,
            'state': state,
        }
        return module

    def test_missing_kubernetes(self):
        """fail_json is called when kubernetes is not installed."""
        module = self._make_module()
        # Real AnsibleModule.fail_json raises SystemExit; emulate that so
        # execute_module does not continue past the guard.
        module.fail_json.side_effect = SystemExit(1)
        imp_err = {'k8s': {'error': 'traceback text',
                           'exception': ImportError("No module named 'kubernetes'")}}
        with patch.dict(cma.IMP_ERR, imp_err, clear=True):
            with self.assertRaises(SystemExit):
                cma.execute_module(module)
        module.fail_json.assert_called_once()

    @patch(f'{MODULE_PATH}.kubernetes')
    @patch(f'{MODULE_PATH}.cluster_proxy')
    def test_enable_addon(self, mock_cp_class, mock_k8s):
        """state='present' calls enable_feature and reports changed."""
        module = self._make_module(state='present')
        mock_addon = MagicMock()
        mock_addon.enable_feature.return_value = True
        mock_cp_class.return_value = mock_addon

        with patch.dict(cma.IMP_ERR, {}, clear=True):
            cma.execute_module(module)

        mock_addon.enable_feature.assert_called_once()
        module.exit_json.assert_called_once()
        assert module.exit_json.call_args[1]['changed'] is True

    @patch(f'{MODULE_PATH}.kubernetes')
    @patch(f'{MODULE_PATH}.cluster_proxy')
    def test_disable_addon(self, mock_cp_class, mock_k8s):
        """state='absent' calls disable_feature."""
        module = self._make_module(state='absent')
        mock_addon = MagicMock()
        mock_addon.disable_feature.return_value = True
        mock_cp_class.return_value = mock_addon

        with patch.dict(cma.IMP_ERR, {}, clear=True):
            cma.execute_module(module)

        mock_addon.disable_feature.assert_called_once()
        mock_addon.enable_feature.assert_not_called()
        module.exit_json.assert_called_once()

    @patch(f'{MODULE_PATH}.kubernetes')
    @patch(f'{MODULE_PATH}.cluster_proxy')
    def test_default_timeout(self, mock_cp_class, mock_k8s):
        """timeout=None defaults to 60."""
        module = self._make_module(timeout=None)
        mock_addon = MagicMock()
        mock_addon.enable_feature.return_value = False
        mock_cp_class.return_value = mock_addon

        with patch.dict(cma.IMP_ERR, {}, clear=True):
            cma.execute_module(module)

        # The addon constructor receives timeout=60 when None was supplied.
        call_args = mock_cp_class.call_args
        actual_timeout = call_args[0][5]  # positional: module, client, '', name, wait, timeout
        assert actual_timeout == 60

    @patch(f'{MODULE_PATH}.kubernetes')
    @patch(f'{MODULE_PATH}.cluster_proxy')
    def test_zero_timeout_defaults_to_60(self, mock_cp_class, mock_k8s):
        """timeout=0 also defaults to 60."""
        module = self._make_module(timeout=0)
        mock_addon = MagicMock()
        mock_addon.enable_feature.return_value = False
        mock_cp_class.return_value = mock_addon

        with patch.dict(cma.IMP_ERR, {}, clear=True):
            cma.execute_module(module)

        actual_timeout = mock_cp_class.call_args[0][5]
        assert actual_timeout == 60

    @patch(f'{MODULE_PATH}.kubernetes')
    @patch(f'{MODULE_PATH}.managed_serviceaccount')
    def test_enable_managed_serviceaccount(self, mock_msa_class, mock_k8s):
        """Verify managed-serviceaccount addon is dispatched correctly."""
        module = self._make_module(addon_name='managed-serviceaccount')
        mock_addon = MagicMock()
        mock_addon.enable_feature.return_value = True
        mock_msa_class.return_value = mock_addon

        with patch.dict(cma.IMP_ERR, {}, clear=True):
            cma.execute_module(module)

        mock_msa_class.assert_called_once()
        mock_addon.enable_feature.assert_called_once()

    @patch(f'{MODULE_PATH}.kubernetes')
    @patch(f'{MODULE_PATH}.search_collector')
    def test_enable_search_collector(self, mock_sc_class, mock_k8s):
        """Verify search-collector addon is dispatched correctly."""
        module = self._make_module(addon_name='search-collector')
        mock_addon = MagicMock()
        mock_addon.enable_feature.return_value = True
        mock_sc_class.return_value = mock_addon

        with patch.dict(cma.IMP_ERR, {}, clear=True):
            cma.execute_module(module)

        mock_sc_class.assert_called_once()
        mock_addon.enable_feature.assert_called_once()

    @patch(f'{MODULE_PATH}.kubernetes')
    @patch(f'{MODULE_PATH}.cluster_proxy')
    def test_exit_json_message_present(self, mock_cp_class, mock_k8s):
        """exit_json msg reflects enabled state."""
        module = self._make_module(state='present', addon_name='cluster-proxy')
        mock_addon = MagicMock()
        mock_addon.enable_feature.return_value = True
        mock_cp_class.return_value = mock_addon

        with patch.dict(cma.IMP_ERR, {}, clear=True):
            cma.execute_module(module)

        msg = module.exit_json.call_args[1]['msg']
        assert 'enabled' in msg
        assert 'cluster-proxy' in msg

    @patch(f'{MODULE_PATH}.kubernetes')
    @patch(f'{MODULE_PATH}.cluster_proxy')
    def test_exit_json_message_absent(self, mock_cp_class, mock_k8s):
        """exit_json msg reflects disabled state."""
        module = self._make_module(state='absent', addon_name='cluster-proxy')
        mock_addon = MagicMock()
        mock_addon.disable_feature.return_value = False
        mock_cp_class.return_value = mock_addon

        with patch.dict(cma.IMP_ERR, {}, clear=True):
            cma.execute_module(module)

        msg = module.exit_json.call_args[1]['msg']
        assert 'disabled' in msg


class TestAddonRegistry(unittest.TestCase):
    def test_registry_has_all_choices(self):
        """The addon_registry inside execute_module covers every addon_choices in main()."""
        # addon_choices from main()
        addon_choices = ['cluster-proxy', 'managed-serviceaccount', 'search-collector']
        # addon_registry keys — build a fake module to exercise registry construction
        # We inspect the source directly: the registry dict is inline in execute_module,
        # so we verify by calling execute_module for each addon choice.
        for name in addon_choices:
            with self.subTest(addon=name):
                module = MagicMock()
                module.params = {
                    'hub_kubeconfig': '/path/to/kubeconfig',
                    'addon_name': name,
                    'wait': False,
                    'timeout': 60,
                    'state': 'present',
                }
                with patch(f'{MODULE_PATH}.kubernetes'), \
                     patch(f'{MODULE_PATH}.cluster_proxy') as mock_cp, \
                     patch(f'{MODULE_PATH}.managed_serviceaccount') as mock_msa, \
                     patch(f'{MODULE_PATH}.search_collector') as mock_sc, \
                     patch.dict(cma.IMP_ERR, {}, clear=True):
                    mock_addon = MagicMock()
                    mock_addon.enable_feature.return_value = False
                    mock_cp.return_value = mock_addon
                    mock_msa.return_value = mock_addon
                    mock_sc.return_value = mock_addon
                    # Should not raise KeyError
                    cma.execute_module(module)
                module.exit_json.assert_called_once()
