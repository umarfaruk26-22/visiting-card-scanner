"""End-to-end FastAPI + MySQL + Excel + Auth + Frontend Responsiveness tests."""

from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from backend.config import get_settings
from backend.main import app
from tests.card_generator import render_card_image


def test_full_end_to_end_workflow_and_cleanup(tmp_path: Path):
    settings = get_settings()

    with TestClient(app) as client:
        # 1. Protected endpoints reject unauthenticated requests
        assert client.get("/api/contacts").status_code == 401
        assert client.get("/api/files/images/1").status_code == 401

        # 2. Login with seeded admin credentials
        login_resp = client.post(
            "/api/auth/login",
            json={
                "username": settings.DEFAULT_ADMIN_USERNAME,
                "password": settings.DEFAULT_ADMIN_PASSWORD,
            },
        )
        assert login_resp.status_code == 200
        token = login_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        assert client.get("/api/auth/me", headers=headers).status_code == 200

        # 3. Create scan session & test invalid file rejection
        sess_resp = client.post("/api/scan/session", headers=headers)
        assert sess_resp.status_code == 201
        session_id = sess_resp.json()["session_id"]

        bad_upload = client.post(
            "/api/scan/upload",
            headers=headers,
            data={"session_id": session_id, "sides": '["front"]'},
            files=[("files", ("evil.txt", b"not an image", "text/plain"))],
        )
        assert bad_upload.status_code == 400

        # 4. Upload Front (PNG) + Back (WEBP) + Additional (JPG) together
        front_img = tmp_path / "front.png"
        back_img = tmp_path / "back.webp"
        add_img = tmp_path / "add.jpg"

        render_card_image(
            front_img,
            [
                ("SOLARIS ENGINEERING PVT. LTD.", 60, 60, 36, (15, 23, 42)),
                ("Priya Menon", 60, 155, 34, (15, 23, 42)),
                ("Head of Operations", 60, 205, 24, (71, 85, 105)),
            ],
        )
        render_card_image(
            back_img,
            [
                ("Mobile: +91 98230 12345", 60, 90, 24, (15, 23, 42)),
                ("WhatsApp: +91 98230 54321", 60, 140, 24, (15, 23, 42)),
                ("Email: priya@solariseng.in", 60, 190, 24, (15, 23, 42)),
                ("Website: www.solariseng.in", 60, 240, 24, (15, 23, 42)),
                ("Sector 15, Noida, Uttar Pradesh 201301", 60, 290, 22, (51, 65, 85)),
            ],
        )
        render_card_image(
            add_img,
            [("GSTIN: 09AAACS1234F1Z2", 60, 120, 26, (15, 23, 42))],
        )

        created_card_ids = []
        try:
            up_resp = client.post(
                "/api/scan/upload",
                headers=headers,
                data={"session_id": session_id, "sides": '["front", "back", "additional"]'},
                files=[
                    ("files", ("front.png", front_img.read_bytes(), "image/png")),
                    ("files", ("back.webp", back_img.read_bytes(), "image/webp")),
                    ("files", ("add.jpg", add_img.read_bytes(), "image/jpeg")),
                ],
            )
            assert up_resp.status_code == 200
            up_data = up_resp.json()
            assert up_data["uploaded_count"] == 3
            first_img_url = up_data["images"][0]["image_url"]

            # Protected image accessible WITH auth
            assert client.get(first_img_url, headers=headers).status_code == 200

            # 5. Process OCR + field extraction
            proc_resp = client.post(
                "/api/scan/process",
                headers=headers,
                json={"session_id": session_id},
            )
            assert proc_resp.status_code == 200
            proc_data = proc_resp.json()
            assert proc_data["ocr_status"] in {"success", "partial"}
            assert proc_data["extracted_fields"]["email"] == "priya@solariseng.in"
            assert proc_data["extracted_fields"]["gst_number"] == "09AAACS1234F1Z2"

            # Reprocess endpoint works cleanly
            reproc_resp = client.post(f"/api/scan/{session_id}/reprocess", headers=headers)
            assert reproc_resp.status_code == 200

            # 6. Manual correction + Save Verified Contact to MySQL
            save_payload = dict(proc_data["extracted_fields"])
            save_payload.update(
                {
                    "session_id": session_id,
                    "full_name": "Priya Menon",
                    "mobile_number": "+91 98230 12345",
                    "whatsapp_number": "+91 98230 54321",
                    "verification_status": "verified",
                    "raw_ocr_text": proc_data["raw_ocr_text"],
                    "field_confidence": proc_data["field_confidence"],
                }
            )
            create_resp = client.post("/api/contacts", headers=headers, json=save_payload)
            assert create_resp.status_code == 201
            card_id = create_resp.json()["id"]
            created_card_ids.append(card_id)

            # 7. Duplicate detection triggers 409 Conflict
            dup_resp = client.post(
                "/api/contacts",
                headers=headers,
                json={
                    "full_name": "Priya Menon",
                    "mobile_number": "+91 98230 12345",
                    "verification_status": "draft",
                },
            )
            assert dup_resp.status_code == 409
            assert dup_resp.json()["detail"]["matches"][0]["id"] == card_id

            # 8. Search, Update, Dashboard Stats & Scan History
            search_resp = client.get("/api/contacts?q=Priya", headers=headers)
            assert search_resp.status_code == 200
            assert any(c["id"] == card_id for c in search_resp.json()["items"])

            upd_resp = client.put(
                f"/api/contacts/{card_id}",
                headers=headers,
                json={"designation": "VP Operations"},
            )
            assert upd_resp.status_code == 200
            assert upd_resp.json()["designation"] == "VP Operations"

            assert client.get("/api/dashboard/stats", headers=headers).status_code == 200
            hist_resp = client.get("/api/history", headers=headers)
            assert hist_resp.status_code == 200
            assert hist_resp.json()["total"] >= 1

            # 9. Excel Export formatting checks (OpenPyXL)
            xlsx_resp = client.post(
                "/api/export/selected",
                headers=headers,
                json={"card_ids": [card_id]},
            )
            assert xlsx_resp.status_code == 200
            wb = load_workbook(BytesIO(xlsx_resp.content))
            ws = wb.active
            assert ws.freeze_panes == "A2"
            assert ws.auto_filter.ref is not None
            assert ws["A1"].font.bold is True
            # Mobile stored as text preserving +91
            assert ws["E2"].value == "+91 98230 12345"
            assert ws["E2"].number_format == "@"
            # Empty optional field remains blank (None)
            assert ws["I2"].value is None  # Alternate Email
        finally:
            for cid in created_card_ids:
                client.delete(f"/api/contacts/{cid}", headers=headers)


def test_public_mobile_scanner_session_flow_and_admin_protection(tmp_path: Path):
    settings = get_settings()
    card_img = tmp_path / "mobile_card.png"
    render_card_image(
        card_img,
        [
            ("ORION TECH SOLUTIONS PVT. LTD.", 60, 60, 34, (15, 23, 42)),
            ("Ayan Khan", 60, 150, 32, (15, 23, 42)),
            ("Director", 60, 200, 24, (71, 85, 105)),
            ("+91 98250 11223", 60, 280, 24, (15, 23, 42)),
        ],
    )

    with TestClient(app) as client:
        # Admin endpoints must remain locked without admin login
        assert client.get("/api/dashboard/stats").status_code == 401
        assert client.get("/api/contacts").status_code == 401
        assert client.get("/api/export/excel").status_code == 401
        assert client.get("/api/history").status_code == 401

        # Public mobile scanner creates a scoped session + token
        sess = client.post("/api/scan/session")
        assert sess.status_code == 201
        sid = sess.json()["session_id"]
        stoken = sess.json()["session_token"]
        scan_headers = {"X-Scan-Token": stoken, "X-Scan-Session-Id": sid}

        up = client.post(
            "/api/scan/upload",
            headers=scan_headers,
            data={"session_id": sid, "sides": '["front"]'},
            files=[("files", ("mobile_card.png", card_img.read_bytes(), "image/png"))],
        )
        assert up.status_code == 200
        img_url = up.json()["images"][0]["image_url"]

        # Image blocked without token, allowed with matching scan_token
        assert client.get(img_url).status_code == 401
        assert client.get(f"{img_url}&scan_token={stoken}").status_code == 200

        proc = client.post("/api/scan/process", headers=scan_headers, json={"session_id": sid})
        assert proc.status_code == 200
        fields = proc.json()["extracted_fields"]
        assert fields["full_name"] == "Ayan Khan"

        save = client.post(
            "/api/contacts",
            headers=scan_headers,
            json={
                "session_id": sid,
                "full_name": fields["full_name"],
                "company_name": fields["company_name"],
                "mobile_number": fields["mobile_number"],
                "verification_status": "verified",
            },
        )
        assert save.status_code == 201
        saved_id = save.json()["id"]

        # Clean up via admin login
        login = client.post(
            "/api/auth/login",
            json={"username": settings.DEFAULT_ADMIN_USERNAME, "password": settings.DEFAULT_ADMIN_PASSWORD},
        )
        admin_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        assert client.delete(f"/api/contacts/{saved_id}", headers=admin_headers).status_code == 200


def test_frontend_pwa_and_mobile_responsiveness():
    frontend = Path("frontend")
    assert (frontend / "manifest.json").exists()
    assert (frontend / "sw.js").exists()
    assert (frontend / "index.html").exists()
    assert (frontend / "js" / "mobile-app.js").exists()

    css_text = (frontend / "css" / "styles.css").read_text(encoding="utf-8")
    assert "@media (max-width: 900px)" in css_text
    assert ".bottom-nav" in css_text

    html_files = list(frontend.glob("*.html")) + list((frontend / "admin").glob("*.html"))
    assert len(html_files) >= 9
    for html_file in html_files:
        content = html_file.read_text(encoding="utf-8")
        assert 'name="viewport"' in content
        assert 'rel="manifest"' in content
