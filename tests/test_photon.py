from personal_agent import photon


def test_missing_key_is_a_noop(monkeypatch):
    monkeypatch.delenv("PHOTON_API_KEY", raising=False)
    monkeypatch.delenv("PHOTON_PROJECT_ID", raising=False)
    note = photon.send_text("hello")
    assert not note.sent
    assert "PHOTON" in note.reason


def test_sends_in_the_direct_space_with_an_agent(monkeypatch):
    monkeypatch.setenv("PHOTON_API_KEY", "key")
    monkeypatch.setenv("PHOTON_PROJECT_ID", "project")
    monkeypatch.delenv("PHOTON_SPACE_ID", raising=False)
    monkeypatch.delenv("PHOTON_SENDER_ID", raising=False)
    calls: list[tuple[str, str, dict | None]] = []

    def fake_call(method: str, path: str, key: str, payload: dict | None = None) -> dict:
        calls.append((method, path, payload))
        if path.endswith("/users?pageSize=50"):
            return {"items": [{"id": "u_bot", "kind": "agent"}, {"id": "u_kai", "kind": "human"}]}
        if path.endswith("/spaces?pageSize=50"):
            return {
                "items": [
                    {"id": "sp_group", "kind": "group", "participantIds": ["u_bot", "u_kai"]},
                    {"id": "sp_direct", "kind": "direct", "participantIds": ["u_bot", "u_kai"]},
                ]
            }
        return {"id": "m1", "platform": "whatsapp"}

    monkeypatch.setattr(photon, "_call", fake_call)
    note = photon.send_text("hello")
    assert note.sent and note.message_id == "m1" and note.space_id == "sp_direct"
    post = next(call for call in calls if call[0] == "POST")
    assert post[2] is not None
    assert post[2]["senderId"] == "u_bot"
    assert post[2]["content"] == {"type": "text", "format": "plain", "text": "hello"}


def test_api_error_is_returned_not_raised(monkeypatch):
    monkeypatch.setenv("PHOTON_API_KEY", "key")
    monkeypatch.setenv("PHOTON_PROJECT_ID", "project")
    monkeypatch.setenv("PHOTON_SPACE_ID", "sp")
    monkeypatch.setenv("PHOTON_SENDER_ID", "bot")

    def boom(*args: object, **kwargs: object) -> dict:
        raise RuntimeError("boom")

    monkeypatch.setattr(photon, "_call", boom)
    note = photon.send_text("hello")
    assert not note.sent
    assert "RuntimeError" in note.reason


def test_notify_done_formats_confirmation_and_money(monkeypatch):
    captured: dict[str, str] = {}
    monkeypatch.setattr(photon, "send_text", lambda text: captured.setdefault("text", text) or photon.Notification(True))
    photon.notify_done("pay-rent", confirmation="BL-1", spend_cents=12_345, trace_url="https://trace")
    assert "Confirmation BL-1" in captured["text"]
    assert "$123.45" in captured["text"]
    assert "Trace: https://trace" in captured["text"]
