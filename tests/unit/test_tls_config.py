from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from fastapi.testclient import TestClient

from kairos.api.main import app


@pytest.mark.parametrize("environment", ["prod", "dev"])
def test_security_headers(monkeypatch, environment):
    settings = SimpleNamespace(env=environment, rate_limit_per_min=100)
    monkeypatch.setattr(app.state, "system", SimpleNamespace(settings=settings), raising=False)
    with TestClient(app) as client:
        for path in ("/healthz", "/missing"):
            response = client.get(path)
            if environment == "prod":
                assert response.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
                assert response.headers["x-content-type-options"] == "nosniff"
                assert response.headers["referrer-policy"] == "no-referrer"
            else:
                assert "strict-transport-security" not in response.headers


def test_tls_manifest():
    path = Path("infra/k8s/ingress.yaml")
    documents = {doc["kind"]: doc for doc in yaml.safe_load_all(path.read_text()) if doc}
    ingress = documents["Ingress"]
    certificate = documents["Certificate"]
    issuer = documents["ClusterIssuer"]
    assert ingress["spec"]["ingressClassName"] == "nginx"
    assert ingress["metadata"]["annotations"]["nginx.ingress.kubernetes.io/ssl-redirect"] == "true"
    assert ingress["spec"]["tls"][0]["hosts"] == ["kairos.example.com"]
    assert ingress["spec"]["tls"][0]["secretName"] == certificate["spec"]["secretName"]
    assert certificate["spec"]["dnsNames"] == ["kairos.example.com"]
    assert certificate["spec"]["issuerRef"]["name"] == issuer["metadata"]["name"]
    assert certificate["spec"]["issuerRef"]["kind"] == "ClusterIssuer"
    assert ingress["spec"]["rules"][0]["http"]["paths"][0]["backend"]["service"]["name"] == "kairos-api"
