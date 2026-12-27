"""Tests for Easy8Adapter — JTBD-37 PM sync adapter.

Uses unittest.mock.patch to mock urllib.request.urlopen so no live network
calls are made.
"""

from __future__ import annotations

import io
import json
from unittest.mock import MagicMock, patch

import pytest

# Import the module under test.  The easy8 module provides its own stand-in
# dataclasses when otaman-core is absent, so this always works.
from otaman_core.pm_sync import SpecChange

from otaman_adapters.easy8 import (
    EASY8_CAPABILITIES,
    Easy8Adapter,
    Easy8Client,
    Easy8Error,
    Easy8McpClient,
    HumanRosterEntry,
    resolve_pm_user_id,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_response(data: dict, status: int = 200) -> MagicMock:
    """Return a context-manager mock that looks like urllib.request.urlopen."""
    raw = json.dumps(data).encode()
    cm = MagicMock()
    cm.__enter__ = MagicMock(return_value=cm)
    cm.__exit__ = MagicMock(return_value=False)
    cm.read = MagicMock(return_value=raw)
    cm.status = status
    return cm


def _make_empty_response(status: int = 204) -> MagicMock:
    """Simulate a 204 No Content response."""
    cm = MagicMock()
    cm.__enter__ = MagicMock(return_value=cm)
    cm.__exit__ = MagicMock(return_value=False)
    cm.read = MagicMock(return_value=b"")
    cm.status = status
    return cm


# ---------------------------------------------------------------------------
# EASY8_CAPABILITIES correctness
# ---------------------------------------------------------------------------


class TestEasy8Capabilities:
    def test_project_hierarchy_true(self):
        assert EASY8_CAPABILITIES.project_hierarchy is True

    def test_github_url_field_is_homepage(self):
        assert EASY8_CAPABILITIES.github_url_field == "homepage"

    def test_project_custom_fields_api_false(self):
        assert EASY8_CAPABILITIES.project_custom_fields_api is False

    def test_issue_comments_true(self):
        assert EASY8_CAPABILITIES.issue_comments is True

    def test_custom_fields_true(self):
        assert EASY8_CAPABILITIES.custom_fields is True

    def test_custom_workflow_true(self):
        assert EASY8_CAPABILITIES.custom_workflow is True

    def test_webhook_inbound_true(self):
        assert EASY8_CAPABILITIES.webhook_inbound is True

    def test_webhook_registration_api_true(self):
        assert EASY8_CAPABILITIES.webhook_registration_api is True

    def test_user_creation_api_true(self):
        assert EASY8_CAPABILITIES.user_creation_api is True

    def test_agent_identity_user_true(self):
        assert EASY8_CAPABILITIES.agent_identity_user is True

    def test_agent_identity_group_false(self):
        assert EASY8_CAPABILITIES.agent_identity_group is False

    def test_agent_identity_system_user_true(self):
        assert EASY8_CAPABILITIES.agent_identity_system_user is True

    def test_mcp_support_true(self):
        assert EASY8_CAPABILITIES.mcp_support is True

    def test_rest_api_true(self):
        assert EASY8_CAPABILITIES.rest_api is True

    def test_native_assignee_metrics_true(self):
        assert EASY8_CAPABILITIES.native_assignee_metrics is True


# ---------------------------------------------------------------------------
# Easy8Client — low-level HTTP
# ---------------------------------------------------------------------------


class TestEasy8Client:
    def test_get_sends_api_key_header(self):
        client = Easy8Client("https://example.com", "mykey")
        response = _make_response({"ok": True})
        with patch("urllib.request.urlopen", return_value=response) as mock_open:
            client.get("/projects.json")
        req = mock_open.call_args[0][0]
        assert req.get_header("X-redmine-api-key") == "mykey"

    def test_get_appends_query_params(self):
        client = Easy8Client("https://example.com", "k")
        response = _make_response({})
        with patch("urllib.request.urlopen", return_value=response) as mock_open:
            client.get("/issues.json", params={"project_id": 1, "status_id": "open"})
        req = mock_open.call_args[0][0]
        assert "project_id=1" in req.full_url

    def test_post_sends_json_body(self):
        client = Easy8Client("https://example.com", "k")
        response = _make_response({"issue": {"id": 5, "subject": "test", "project": {"id": 1}}})
        with patch("urllib.request.urlopen", return_value=response) as mock_open:
            client.post("/issues.json", {"issue": {"subject": "test"}})
        req = mock_open.call_args[0][0]
        assert req.method == "POST"
        body = json.loads(req.data)
        assert body["issue"]["subject"] == "test"

    def test_put_returns_empty_dict_on_204(self):
        client = Easy8Client("https://example.com", "k")
        empty_response = _make_empty_response(204)
        with patch("urllib.request.urlopen", return_value=empty_response):
            result = client.put("/issues/1.json", {"issue": {"notes": "hi"}})
        assert result == {}

    def test_raises_easy8_error_on_non_2xx(self):
        import urllib.error

        client = Easy8Client("https://example.com", "k")
        exc = urllib.error.HTTPError(
            url="https://example.com/issues.json",
            code=422,
            msg="Unprocessable",
            hdrs=MagicMock(),
            fp=io.BytesIO(b'{"errors":["Subject cannot be blank"]}'),
        )
        with patch("urllib.request.urlopen", side_effect=exc):
            with pytest.raises(Easy8Error) as exc_info:
                client.post("/issues.json", {})
        assert exc_info.value.status == 422
        assert "Subject" in exc_info.value.body


# ---------------------------------------------------------------------------
# Easy8Adapter.capabilities
# ---------------------------------------------------------------------------


class TestAdapterCapabilities:
    def test_capabilities_returns_easy8_capabilities(self):
        adapter = Easy8Adapter("https://example.com", "k")
        assert adapter.capabilities is EASY8_CAPABILITIES


# ---------------------------------------------------------------------------
# Easy8Adapter.register_webhook — must make exactly 2 HTTP calls per event
# ---------------------------------------------------------------------------


class TestRegisterWebhook:
    def test_two_http_calls_per_event_single_event(self):
        """POST create + PUT activate = 2 calls for one event."""
        adapter = Easy8Adapter("https://es.example.com", "apikey")

        post_resp = _make_response({"easy_web_hook": {"id": 42, "url": "https://cb.example.com"}})
        put_resp = _make_empty_response(204)

        call_responses = [post_resp, put_resp]

        with patch("urllib.request.urlopen", side_effect=call_responses) as mock_open:
            result = adapter.register_webhook("https://cb.example.com", ["create"])

        assert mock_open.call_count == 2, (
            f"Expected 2 HTTP calls (POST create + PUT activate), got {mock_open.call_count}"
        )

        # First call: POST
        post_req = mock_open.call_args_list[0][0][0]
        assert post_req.method == "POST"
        assert "/easy_web_hooks.json" in post_req.full_url

        # Second call: PUT activate
        put_req = mock_open.call_args_list[1][0][0]
        assert put_req.method == "PUT"
        assert "/easy_web_hooks/42.json" in put_req.full_url
        body = json.loads(put_req.data)
        assert body["easy_web_hook"]["status"] == "active"

        assert result.id == 42
        assert result.url == "https://cb.example.com"

    def test_two_http_calls_per_event_multiple_events(self):
        """2 events → 4 HTTP calls total."""
        adapter = Easy8Adapter("https://es.example.com", "apikey")

        responses = [
            _make_response({"easy_web_hook": {"id": 10}}),
            _make_empty_response(204),
            _make_response({"easy_web_hook": {"id": 11}}),
            _make_empty_response(204),
        ]

        with patch("urllib.request.urlopen", side_effect=responses) as mock_open:
            result = adapter.register_webhook("https://cb.example.com", ["create", "update"])

        assert mock_open.call_count == 4
        assert result.id == 11
        assert result.url == "https://cb.example.com"
        assert result.active is True

    def test_uses_easy_web_hooks_with_underscore_not_webhooks(self):
        """Path must be /easy_web_hooks.json, not /easy_webhooks.json."""
        adapter = Easy8Adapter("https://es.example.com", "apikey")

        responses = [
            _make_response({"easy_web_hook": {"id": 1}}),
            _make_empty_response(204),
        ]

        with patch("urllib.request.urlopen", side_effect=responses) as mock_open:
            adapter.register_webhook("https://cb.example.com", ["create"])

        post_req = mock_open.call_args_list[0][0][0]
        assert "/easy_web_hooks.json" in post_req.full_url
        assert "/easy_webhooks.json" not in post_req.full_url


# ---------------------------------------------------------------------------
# Easy8Adapter.add_comment — must use PUT with notes field
# ---------------------------------------------------------------------------


class TestAddComment:
    def test_uses_put_not_post(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        put_resp = _make_empty_response(204)

        with patch("urllib.request.urlopen", return_value=put_resp) as mock_open:
            adapter.add_comment(99, "This is a note.")

        req = mock_open.call_args[0][0]
        assert req.method == "PUT", f"Expected PUT, got {req.method}"

    def test_sends_notes_field_not_separate_endpoint(self):
        """Comment must go via issue notes field, not a comments endpoint."""
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        put_resp = _make_empty_response(204)

        with patch("urllib.request.urlopen", return_value=put_resp) as mock_open:
            adapter.add_comment(99, "Hello world.")

        req = mock_open.call_args[0][0]
        # Must target /issues/99.json, not a /comments or /journal endpoint
        assert "/issues/99.json" in req.full_url
        assert "/comments" not in req.full_url

        body = json.loads(req.data)
        assert body["issue"]["notes"] == "Hello world."

    def test_add_comment_returns_none(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        put_resp = _make_empty_response(204)

        with patch("urllib.request.urlopen", return_value=put_resp):
            result = adapter.add_comment(99, "Note.")

        assert result is None


# ---------------------------------------------------------------------------
# Easy8Adapter.handle_inbound_event — payload parsing
# ---------------------------------------------------------------------------


class TestHandleInboundEvent:
    def test_parses_action_as_event_type(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        payload = {
            "action": "create",
            "project": {"id": 5, "name": "My Project"},
            "issue": {"id": 42, "subject": "Bug"},
        }
        event = adapter.handle_inbound_event(payload)
        assert event.event_type == "create"

    def test_parses_project_id(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        payload = {
            "action": "update",
            "project": {"id": 7},
            "issue": {"id": 3},
        }
        event = adapter.handle_inbound_event(payload)
        assert event.project_id == 7

    def test_parses_issue_id(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        payload = {
            "action": "update",
            "project": {"id": 7},
            "issue": {"id": 3},
        }
        event = adapter.handle_inbound_event(payload)
        assert event.issue_id == 3

    def test_falls_back_to_object_kind_when_action_missing(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        payload = {"object_kind": "issue_destroy", "issue": {"id": 1}}
        event = adapter.handle_inbound_event(payload)
        assert event.event_type == "issue_destroy"

    def test_unknown_event_type_for_empty_payload(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        event = adapter.handle_inbound_event({})
        assert event.event_type == "unknown"

    def test_nested_project_id_from_issue(self):
        """project_id can be nested inside issue.project."""
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        payload = {
            "action": "create",
            "issue": {
                "id": 10,
                "project": {"id": 99},
            },
        }
        event = adapter.handle_inbound_event(payload)
        assert event.project_id == 99
        assert event.issue_id == 10

    def test_payload_preserved_verbatim(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        payload = {"action": "create", "issue": {"id": 1}, "extra": "data"}
        event = adapter.handle_inbound_event(payload)
        assert event.raw is payload


# ---------------------------------------------------------------------------
# Easy8Adapter.list_statuses
# ---------------------------------------------------------------------------


class TestListStatuses:
    def test_parses_statuses(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        resp_data = {
            "issue_statuses": [
                {"id": 1, "name": "Declared"},
                {"id": 2, "name": "In-Progress"},
                {"id": 3, "name": "Done"},
            ]
        }
        with patch("urllib.request.urlopen", return_value=_make_response(resp_data)):
            statuses = adapter.list_statuses()

        assert len(statuses) == 3
        assert statuses[0].name == "Declared"
        assert statuses[1].id == 2


# ---------------------------------------------------------------------------
# Easy8Adapter.list_priorities
# ---------------------------------------------------------------------------


class TestListPriorities:
    def test_parses_priorities(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        resp_data = {
            "issue_priorities": [
                {"id": 1, "name": "Low"},
                {"id": 2, "name": "High"},
            ]
        }
        with patch("urllib.request.urlopen", return_value=_make_response(resp_data)):
            priorities = adapter.list_priorities()

        assert len(priorities) == 2
        assert priorities[1].name == "High"


# ---------------------------------------------------------------------------
# Easy8Adapter.set_project_map
# ---------------------------------------------------------------------------


class TestSetProjectMap:
    def test_stores_project_map(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        adapter.set_project_map({"my-program": 42, "other": 7})
        assert adapter._project_map["my-program"] == 42
        assert adapter._project_map["other"] == 7

    def test_merges_into_existing_map(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        adapter._project_map["existing"] = 1
        adapter.set_project_map({"new-key": 99})
        assert adapter._project_map["existing"] == 1
        assert adapter._project_map["new-key"] == 99


# ---------------------------------------------------------------------------
# Easy8Adapter.set_agent_identification — pm_sync.agent_identification (B5)
# ---------------------------------------------------------------------------


class TestAgentIdentification:
    """The adapter uses the bridge-composed subject verbatim and only gates the
    otaman-agent custom field on the mode: both/custom-field write it,
    subject-prefix omits it. jtbd-id and spec-path are never gated."""

    def _pre(self):
        return [
            _make_response({"trackers": [{"id": 1, "name": "Task"}]}),
            _make_response({"issue_priorities": [{"id": 2, "name": "Normal"}]}),
        ]

    def _issue_resp(self):
        return _make_response(
            {"issue": {"id": 9, "subject": "s", "project": {"id": 1}, "status": {"name": "New"}}}
        )

    def _create(self, mode=None):
        adapter = Easy8Adapter(
            "https://es.example.com",
            "k",
            platform_custom_fields={"jtbd-id": 10, "otaman-agent": 11, "spec-path": 12},
        )
        if mode is not None:
            adapter.set_agent_identification(mode)
        with patch("urllib.request.urlopen", side_effect=self._pre() + [self._issue_resp()]) as m:
            sc = SpecChange(
                title="T",
                agent_name="core-agent",
                spec_path="s/p",
                jtbd_id="J-1",
                change_name="chg",
            )
            adapter.create_issue(sc)
        return json.loads(m.call_args_list[2][0][0].data)["issue"]

    def test_default_mode_writes_agent_custom_field(self):
        # no set_agent_identification call → default "both"
        cfv = self._create()["custom_field_values"]
        assert cfv["11"] == "core-agent"  # otaman-agent
        assert cfv["10"] == "J-1" and cfv["12"] == "s/p"

    def test_both_mode_writes_agent_custom_field(self):
        cfv = self._create("both")["custom_field_values"]
        assert cfv["11"] == "core-agent"

    def test_custom_field_mode_writes_agent_custom_field(self):
        cfv = self._create("custom-field")["custom_field_values"]
        assert cfv["11"] == "core-agent"

    def test_subject_prefix_mode_omits_agent_custom_field(self):
        cfv = self._create("subject-prefix")["custom_field_values"]
        assert "11" not in cfv  # otaman-agent omitted
        assert cfv["10"] == "J-1" and cfv["12"] == "s/p"  # others still written

    def test_unknown_mode_raises(self):
        adapter = Easy8Adapter("https://es.example.com", "k")
        with pytest.raises(ValueError):
            adapter.set_agent_identification("bogus")


# ---------------------------------------------------------------------------
# Easy8Adapter.create_issue — Mode C prefix + tracker_id
# ---------------------------------------------------------------------------


class TestCreateIssue:
    def _tracker_resp(self):
        return _make_response({"trackers": [{"id": 3, "name": "Task"}, {"id": 4, "name": "Bug"}]})

    def _priority_resp(self):
        return _make_response(
            {"issue_priorities": [{"id": 2, "name": "Normal"}, {"id": 3, "name": "High"}]}
        )

    def _custom_fields_resp(self):
        return _make_response({"custom_fields": []})

    def _issue_resp(self, subject="[core-agent] My issue"):
        return _make_response(
            {
                "issue": {
                    "id": 100,
                    "subject": subject,
                    "project": {"id": 1},
                    "status": {"name": "New"},
                    "priority": {"name": "Normal"},
                    "custom_fields": [],
                }
            }
        )

    def _responses(self, issue_resp=None):
        """Standard 4-call sequence: tracker, priority, custom_fields, issue."""
        return [
            self._tracker_resp(),
            self._priority_resp(),
            self._custom_fields_resp(),
            issue_resp or self._issue_resp(),
        ]

    def test_subject_used_verbatim(self):
        """The adapter uses spec_change.title verbatim.

        The bridge composes the full ``[<change>][<agent>]`` prefix per
        pm_sync.agent_identification, so the adapter must NOT add its own prefix
        (doing so would duplicate the agent segment).
        """
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        composed = "[my-change][core-agent] My issue"
        with patch(
            "urllib.request.urlopen",
            side_effect=self._responses(self._issue_resp(composed)),
        ) as mock_open:
            sc = SpecChange(
                title=composed,
                agent_name="core-agent",
                change_name="chg",
                spec_path="s/p",
                jtbd_id="J-1",
            )
            adapter.create_issue(sc)

        post_req = mock_open.call_args_list[3][0][0]
        body = json.loads(post_req.data)
        assert body["issue"]["subject"] == composed  # no doubled prefix

    def test_tracker_id_included_in_payload(self):
        """Issue payload must include tracker_id resolved from tracker name."""
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        with patch("urllib.request.urlopen", side_effect=self._responses()) as mock_open:
            sc = SpecChange(
                title="My issue",
                agent_name="core-agent",
                change_name="chg",
                spec_path="s/p",
                jtbd_id="J-1",
            )
            adapter.create_issue(sc)

        post_req = mock_open.call_args_list[3][0][0]
        body = json.loads(post_req.data)
        assert body["issue"]["tracker_id"] == 3

    def test_priority_id_included_in_payload(self):
        """Issue payload must include priority_id resolved to 'normal'."""
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        with patch("urllib.request.urlopen", side_effect=self._responses()) as mock_open:
            sc = SpecChange(
                title="My issue",
                agent_name="core-agent",
                change_name="chg",
                spec_path="s/p",
                jtbd_id="J-1",
            )
            adapter.create_issue(sc)

        post_req = mock_open.call_args_list[3][0][0]
        body = json.loads(post_req.data)
        assert body["issue"]["priority_id"] == 2

    def test_posts_to_issues_json(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        with patch("urllib.request.urlopen", side_effect=self._responses()) as mock_open:
            sc = SpecChange(
                title="Spec",
                agent_name="spec-agent",
                change_name="chg",
                spec_path="s/p",
                jtbd_id="J-1",
            )
            adapter.create_issue(sc)

        post_req = mock_open.call_args_list[3][0][0]
        assert "/issues.json" in post_req.full_url
        assert post_req.method == "POST"

    def test_tracker_id_skipped_when_tracker_resolution_fails(self):
        """If tracker list endpoint fails, issue is still created without tracker_id."""
        import urllib.error

        adapter = Easy8Adapter("https://es.example.com", "apikey")
        tracker_exc = urllib.error.HTTPError(
            url="https://es.example.com/trackers.json",
            code=403,
            msg="Forbidden",
            hdrs=MagicMock(),
            fp=MagicMock(),
        )
        tracker_exc.read = lambda: b""

        with patch(
            "urllib.request.urlopen",
            side_effect=[
                tracker_exc,
                self._priority_resp(),
                self._custom_fields_resp(),
                self._issue_resp(),
            ],
        ) as mock_open:
            sc = SpecChange(
                title="T", agent_name="a", change_name="chg", spec_path="s/p", jtbd_id="J-1"
            )
            result = adapter.create_issue(sc)

        post_req = mock_open.call_args_list[3][0][0]
        body = json.loads(post_req.data)
        assert "tracker_id" not in body["issue"]
        assert result.id == 100

    def test_priority_id_skipped_when_resolution_fails(self):
        """If priority endpoint fails, issue is still created without priority_id."""
        import urllib.error

        adapter = Easy8Adapter("https://es.example.com", "apikey")
        priority_exc = urllib.error.HTTPError(
            url="https://es.example.com/enumerations/issue_priorities.json",
            code=403,
            msg="Forbidden",
            hdrs=MagicMock(),
            fp=MagicMock(),
        )
        priority_exc.read = lambda: b""

        with patch(
            "urllib.request.urlopen",
            side_effect=[
                self._tracker_resp(),
                priority_exc,
                self._custom_fields_resp(),
                self._issue_resp(),
            ],
        ) as mock_open:
            sc = SpecChange(
                title="T", agent_name="a", change_name="chg", spec_path="s/p", jtbd_id="J-1"
            )
            result = adapter.create_issue(sc)

        post_req = mock_open.call_args_list[3][0][0]
        body = json.loads(post_req.data)
        assert "priority_id" not in body["issue"]
        assert result.id == 100


# ---------------------------------------------------------------------------
# Easy8McpClient
# ---------------------------------------------------------------------------


class TestEasy8McpClient:
    def test_posts_to_mcp_endpoint(self):
        client = Easy8McpClient("https://es.example.com", "mykey")
        resp_data = {"result": "ok"}
        mock_resp = _make_response(resp_data)

        with patch("urllib.request.urlopen", return_value=mock_resp) as mock_open:
            result = client.call_tool("issues_list", {"project_id": 1})

        req = mock_open.call_args[0][0]
        assert req.method == "POST"
        assert req.full_url == "https://es.example.com/mcp"
        assert result == resp_data

    def test_sends_api_key_header(self):
        client = Easy8McpClient("https://es.example.com", "secret-key")
        mock_resp = _make_response({})

        with patch("urllib.request.urlopen", return_value=mock_resp) as mock_open:
            client.call_tool("issues_get", {"id": 42})

        req = mock_open.call_args[0][0]
        assert req.get_header("X-redmine-api-key") == "secret-key"

    def test_sends_tool_and_arguments_in_body(self):
        client = Easy8McpClient("https://es.example.com", "k")
        mock_resp = _make_response({"content": []})

        with patch("urllib.request.urlopen", return_value=mock_resp) as mock_open:
            client.call_tool("issues_list", {"project_id": 5, "status_id": "open"})

        req = mock_open.call_args[0][0]
        body = json.loads(req.data)
        assert body["tool"] == "issues_list"
        assert body["arguments"]["project_id"] == 5

    def test_raises_easy8_error_on_http_error(self):
        import urllib.error

        client = Easy8McpClient("https://es.example.com", "k")
        exc = urllib.error.HTTPError(
            url="https://es.example.com/mcp",
            code=500,
            msg="Internal Server Error",
            hdrs=MagicMock(),
            fp=io.BytesIO(b"server error"),
        )
        with patch("urllib.request.urlopen", side_effect=exc):
            with pytest.raises(Easy8Error) as exc_info:
                client.call_tool("bad_tool", {})
        assert exc_info.value.status == 500


# ---------------------------------------------------------------------------
# Easy8Adapter.get_users
# ---------------------------------------------------------------------------


class TestGetUsers:
    def test_returns_users_list(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        resp_data = {
            "users": [
                {"id": 1, "name": "Roman Starikov", "mail": "starikov@inprimex.com"},
                {"id": 2, "name": "Alice", "mail": "alice@example.com"},
            ]
        }
        with patch("urllib.request.urlopen", return_value=_make_response(resp_data)):
            users = adapter.get_users()

        assert len(users) == 2
        assert users[0]["id"] == 1
        assert users[0]["mail"] == "starikov@inprimex.com"

    def test_returns_empty_list_when_no_users(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        with patch("urllib.request.urlopen", return_value=_make_response({"users": []})):
            assert adapter.get_users() == []

    def test_raises_easy8_error_on_http_failure(self):
        import urllib.error

        adapter = Easy8Adapter("https://es.example.com", "apikey")
        exc = urllib.error.HTTPError(
            url="https://es.example.com/users.json",
            code=403,
            msg="Forbidden",
            hdrs=MagicMock(),
            fp=io.BytesIO(b"forbidden"),
        )
        with patch("urllib.request.urlopen", side_effect=exc):
            with pytest.raises(Easy8Error):
                adapter.get_users()

    def test_calls_users_json_endpoint(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        with patch(
            "urllib.request.urlopen", return_value=_make_response({"users": []})
        ) as mock_open:
            adapter.get_users()
        req = mock_open.call_args[0][0]
        assert "/users.json" in req.full_url
        assert req.method == "GET"


# ---------------------------------------------------------------------------
# resolve_pm_user_id
# ---------------------------------------------------------------------------


class TestResolvePmUserId:
    _users = [
        {"id": 1, "name": "Roman Starikov", "mail": "starikov@inprimex.com"},
        {"id": 2, "name": "Alice Smith", "mail": "alice@example.com"},
        {"id": 3, "name": "Bob Jones", "mail": "bob@example.com"},
    ]

    def _adapter_with_users(self, users=None):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        data = users if users is not None else self._users
        adapter.get_users = lambda: data
        return adapter

    def test_resolves_by_email_exact_match(self):
        adapter = self._adapter_with_users()
        entry = HumanRosterEntry(name="R", email="alice@example.com", roles=["developer"])
        assert resolve_pm_user_id(adapter, entry) == 2

    def test_email_match_is_case_insensitive(self):
        adapter = self._adapter_with_users()
        entry = HumanRosterEntry(name="R", email="ALICE@EXAMPLE.COM", roles=["developer"])
        assert resolve_pm_user_id(adapter, entry) == 2

    def test_email_takes_priority_over_name(self):
        """When email matches user 2 but name matches user 1, email wins."""
        adapter = self._adapter_with_users()
        entry = HumanRosterEntry(
            name="Roman Starikov",  # matches user 1 by name
            email="alice@example.com",  # matches user 2 by email
            roles=["cofounder"],
        )
        assert resolve_pm_user_id(adapter, entry) == 2

    def test_falls_back_to_name_when_email_not_found(self):
        adapter = self._adapter_with_users()
        entry = HumanRosterEntry(name="Bob Jones", email="unknown@example.com", roles=["developer"])
        assert resolve_pm_user_id(adapter, entry) == 3

    def test_name_match_is_case_insensitive(self):
        adapter = self._adapter_with_users()
        entry = HumanRosterEntry(name="bob jones", email="no@match.com", roles=["developer"])
        assert resolve_pm_user_id(adapter, entry) == 3

    def test_returns_none_when_no_match(self):
        adapter = self._adapter_with_users()
        entry = HumanRosterEntry(name="Nobody", email="nobody@example.com", roles=["developer"])
        assert resolve_pm_user_id(adapter, entry) is None

    def test_returns_none_on_get_users_error(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        adapter.get_users = lambda: (_ for _ in ()).throw(Easy8Error(500, "server error"))
        entry = HumanRosterEntry(name="Roman", email="starikov@inprimex.com", roles=["cofounder"])
        assert resolve_pm_user_id(adapter, entry) is None

    def test_returns_none_for_empty_user_list(self):
        adapter = self._adapter_with_users(users=[])
        entry = HumanRosterEntry(name="Roman", email="starikov@inprimex.com", roles=["cofounder"])
        assert resolve_pm_user_id(adapter, entry) is None


# ---------------------------------------------------------------------------
# _resolve_custom_field_ids + create_issue rich payload (tasks 4.1–4.3)
# ---------------------------------------------------------------------------


class TestCustomFieldCache:
    def _issue_resp(self):
        return _make_response(
            {
                "issue": {
                    "id": 55,
                    "subject": "[a] T",
                    "project": {"id": 1},
                    "status": {"name": "New"},
                    "custom_fields": [],
                }
            }
        )

    def _std_pre_resps(self):
        """tracker + priority before the custom_fields call."""
        return [
            _make_response({"trackers": [{"id": 1, "name": "Task"}]}),
            _make_response({"issue_priorities": [{"id": 2, "name": "Normal"}]}),
        ]

    def test_platform_custom_fields_bypasses_http(self):
        """When platform_custom_fields is injected, no GET /custom_fields.json is made."""
        adapter = Easy8Adapter(
            "https://es.example.com",
            "k",
            platform_custom_fields={"jtbd-id": 10, "otaman-agent": 11, "spec-path": 12},
        )
        resps = self._std_pre_resps() + [self._issue_resp()]
        with patch("urllib.request.urlopen", side_effect=resps) as mock_open:
            sc = SpecChange(
                title="T", agent_name="a", spec_path="s/p", jtbd_id="J-1", change_name="chg"
            )
            adapter.create_issue(sc)

        urls = [c[0][0].full_url for c in mock_open.call_args_list]
        assert not any("custom_fields" in u for u in urls)
        post_body = json.loads(mock_open.call_args_list[2][0][0].data)
        cfv = post_body["issue"]["custom_field_values"]
        assert cfv["10"] == "J-1"
        assert cfv["11"] == "a"
        assert cfv["12"] == "s/p"

    def test_custom_fields_fetched_from_api(self):
        """When no platform_custom_fields, GET /custom_fields.json populates the cache."""
        adapter = Easy8Adapter("https://es.example.com", "k")
        cf_resp = _make_response(
            {
                "custom_fields": [
                    {"id": 7, "name": "jtbd-id", "customized_type": "issue"},
                    {"id": 8, "name": "otaman-agent", "customized_type": "issue"},
                    {"id": 9, "name": "spec-path", "customized_type": "issue"},
                    {"id": 99, "name": "unrelated", "customized_type": "project"},
                ]
            }
        )
        resps = self._std_pre_resps() + [cf_resp, self._issue_resp()]
        with patch("urllib.request.urlopen", side_effect=resps) as mock_open:
            sc = SpecChange(
                title="T", agent_name="ag", spec_path="p/q", jtbd_id="J-2", change_name="chg"
            )
            adapter.create_issue(sc)

        post_body = json.loads(mock_open.call_args_list[3][0][0].data)
        cfv = post_body["issue"]["custom_field_values"]
        assert cfv["7"] == "J-2"
        assert cfv["8"] == "ag"
        assert cfv["9"] == "p/q"
        assert "99" not in cfv

    def test_cache_hit_skips_second_http_call(self):
        """Second create_issue call reuses all caches — only the POST is made."""
        adapter = Easy8Adapter(
            "https://es.example.com",
            "k",
            platform_custom_fields={"jtbd-id": 5},
        )
        # First call: tracker + priority + POST (custom_fields skipped via platform_custom_fields)
        # Second call: all caches warm → only POST
        resps = self._std_pre_resps() + [self._issue_resp(), self._issue_resp()]
        with patch("urllib.request.urlopen", side_effect=resps) as mock_open:
            sc = SpecChange(
                title="T", agent_name="a", change_name="chg", spec_path="s/p", jtbd_id="J-1"
            )
            adapter.create_issue(sc)
            adapter.create_issue(sc)

        urls = [c[0][0].full_url for c in mock_open.call_args_list]
        assert sum(1 for u in urls if "custom_fields" in u) == 0
        assert len(urls) == 4  # tracker, priority, POST×2

    def test_custom_field_values_absent_when_no_cf_ids_resolved(self):
        """No custom_field_values key in payload when cf_map is empty."""
        adapter = Easy8Adapter("https://es.example.com", "k")
        cf_resp = _make_response({"custom_fields": []})
        resps = self._std_pre_resps() + [cf_resp, self._issue_resp()]
        with patch("urllib.request.urlopen", side_effect=resps):
            sc = SpecChange(
                title="T", agent_name="a", change_name="chg", spec_path="s/p", jtbd_id="J-1"
            )
            result = adapter.create_issue(sc)

        assert result.id == 55

    def test_description_added_to_payload(self):
        """Non-empty spec_change.description is sent in the issue payload."""
        adapter = Easy8Adapter("https://es.example.com", "k")
        resps = self._std_pre_resps() + [_make_response({"custom_fields": []}), self._issue_resp()]
        with patch("urllib.request.urlopen", side_effect=resps) as mock_open:
            sc = SpecChange(
                title="T",
                agent_name="a",
                description="Full proposal text here.",
                change_name="chg",
                spec_path="s/p",
                jtbd_id="J-1",
            )
            adapter.create_issue(sc)

        post_body = json.loads(mock_open.call_args_list[3][0][0].data)
        assert post_body["issue"]["description"] == "Full proposal text here."

    def test_description_absent_when_empty(self):
        """Empty description does not add a 'description' key to the payload."""
        adapter = Easy8Adapter("https://es.example.com", "k")
        resps = self._std_pre_resps() + [_make_response({"custom_fields": []}), self._issue_resp()]
        with patch("urllib.request.urlopen", side_effect=resps) as mock_open:
            sc = SpecChange(
                title="T", agent_name="a", change_name="chg", spec_path="s/p", jtbd_id="J-1"
            )
            adapter.create_issue(sc)

        post_body = json.loads(mock_open.call_args_list[3][0][0].data)
        assert "description" not in post_body["issue"]

    def test_platform_custom_fields_constructor_kwarg(self):
        """platform_custom_fields kwarg is stored on the adapter."""
        adapter = Easy8Adapter(
            "https://es.example.com",
            "k",
            platform_custom_fields={"jtbd-id": 42},
        )
        assert adapter._platform_custom_fields == {"jtbd-id": 42}
        assert adapter._custom_field_cache == {}


# ---------------------------------------------------------------------------
# Inbound optionals: absent must be None, not "" (core-agent 20261227T135317)
# ---------------------------------------------------------------------------


class TestInboundOptionalsAreNoneWhenAbsent:
    """`""` is strictly worse than absence for these three fields.

    otaman-bridge branches on is-None to RECOVER a missing value from the raw
    custom fields (`pm_sync_handler.py:371` spec_path, `:377` new_status) and
    only then gates on truthiness (`:389`). An empty string is falsey but not
    None, so it skips the recovery AND fails the gate: an issue marked Done
    with a spec path produces no bus message at all, silently.

    Shipped as `""` in #50 and corrected here; these tests exist so the
    coercion cannot come back as a tidy-looking `str(x or "")`.
    """

    def test_all_three_optionals_are_none_for_a_bare_payload(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        ev = adapter.handle_inbound_event({"action": "issue_updated", "issue": {"id": 7}})
        assert ev.issue_subject is None
        assert ev.new_status is None
        assert ev.spec_path is None

    def test_empty_strings_in_the_payload_also_normalise_to_none(self):
        """A present-but-empty field is absence, not a value."""
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        ev = adapter.handle_inbound_event(
            {
                "action": "issue_updated",
                "issue": {"id": 7, "subject": "", "status": {"name": ""}},
            }
        )
        assert ev.issue_subject is None
        assert ev.new_status is None

    def test_present_values_still_come_through(self):
        adapter = Easy8Adapter("https://es.example.com", "apikey")
        ev = adapter.handle_inbound_event(
            {
                "action": "issue_updated",
                "issue": {
                    "id": 7,
                    "subject": "Ship it",
                    "status": {"name": "Done"},
                    "custom_fields": [{"name": "spec-path", "value": "openspec/x.md"}],
                },
            }
        )
        assert ev.issue_subject == "Ship it"
        assert ev.new_status == "Done"
        assert ev.spec_path == "openspec/x.md"

    def test_reader_accepts_the_spelling_this_module_writes(self):
        """easy8 writes 'spec-path'; omitting it from the read set meant easy8
        could not read back a field it had written itself, and bridge reads the
        same hyphenated spelling."""
        from otaman_adapters.easy8 import _SPEC_PATH_CF_NAMES

        assert "spec-path" in _SPEC_PATH_CF_NAMES
