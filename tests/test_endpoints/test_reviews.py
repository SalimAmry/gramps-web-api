#
# Gramps Web API - A RESTful API for the Gramps genealogy program
#
# Copyright (C) 2026      Gramps Web contributors
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.
#

"""Tests the review list of changes by other users."""

import os
import unittest
from typing import Dict
from unittest.mock import patch

from gramps.cli.clidbman import CLIDbManager
from gramps.gen.dbstate import DbState

from gramps_webapi.app import create_app
from gramps_webapi.auth import add_user, user_db
from gramps_webapi.auth.const import (
    ROLE_CONTRIBUTOR,
    ROLE_EDITOR,
    ROLE_MEMBER,
    ROLE_OWNER,
)
from gramps_webapi.const import ENV_CONFIG_FILE, TEST_EMPTY_GRAMPS_AUTH_CONFIG


def get_headers(client, user: str, password: str) -> Dict[str, str]:
    """Get the auth headers for a specific user."""
    rv = client.post("/api/token/", json={"username": user, "password": password})
    access_token = rv.json["access_token"]
    return {"Authorization": "Bearer {}".format(access_token)}


class TestReviewsResource(unittest.TestCase):
    def setUp(self):
        self.name = "Test Web API Reviews"
        self.dbman = CLIDbManager(DbState())
        dirpath, _ = self.dbman.create_new_db_cli(self.name, dbid="sqlite")
        tree = os.path.basename(dirpath)
        with patch.dict("os.environ", {ENV_CONFIG_FILE: TEST_EMPTY_GRAMPS_AUTH_CONFIG}):
            self.app = create_app(config_from_env=False, config={"TREE": self.name})
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        with self.app.app_context():
            user_db.create_all()
            add_user(name="owner", password="123", role=ROLE_OWNER, tree=tree)
            add_user(name="member", password="123", role=ROLE_MEMBER, tree=tree)
            add_user(name="editor", password="123", role=ROLE_EDITOR, tree=tree)
            add_user(
                name="contributor", password="123", role=ROLE_CONTRIBUTOR, tree=tree
            )

    def tearDown(self):
        self.dbman.remove_database(self.name)

    def _pending(self, headers, **params):
        rv = self.client.get(
            "/api/transactions/reviews/", headers=headers, query_string=params
        )
        assert rv.status_code == 200
        return rv

    def test_permissions(self):
        for user in ["member", "editor", "contributor"]:
            headers = get_headers(self.client, user, "123")
            rv = self.client.get("/api/transactions/reviews/", headers=headers)
            assert rv.status_code == 403
            rv = self.client.post(
                "/api/transactions/reviews/",
                json={"transaction_ids": [1]},
                headers=headers,
            )
            assert rv.status_code == 403

    def test_list_and_approve(self):
        owner = get_headers(self.client, "owner", "123")
        assert self._pending(owner).json == []
        # the owner's own change is not listed
        rv = self.client.post("/api/people/", json={}, headers=owner)
        assert rv.status_code == 201
        assert self._pending(owner).json == []
        # an editor's and a contributor's changes are
        editor = get_headers(self.client, "editor", "123")
        rv = self.client.post("/api/people/", json={}, headers=editor)
        assert rv.status_code == 201
        contributor = get_headers(self.client, "contributor", "123")
        rv = self.client.post("/api/notes/", json={}, headers=contributor)
        assert rv.status_code == 201
        rv = self._pending(owner)
        assert rv.headers["X-Total-Count"] == "2"
        pending = rv.json
        assert len(pending) == 2
        assert [t["connection"]["user"]["name"] for t in pending] == ["editor", "contributor"]
        assert pending[0]["changes"][0]["new_data"] is not None
        # only contributors
        rv = self._pending(owner, max_role=ROLE_CONTRIBUTOR)
        assert [t["connection"]["user"]["name"] for t in rv.json] == ["contributor"]
        # cached response
        etag = rv.headers["ETag"]
        rv = self.client.get(
            "/api/transactions/reviews/",
            headers={**owner, "If-None-Match": etag},
            query_string={"max_role": ROLE_CONTRIBUTOR},
        )
        assert rv.status_code == 304
        # approve the first one
        first_id = pending[0]["id"]
        rv = self.client.post(
            "/api/transactions/reviews/",
            json={"transaction_ids": [first_id, 999999]},
            headers=owner,
        )
        assert rv.status_code == 200
        assert rv.json == {"reviewed": [first_id]}
        rv = self._pending(owner)
        assert [t["connection"]["user"]["name"] for t in rv.json] == ["contributor"]
        # approving again records nothing
        rv = self.client.post(
            "/api/transactions/reviews/",
            json={"transaction_ids": [first_id]},
            headers=owner,
        )
        assert rv.json == {"reviewed": []}

    def test_bad_outcome(self):
        owner = get_headers(self.client, "owner", "123")
        rv = self.client.post(
            "/api/transactions/reviews/",
            json={"transaction_ids": [1], "outcome": "maybe"},
            headers=owner,
        )
        assert rv.status_code == 422

    def test_undone_changes_leave_the_list(self):
        owner = get_headers(self.client, "owner", "123")
        editor = get_headers(self.client, "editor", "123")
        rv = self.client.post("/api/people/", json={}, headers=editor)
        assert rv.status_code == 201
        pending = self._pending(owner).json
        assert len(pending) == 1
        rv = self.client.post(
            f"/api/transactions/history/{pending[0]['id']}/undo", headers=owner
        )
        assert rv.status_code == 200
        rv = self.client.post(
            "/api/transactions/reviews/",
            json={"transaction_ids": [pending[0]["id"]], "outcome": "undone"},
            headers=owner,
        )
        assert rv.json == {"reviewed": [pending[0]["id"]]}
        # neither the change nor the undo by the owner is listed
        assert self._pending(owner).json == []
