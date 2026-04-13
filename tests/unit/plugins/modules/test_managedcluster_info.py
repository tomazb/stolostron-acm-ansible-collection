from __future__ import (absolute_import, division, print_function)
__metaclass__ = type

import unittest
from unittest.mock import MagicMock, patch

import ansible_collections.stolostron.core.plugins.modules.managedcluster_info as mc_info


class TestParseLabels(unittest.TestCase):
    def test_empty_labels(self):
        result = mc_info.parse_labels([])
        assert result == {}

    def test_single_label(self):
        result = mc_info.parse_labels([("key", "val")])
        assert result == {"key": "val"}

    def test_multiple_labels(self):
        result = mc_info.parse_labels([
            ("env", "prod"),
            ("region", "us-east"),
            ("tier", "frontend"),
        ])
        assert result == {
            "env": "prod",
            "region": "us-east",
            "tier": "frontend",
        }


class TestParseClusterClaims(unittest.TestCase):
    def test_empty_claims(self):
        result = mc_info.parse_cluster_claims([])
        assert result == {}

    def test_single_claim(self):
        result = mc_info.parse_cluster_claims([{"name": "k", "value": "v"}])
        assert result == {"k": "v"}

    def test_multiple_claims(self):
        result = mc_info.parse_cluster_claims([
            {"name": "id.k8s.io", "value": "cluster1"},
            {"name": "platform.open-cluster-management.io", "value": "AWS"},
            {"name": "kubeversion.open-cluster-management.io", "value": "v1.28.0"},
        ])
        assert result == {
            "id.k8s.io": "cluster1",
            "platform.open-cluster-management.io": "AWS",
            "kubeversion.open-cluster-management.io": "v1.28.0",
        }


class TestParseConditions(unittest.TestCase):
    def test_empty_conditions(self):
        result = mc_info.parse_conditions([])
        assert result == []

    def test_single_condition(self):
        result = mc_info.parse_conditions([
            {"type": "ManagedClusterConditionAvailable",
             "reason": "ManagedClusterAvailable",
             "message": "ok",
             "status": "True"},
        ])
        assert len(result) == 1
        assert result[0] == {
            "type": "ManagedClusterConditionAvailable",
            "reason": "ManagedClusterAvailable",
            "message": "ok",
            "status": "True",
        }

    def test_multiple_conditions(self):
        conditions = [
            {"type": "Available", "reason": "Connected",
             "message": "cluster is available", "status": "True"},
            {"type": "Joined", "reason": "ClusterJoined",
             "message": "cluster joined", "status": "True"},
            {"type": "Degraded", "reason": "NotDegraded",
             "message": "", "status": "False"},
        ]
        result = mc_info.parse_conditions(conditions)
        assert len(result) == 3
        assert result[0]["type"] == "Available"
        assert result[1]["type"] == "Joined"
        assert result[2]["status"] == "False"


def _make_mock_cluster(name, labels, claims, conditions, kube_version):
    """Helper to build a mock ManagedCluster object."""
    cluster = MagicMock()
    cluster.metadata.name = name
    cluster.metadata.labels = labels
    cluster.status.clusterClaims = claims
    cluster.status.conditions = conditions
    cluster.status.version.kubernetes = kube_version
    return cluster


class TestExecuteModule(unittest.TestCase):
    def _make_module(self, hub_kubeconfig="/path/to/kubeconfig", cluster=None):
        module = MagicMock()
        module.params = {
            "hub_kubeconfig": hub_kubeconfig,
            "cluster": cluster,
        }
        return module

    def test_missing_kubernetes(self):
        module = self._make_module()
        module.fail_json.side_effect = SystemExit(1)
        imp_err = {"k8s": {"error": "traceback text",
                           "exception": ImportError("No module named 'kubernetes'")}}
        with patch.dict(mc_info.IMP_ERR, imp_err, clear=True):
            with self.assertRaises(SystemExit):
                mc_info.execute_module(module)
        module.fail_json.assert_called_once()

    @patch("ansible_collections.stolostron.core.plugins.modules.managedcluster_info.kubernetes")
    def test_all_clusters(self, mock_k8s):
        module = self._make_module()

        cluster1 = _make_mock_cluster(
            name="cluster1",
            labels=[("env", "prod")],
            claims=[{"name": "id.k8s.io", "value": "cluster1"}],
            conditions=[{"type": "Available", "reason": "Connected",
                         "message": "ok", "status": "True"}],
            kube_version="v1.28.0",
        )
        cluster2 = _make_mock_cluster(
            name="cluster2",
            labels=[("env", "staging"), ("region", "eu")],
            claims=[{"name": "id.k8s.io", "value": "cluster2"}],
            conditions=[{"type": "Available", "reason": "Connected",
                         "message": "ok", "status": "True"}],
            kube_version="v1.27.5",
        )

        mock_client = MagicMock()
        mock_k8s.dynamic.DynamicClient.return_value = mock_client
        mock_mc_api = MagicMock()
        mock_client.resources.get.return_value = mock_mc_api
        mock_mc_api.get.return_value.items = [cluster1, cluster2]

        with patch.dict(mc_info.IMP_ERR, {}, clear=True):
            mc_info.execute_module(module)

        module.exit_json.assert_called_once()
        call_kwargs = module.exit_json.call_args[1]
        assert call_kwargs["changed"] is False
        assert len(call_kwargs["results"]) == 2
        assert call_kwargs["results"][0]["name"] == "cluster1"
        assert call_kwargs["results"][0]["version"] == "v1.28.0"
        assert call_kwargs["results"][0]["labels"] == {"env": "prod"}
        assert call_kwargs["results"][1]["name"] == "cluster2"
        assert call_kwargs["results"][1]["labels"] == {"env": "staging", "region": "eu"}

    @patch("ansible_collections.stolostron.core.plugins.modules.managedcluster_info.kubernetes")
    def test_specific_cluster(self, mock_k8s):
        module = self._make_module(cluster="my-cluster")

        cluster = _make_mock_cluster(
            name="my-cluster",
            labels=[("env", "dev")],
            claims=[{"name": "id.k8s.io", "value": "my-cluster"}],
            conditions=[{"type": "Available", "reason": "Connected",
                         "message": "ok", "status": "True"}],
            kube_version="v1.29.0",
        )

        mock_client = MagicMock()
        mock_k8s.dynamic.DynamicClient.return_value = mock_client
        mock_mc_api = MagicMock()
        mock_client.resources.get.return_value = mock_mc_api
        mock_mc_api.get.return_value.items = [cluster]

        with patch.dict(mc_info.IMP_ERR, {}, clear=True):
            mc_info.execute_module(module)

        mock_mc_api.get.assert_called_once_with(label_selector="name=my-cluster")
        module.exit_json.assert_called_once()
        call_kwargs = module.exit_json.call_args[1]
        assert len(call_kwargs["results"]) == 1
        assert call_kwargs["results"][0]["name"] == "my-cluster"

    @patch("ansible_collections.stolostron.core.plugins.modules.managedcluster_info.kubernetes")
    def test_no_clusters(self, mock_k8s):
        module = self._make_module()

        mock_client = MagicMock()
        mock_k8s.dynamic.DynamicClient.return_value = mock_client
        mock_mc_api = MagicMock()
        mock_client.resources.get.return_value = mock_mc_api
        mock_mc_api.get.return_value.items = []

        with patch.dict(mc_info.IMP_ERR, {}, clear=True):
            mc_info.execute_module(module)

        module.exit_json.assert_called_once()
        call_kwargs = module.exit_json.call_args[1]
        assert call_kwargs["changed"] is False
        assert call_kwargs["results"] == []
