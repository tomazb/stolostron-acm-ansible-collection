from __future__ import (absolute_import, division, print_function)
__metaclass__ = type

import os
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

# ---------------------------------------------------------------------------
# Bootstrap the ansible_collections namespace so the module under test can be
# imported with its fully-qualified collection path even when running under
# plain pytest (outside of ansible-test).
# ---------------------------------------------------------------------------
_REPO_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))))))

for _pkg_name, _parent_attr, _path in [
    ('ansible_collections', None, None),
    ('ansible_collections.stolostron', 'stolostron', None),
    ('ansible_collections.stolostron.core', 'core', _REPO_ROOT),
]:
    if _pkg_name not in sys.modules:
        _mod = types.ModuleType(_pkg_name)
        _mod.__path__ = [_path] if _path else []
        _mod.__package__ = _pkg_name
        sys.modules[_pkg_name] = _mod
    if _parent_attr is not None:
        setattr(sys.modules['.'.join(_pkg_name.split('.')[:-1])],
                _parent_attr, sys.modules[_pkg_name])

from ansible_collections.stolostron.core.plugins.module_utils.addon_utils import (  # noqa: E402
    get_managed_cluster_addon,
    check_managed_cluster_addon_available,
    check_addon_available,
    NotFoundError,
)


class TestGetManagedClusterAddon(unittest.TestCase):

    def test_addon_found(self):
        hub_client = MagicMock()
        expected_addon = MagicMock(name='addon-object')
        hub_client.resources.get.return_value.get.return_value = expected_addon

        result = get_managed_cluster_addon(hub_client, 'cluster1', 'my-addon')

        assert result is expected_addon

    def test_addon_not_found(self):
        hub_client = MagicMock()
        hub_client.resources.get.return_value.get.side_effect = NotFoundError(
            MagicMock(status=404))

        result = get_managed_cluster_addon(hub_client, 'cluster1', 'missing-addon')

        assert result is None

    def test_correct_api_params(self):
        hub_client = MagicMock()

        get_managed_cluster_addon(hub_client, 'my-cluster', 'obs-addon')

        hub_client.resources.get.assert_called_once_with(
            api_version='addon.open-cluster-management.io/v1alpha1',
            kind='ManagedClusterAddOn',
        )
        hub_client.resources.get.return_value.get.assert_called_once_with(
            name='obs-addon',
            namespace='my-cluster',
        )


class TestCheckManagedClusterAddonAvailable(unittest.TestCase):

    @staticmethod
    def _make_condition(ctype, cstatus):
        cond = MagicMock()
        cond.type = ctype
        cond.status = cstatus
        return cond

    def _make_addon(self, has_status=True, conditions=None):
        addon = MagicMock()
        if has_status:
            addon.keys.return_value = ['status']
            addon.status.get.return_value = conditions if conditions is not None else []
        else:
            addon.keys.return_value = []
        return addon

    def test_none_addon(self):
        assert check_managed_cluster_addon_available(None) is False

    def test_no_status(self):
        addon = self._make_addon(has_status=False)
        assert check_managed_cluster_addon_available(addon) is False

    def test_available_true(self):
        cond = self._make_condition('Available', 'True')
        addon = self._make_addon(conditions=[cond])
        assert check_managed_cluster_addon_available(addon) is True

    def test_available_false(self):
        cond = self._make_condition('Available', 'False')
        addon = self._make_addon(conditions=[cond])
        assert check_managed_cluster_addon_available(addon) is False

    def test_no_available_condition(self):
        cond = self._make_condition('Degraded', 'True')
        addon = self._make_addon(conditions=[cond])
        assert check_managed_cluster_addon_available(addon) is False

    def test_empty_conditions(self):
        addon = self._make_addon(conditions=[])
        assert check_managed_cluster_addon_available(addon) is False


class TestCheckAddonAvailable(unittest.TestCase):

    @staticmethod
    def _make_available_addon():
        addon = MagicMock()
        addon.keys.return_value = ['status']
        cond = MagicMock()
        cond.type = 'Available'
        cond.status = 'True'
        addon.status.get.return_value = [cond]
        return addon

    def test_integration(self):
        hub_client = MagicMock()
        hub_client.resources.get.return_value.get.return_value = self._make_available_addon()

        assert check_addon_available(hub_client, 'cluster1', 'my-addon') is True

    def test_not_found(self):
        hub_client = MagicMock()
        hub_client.resources.get.return_value.get.side_effect = NotFoundError(
            MagicMock(status=404))

        assert check_addon_available(hub_client, 'cluster1', 'missing') is False
