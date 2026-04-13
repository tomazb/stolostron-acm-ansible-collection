from __future__ import (absolute_import, division, print_function)
__metaclass__ = type

import unittest
from unittest.mock import MagicMock, patch

import requests as _real_requests
from kubernetes.dynamic.exceptions import NotFoundError

import ansible_collections.stolostron.core.plugins.modules.cluster_proxy as cp


class _FailJsonException(Exception):
    """Raised by mocked fail_json to halt module execution like real Ansible."""
    pass


def _make_notfound_error(msg="not found"):
    """Build a real NotFoundError with a minimal mock API response."""
    resp = MagicMock()
    resp.status = 404
    resp.reason = msg
    resp.text = msg
    return NotFoundError(resp)


class TestGetMceInstallNamespace(unittest.TestCase):
    def test_found(self):
        hub_client = MagicMock()
        mce_item = MagicMock()
        mce_item.spec.targetNamespace = "multicluster-engine"

        mce_list = MagicMock()
        mce_list.get.return_value = [mce_item]
        mce_list.items = [mce_item]

        mce_api = MagicMock()
        mce_api.get.return_value = mce_list
        hub_client.resources.get.return_value = mce_api

        result = cp.get_mce_install_namespace(hub_client)
        self.assertEqual(result, "multicluster-engine")
        hub_client.resources.get.assert_called_once_with(
            api_version="multicluster.openshift.io/v1",
            kind="MultiClusterEngine",
        )

    def test_not_found(self):
        hub_client = MagicMock()
        mce_list = MagicMock()
        mce_list.get.return_value = []

        mce_api = MagicMock()
        mce_api.get.return_value = mce_list
        hub_client.resources.get.return_value = mce_api

        result = cp.get_mce_install_namespace(hub_client)
        self.assertIsNone(result)


class TestGetOcmInstallNamespace(unittest.TestCase):
    def test_found(self):
        hub_client = MagicMock()
        mch_item = MagicMock()
        mch_item.metadata.namespace = "open-cluster-management"

        mch_list = MagicMock()
        mch_list.get.return_value = [mch_item]
        mch_list.items = [mch_item]

        mch_api = MagicMock()
        mch_api.get.return_value = mch_list
        hub_client.resources.get.return_value = mch_api

        result = cp.get_ocm_install_namespace(hub_client)
        self.assertEqual(result, "open-cluster-management")
        hub_client.resources.get.assert_called_once_with(
            api_version="operator.open-cluster-management.io/v1",
            kind="MultiClusterHub",
        )

    def test_not_found(self):
        hub_client = MagicMock()
        mch_list = MagicMock()
        mch_list.get.return_value = []

        mch_api = MagicMock()
        mch_api.get.return_value = mch_list
        hub_client.resources.get.return_value = mch_api

        result = cp.get_ocm_install_namespace(hub_client)
        self.assertIsNone(result)


class TestGetHubProxyRoute(unittest.TestCase):
    @patch.object(cp, 'get_ocm_install_namespace')
    @patch.object(cp, 'get_mce_install_namespace')
    def test_mce_route_found(self, mock_mce_ns, mock_ocm_ns):
        mock_mce_ns.return_value = "multicluster-engine"

        hub_client = MagicMock()
        route = MagicMock()
        route.spec.host = "proxy.apps.example.com"
        route_api = MagicMock()
        route_api.get.return_value = route
        hub_client.resources.get.return_value = route_api

        result = cp.get_hub_proxy_route(hub_client)
        self.assertEqual(result, "proxy.apps.example.com")
        mock_ocm_ns.assert_not_called()

    @patch.object(cp, 'get_ocm_install_namespace')
    @patch.object(cp, 'get_mce_install_namespace')
    def test_mce_not_found_ocm_found(self, mock_mce_ns, mock_ocm_ns):
        mock_mce_ns.return_value = None
        mock_ocm_ns.return_value = "open-cluster-management"

        hub_client = MagicMock()
        route = MagicMock()
        route.spec.host = "proxy-ocm.apps.example.com"
        route_api = MagicMock()
        route_api.get.return_value = route
        hub_client.resources.get.return_value = route_api

        result = cp.get_hub_proxy_route(hub_client)
        self.assertEqual(result, "proxy-ocm.apps.example.com")

    @patch.object(cp, 'get_ocm_install_namespace')
    @patch.object(cp, 'get_mce_install_namespace')
    def test_neither_found(self, mock_mce_ns, mock_ocm_ns):
        mock_mce_ns.return_value = None
        mock_ocm_ns.return_value = None

        hub_client = MagicMock()
        result = cp.get_hub_proxy_route(hub_client)
        self.assertIsNone(result)

    @patch.object(cp, 'get_ocm_install_namespace')
    @patch.object(cp, 'get_mce_install_namespace')
    def test_mce_route_not_found_fallback_ocm(self, mock_mce_ns, mock_ocm_ns):
        """MCE namespace exists but route raises NotFoundError; falls back to OCM."""
        mock_mce_ns.return_value = "multicluster-engine"
        mock_ocm_ns.return_value = "open-cluster-management"

        hub_client = MagicMock()

        mce_route_api = MagicMock()
        mce_route_api.get.side_effect = _make_notfound_error()

        ocm_route = MagicMock()
        ocm_route.spec.host = "proxy-ocm.apps.example.com"
        ocm_route_api = MagicMock()
        ocm_route_api.get.return_value = ocm_route

        hub_client.resources.get.side_effect = [mce_route_api, ocm_route_api]

        result = cp.get_hub_proxy_route(hub_client)
        self.assertEqual(result, "proxy-ocm.apps.example.com")


class TestWaitForProxyRouteAvailable(unittest.TestCase):
    @patch.object(cp, 'requests')
    @patch.object(cp, 'urllib3')
    def test_success(self, mock_urllib3, mock_requests):
        mock_retry_instance = MagicMock()
        mock_urllib3.util.retry.Retry.return_value = mock_retry_instance

        mock_session = MagicMock()
        mock_requests.Session.return_value = mock_session
        mock_requests.adapters.HTTPAdapter.return_value = MagicMock()

        result = cp.wait_for_proxy_route_available("https://proxy.example.com/healthz", timeout=60)
        self.assertTrue(result)
        mock_session.get.assert_called_once_with("https://proxy.example.com/healthz", verify=False)

    @patch.object(cp, 'requests')
    @patch.object(cp, 'urllib3')
    def test_retry_exhausted(self, mock_urllib3, mock_requests):
        mock_retry_instance = MagicMock()
        mock_urllib3.util.retry.Retry.return_value = mock_retry_instance

        mock_session = MagicMock()
        mock_requests.Session.return_value = mock_session
        mock_requests.adapters.HTTPAdapter.return_value = MagicMock()

        # Point the mock's exception class at the real one so the except
        # clause can catch it.
        mock_requests.exceptions.RetryError = _real_requests.exceptions.RetryError
        mock_session.get.side_effect = _real_requests.exceptions.RetryError("max retries exceeded")

        result = cp.wait_for_proxy_route_available("https://proxy.example.com/healthz", timeout=60)
        self.assertFalse(result)


class TestExecuteModule(unittest.TestCase):
    def _make_module(self, params=None):
        module = MagicMock()
        module.params = params or {
            'hub_kubeconfig': '/path/to/kubeconfig',
            'managed_cluster': 'test-cluster',
            'wait': False,
            'timeout': 60,
        }
        # Make fail_json halt execution like real Ansible does.
        module.fail_json.side_effect = _FailJsonException
        return module

    def test_missing_kubernetes(self):
        module = self._make_module()
        saved = cp.IMP_ERR.copy()
        try:
            cp.IMP_ERR['k8s'] = {'error': 'traceback', 'exception': ImportError('no k8s')}
            with self.assertRaises(_FailJsonException):
                cp.execute_module(module)
            module.fail_json.assert_called_once()
            _, kwargs = module.fail_json.call_args
            self.assertIn('kubernetes', kwargs['msg'])
        finally:
            cp.IMP_ERR.clear()
            cp.IMP_ERR.update(saved)

    @patch('kubernetes.config.load_kube_config')
    def test_missing_requests(self, mock_load):
        module = self._make_module()
        saved = cp.IMP_ERR.copy()
        try:
            cp.IMP_ERR['requests'] = {'error': 'traceback', 'exception': ImportError('no requests')}
            with self.assertRaises(_FailJsonException):
                cp.execute_module(module)
            module.fail_json.assert_called_once()
            _, kwargs = module.fail_json.call_args
            self.assertIn('requests', kwargs['msg'])
        finally:
            cp.IMP_ERR.clear()
            cp.IMP_ERR.update(saved)

    @patch('kubernetes.config.load_kube_config')
    def test_missing_urllib3(self, mock_load):
        module = self._make_module()
        saved = cp.IMP_ERR.copy()
        try:
            cp.IMP_ERR['urllib3'] = {'error': 'traceback', 'exception': ImportError('no urllib3')}
            with self.assertRaises(_FailJsonException):
                cp.execute_module(module)
            module.fail_json.assert_called_once()
            _, kwargs = module.fail_json.call_args
            self.assertIn('urllib3', kwargs['msg'])
        finally:
            cp.IMP_ERR.clear()
            cp.IMP_ERR.update(saved)

    @patch.object(cp, 'get_managed_cluster', return_value=None)
    @patch('kubernetes.dynamic.DynamicClient')
    @patch('kubernetes.client.api_client.ApiClient')
    @patch('kubernetes.config.load_kube_config')
    def test_cluster_not_found(self, mock_load, mock_api, mock_dyn, mock_get_mc):
        module = self._make_module()
        with self.assertRaises(_FailJsonException):
            cp.execute_module(module)
        module.fail_json.assert_called_once()
        _, kwargs = module.fail_json.call_args
        self.assertIn('test-cluster', kwargs['msg'])
        self.assertIn('not found', kwargs['msg'])

    @patch.object(cp, 'wait_for_proxy_route_available', return_value=True)
    @patch.object(cp, 'get_hub_proxy_route', return_value='proxy.apps.example.com')
    @patch.object(cp, 'check_addon_available', return_value=True)
    @patch.object(cp, 'get_managed_cluster')
    @patch('kubernetes.dynamic.DynamicClient')
    @patch('kubernetes.client.api_client.ApiClient')
    @patch('kubernetes.config.load_kube_config')
    def test_success(self, mock_load, mock_api, mock_dyn,
                     mock_get_mc, mock_addon, mock_route, mock_wait):
        mock_get_mc.return_value = MagicMock()
        module = self._make_module(params={
            'hub_kubeconfig': '/path/to/kubeconfig',
            'managed_cluster': 'my-cluster',
            'wait': True,
            'timeout': 60,
        })
        cp.execute_module(module)
        module.exit_json.assert_called_once()
        args, kwargs = module.exit_json.call_args
        self.assertEqual(kwargs['cluster_url'], 'https://proxy.apps.example.com/my-cluster')
        self.assertIn('cluster proxy is ready', kwargs['msg'])


if __name__ == '__main__':
    unittest.main()
