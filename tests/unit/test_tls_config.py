from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import yaml
from fastapi.testclient import TestClient

from kairos.config import Settings


def _settings(env: str) -> Settings:
    if env == "prod":
        return Settings(
            env="prod",
            api_keys=["prod-planner"],
            admin_api_keys=["prod-admin"],
            approver_api_keys=["prod-approver"],
        )
    return Settings(env="dev")


def test_prod_responses_have_security_headers_and_dev_does_not():
    from kairos.api.main import app

    app.state.system = SimpleNamespace(settings=_settings("prod"))
    with TestClient(app) as client:
        response = client.get("/healthz")
    assert response.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"

    app.state.system = SimpleNamespace(settings=_settings("dev"))
    with TestClient(app) as client:
        response = client.get("/healthz")
    assert "strict-transport-security" not in response.headers
    assert "x-content-type-options" not in response.headers
    assert "referrer-policy" not in response.headers


def test_tls_manifest_contains_redirect_ingress_certificate_and_issuer():
    documents = [
        document
        for document in yaml.safe_load_all(Path("infra/k8s/ingress.yaml").read_text())
        if document
    ]
    by_kind = {document["kind"]: document for document in documents}
    assert {"Ingress", "Certificate", "ClusterIssuer"} <= set(by_kind)

    ingress = by_kind["Ingress"]
    assert ingress["metadata"]["annotations"]["nginx.ingress.kubernetes.io/ssl-redirect"] == "true"
    assert ingress["spec"]["ingressClassName"] == "nginx"
    assert ingress["spec"]["tls"][0]["hosts"] == ["kairos.example.com"]
    assert ingress["spec"]["rules"][0]["host"] == "kairos.example.com"

    certificate = by_kind["Certificate"]
    assert certificate["spec"]["dnsNames"] == ["kairos.example.com"]
    assert certificate["spec"]["issuerRef"] == {"name": "letsencrypt", "kind": "ClusterIssuer"}

    issuer = by_kind["ClusterIssuer"]
    assert issuer["spec"]["acme"]["privateKeySecretRef"]["name"] == "letsencrypt-account-key"
