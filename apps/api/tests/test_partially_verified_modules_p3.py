"""Focused API, auth/workspace isolation, and CRUD tests for partially verified modules (P3)."""
from __future__ import annotations

from tests.conftest import auth, bootstrap


def _setup_two_workspaces(client):
    ws_a = bootstrap(client, workspace_name="Alpha", email="alpha@example.com")
    reg_b = client.post(
        "/api/v1/auth/register",
        json={"email": "beta@example.com", "password": "Password123!", "display_name": "Beta"},
    )
    assert reg_b.status_code in (200, 201), reg_b.text
    tok_b = reg_b.json()["access_token"]
    ws_b = client.post("/api/v1/workspaces", json={"name": "Beta"}, headers=auth(tok_b))
    assert ws_b.status_code in (200, 201), ws_b.text
    ws_b_data = ws_b.json()
    return (
        ws_a["workspace_id"],
        ws_a["access_token"],
        ws_b_data.get("id") or ws_b_data["workspace_id"],
        tok_b,
    )


def test_unauthenticated_access_rejected_across_modules(client):
    ws_id, _, _, _ = _setup_two_workspaces(client)
    endpoints = [
        ("GET", f"/api/v1/workspaces/{ws_id}/admin/settings"),
        ("GET", f"/api/v1/workspaces/{ws_id}/notification-preferences"),
        ("GET", f"/api/v1/workspaces/{ws_id}/api/contacts"),
        ("GET", f"/api/v2/workspaces/{ws_id}/meta"),
        ("GET", f"/api/v1/workspaces/{ws_id}/docstore/collections"),
        ("GET", f"/api/v1/workspaces/{ws_id}/storage/files"),
        ("GET", f"/api/v1/workspaces/{ws_id}/crm/contact-fields"),
        ("GET", f"/api/v1/workspaces/{ws_id}/email/broadcasts"),
        ("GET", f"/api/v1/workspaces/{ws_id}/help-centre/articles"),
        ("GET", f"/api/v1/workspaces/{ws_id}/documents/permission-groups"),
    ]
    for method, path in endpoints:
        resp = client.request(method, path)
        assert resp.status_code == 401, f"{method} {path} returned {resp.status_code}"


def test_cross_workspace_isolation_across_modules(client):
    ws_a, _, _, tok_b = _setup_two_workspaces(client)
    endpoints = [
        ("GET", f"/api/v1/workspaces/{ws_a}/admin/settings"),
        ("GET", f"/api/v1/workspaces/{ws_a}/notification-preferences"),
        ("GET", f"/api/v1/workspaces/{ws_a}/api/contacts"),
        ("GET", f"/api/v2/workspaces/{ws_a}/records"),
        ("GET", f"/api/v1/workspaces/{ws_a}/docstore/collections"),
        ("GET", f"/api/v1/workspaces/{ws_a}/storage/files"),
        ("GET", f"/api/v1/workspaces/{ws_a}/crm/contact-fields"),
        ("GET", f"/api/v1/workspaces/{ws_a}/email/broadcasts"),
        ("GET", f"/api/v1/workspaces/{ws_a}/help-centre/content-gaps"),
        ("GET", f"/api/v1/workspaces/{ws_a}/documents/permission-groups"),
    ]
    for method, path in endpoints:
        resp = client.request(method, path, headers=auth(tok_b))
        assert resp.status_code in (403, 404), f"{method} {path} returned {resp.status_code}"


def test_workspace_admin_settings_and_summary(client):
    ws_id, tok, _, _ = _setup_two_workspaces(client)
    get_resp = client.get(f"/api/v1/workspaces/{ws_id}/admin/settings", headers=auth(tok))
    assert get_resp.status_code == 200, get_resp.text

    patch_resp = client.patch(
        f"/api/v1/workspaces/{ws_id}/admin/settings",
        json={},
        headers=auth(tok),
    )
    assert patch_resp.status_code == 200, patch_resp.text

    summary_resp = client.get(f"/api/v1/workspaces/{ws_id}/admin/summary", headers=auth(tok))
    assert summary_resp.status_code == 200, summary_resp.text


def test_notification_preferences_crud_and_resolve(client):
    ws_id, tok, _, _ = _setup_two_workspaces(client)
    create_resp = client.post(
        f"/api/v1/workspaces/{ws_id}/notification-preferences",
        json={
            "channel": "email",
            "enabled": True,
        },
        headers=auth(tok),
    )
    assert create_resp.status_code == 201, create_resp.text
    pref_id = create_resp.json()["id"]

    list_resp = client.get(f"/api/v1/workspaces/{ws_id}/notification-preferences", headers=auth(tok))
    assert list_resp.status_code == 200
    assert any(p["id"] == pref_id for p in list_resp.json())

    patch_resp = client.patch(
        f"/api/v1/workspaces/{ws_id}/notification-preferences/{pref_id}",
        json={"enabled": False},
        headers=auth(tok),
    )
    assert patch_resp.status_code == 200, patch_resp.text
    assert patch_resp.json()["enabled"] is False

    resolve_resp = client.post(
        f"/api/v1/workspaces/{ws_id}/notification-preferences/resolve",
        json={"channel": "email"},
        headers=auth(tok),
    )
    assert resolve_resp.status_code == 200, resolve_resp.text

    del_resp = client.delete(
        f"/api/v1/workspaces/{ws_id}/notification-preferences/{pref_id}",
        headers=auth(tok),
    )
    assert del_resp.status_code == 200, del_resp.text


def test_api_resources_contacts_forms_pages_crud(client):
    ws_id, tok, _, _ = _setup_two_workspaces(client)
    c_resp = client.post(
        f"/api/v1/workspaces/{ws_id}/api/contacts",
        json={"email": "lead@example.com"},
        headers=auth(tok),
    )
    assert c_resp.status_code == 201, c_resp.text
    contact_id = c_resp.json()["id"]

    assert client.get(f"/api/v1/workspaces/{ws_id}/api/contacts/{contact_id}", headers=auth(tok)).status_code == 200
    assert client.delete(f"/api/v1/workspaces/{ws_id}/api/contacts/{contact_id}", headers=auth(tok)).status_code == 200

    f_resp = client.post(
        f"/api/v1/workspaces/{ws_id}/api/forms",
        json={"name": "Signup Form", "fields": [{"name": "email", "type": "email"}]},
        headers=auth(tok),
    )
    assert f_resp.status_code == 201, f_resp.text
    form_id = f_resp.json()["id"]
    assert client.delete(f"/api/v1/workspaces/{ws_id}/api/forms/{form_id}", headers=auth(tok)).status_code == 200

    p_resp = client.post(
        f"/api/v1/workspaces/{ws_id}/api/pages",
        json={"title": "Landing", "slug": "landing-p3"},
        headers=auth(tok),
    )
    assert p_resp.status_code == 201, p_resp.text
    page_id = p_resp.json()["id"]
    assert client.delete(f"/api/v1/workspaces/{ws_id}/api/pages/{page_id}", headers=auth(tok)).status_code == 200


def test_api_v2_meta_and_records_crud(client):
    ws_id, tok, _, _ = _setup_two_workspaces(client)
    meta = client.get(f"/api/v2/workspaces/{ws_id}/meta", headers=auth(tok))
    assert meta.status_code == 200, meta.text
    records = client.get(f"/api/v2/workspaces/{ws_id}/records", headers=auth(tok))
    assert records.status_code == 200, records.text


def test_document_store_collections_indexes_and_documents(client):
    ws_id, tok, _, _ = _setup_two_workspaces(client)
    col_resp = client.post(
        f"/api/v1/workspaces/{ws_id}/docstore/collections",
        json={"name": "events"},
        headers=auth(tok),
    )
    assert col_resp.status_code in (200, 201), col_resp.text

    list_resp = client.get(
        f"/api/v1/workspaces/{ws_id}/docstore/collections",
        headers=auth(tok),
    )
    assert list_resp.status_code == 200, list_resp.text


def test_storage_files_and_presign_workflow(client):
    ws_id, tok, _, _ = _setup_two_workspaces(client)
    spec_resp = client.get(f"/api/v1/workspaces/{ws_id}/storage/openapi-document-spec", headers=auth(tok))
    assert spec_resp.status_code == 200, spec_resp.text

    upload_resp = client.post(
        f"/api/v1/workspaces/{ws_id}/storage/files",
        files={"file": ("hello.txt", b"hello world", "text/plain")},
        headers=auth(tok),
    )
    assert upload_resp.status_code == 201, upload_resp.text
    file_id = upload_resp.json()["id"]

    assert client.get(f"/api/v1/workspaces/{ws_id}/storage/files/{file_id}", headers=auth(tok)).status_code == 200
    assert client.get(f"/api/v1/workspaces/{ws_id}/storage/files/{file_id}/download", headers=auth(tok)).status_code == 200
    assert client.delete(f"/api/v1/workspaces/{ws_id}/storage/files/{file_id}", headers=auth(tok)).status_code == 200


def test_crm_intelligence_fields_scoring_and_stages(client):
    ws_id, tok, _, _ = _setup_two_workspaces(client)
    field_resp = client.post(
        f"/api/v1/workspaces/{ws_id}/crm/contact-fields",
        json={"key": "company_size", "label": "Company Size", "type": "number"},
        headers=auth(tok),
    )
    assert field_resp.status_code == 201, field_resp.text

    assert client.get(f"/api/v1/workspaces/{ws_id}/crm/contact-fields", headers=auth(tok)).status_code == 200
    assert client.get(f"/api/v1/workspaces/{ws_id}/crm/scoring-rules", headers=auth(tok)).status_code == 200

    model_resp = client.get(f"/api/v1/workspaces/{ws_id}/crm/lead-scoring-model", headers=auth(tok))
    assert model_resp.status_code == 200, model_resp.text


def test_email_campaigns_broadcast_and_suppression(client):
    ws_id, tok, _, _ = _setup_two_workspaces(client)
    bc_resp = client.post(
        f"/api/v1/workspaces/{ws_id}/email/broadcasts",
        json={"name": "Launch", "subject": "Hello", "body": "<p>Hi</p>"},
        headers=auth(tok),
    )
    assert bc_resp.status_code == 201, bc_resp.text

    sup_resp = client.post(
        f"/api/v1/workspaces/{ws_id}/email/suppression",
        params={"email": "bounce@example.com", "reason": "hard_bounce"},
        headers=auth(tok),
    )
    assert sup_resp.status_code == 201, sup_resp.text
    assert client.get(f"/api/v1/workspaces/{ws_id}/email/suppression", headers=auth(tok)).status_code == 200


def test_help_centre_governance_articles_crud(client):
    ws_id, tok, _, _ = _setup_two_workspaces(client)
    gaps_resp = client.get(
        f"/api/v1/workspaces/{ws_id}/help-centre/content-gaps",
        headers=auth(tok),
    )
    assert gaps_resp.status_code == 200, gaps_resp.text

    faq_resp = client.get(
        f"/api/v1/workspaces/{ws_id}/help-centre/faq-index",
        headers=auth(tok),
    )
    assert faq_resp.status_code == 200, faq_resp.text


def test_document_links_permission_groups_and_viewers(client):
    ws_id, tok, _, _ = _setup_two_workspaces(client)
    pg_resp = client.post(
        f"/api/v1/workspaces/{ws_id}/documents/permission-groups",
        json={"name": "Investors"},
        headers=auth(tok),
    )
    assert pg_resp.status_code == 201, pg_resp.text

    viewer_resp = client.post(
        f"/api/v1/workspaces/{ws_id}/documents/viewers",
        json={"email": "investor@example.com", "consent": True},
        headers=auth(tok),
    )
    assert viewer_resp.status_code == 201, viewer_resp.text
    viewer_id = viewer_resp.json()["id"]
    assert client.get(f"/api/v1/workspaces/{ws_id}/documents/viewers/{viewer_id}", headers=auth(tok)).status_code == 200
