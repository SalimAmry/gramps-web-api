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

"""Review of the changes other users made to a tree.

Changes by users up to a role (by default Editors and Contributors) are
listed until a tree owner marks them as reviewed, either keeping them
("approved") or after undoing them ("undone"). Undoing itself uses the
existing undo endpoint, so this only records the review.
"""

import json
from typing import Dict

from flask_jwt_extended import get_jwt_identity
from marshmallow import Schema
from webargs import fields, validate

from ...auth import get_all_user_details
from ...auth.const import (
    PERM_REVIEW_CHANGES,
    ROLE_CONTRIBUTOR,
    ROLE_EDITOR,
    ROLE_OWNER,
)
from ...types import ResponseReturnValue
from ..auth import require_permissions
from ..cache import get_user_dict
from ..util import get_db_handle, get_tree_from_jwt_or_fail
from ..blueprint import api_blueprint
from . import ProtectedResource
from .history import (
    fix_transaction_user,
    transaction_user_ids,
    transactions_etag,
    transactions_response,
)
from .util import etag_unchanged

REVIEW_OUTCOMES = ("approved", "undone")


def reviewed_user_ids(max_role: int) -> list[str]:
    """The IDs of this tree's users whose changes are reviewed: those that
    may write (Contributor and up) but have at most `max_role`."""
    tree = get_tree_from_jwt_or_fail()
    users = get_all_user_details(tree=tree, include_guid=True)
    return sorted(
        str(user["user_id"])
        for user in users
        if ROLE_CONTRIBUTOR <= user["role"] <= max_role
    )


class ReviewsQueryArgs(Schema):
    """Query arguments for GET /transactions/reviews/."""

    page = fields.Integer(
        load_default=1,
        validate=validate.Range(min=1),
        metadata={"description": "Page number of the result subset to return."},
    )
    pagesize = fields.Integer(
        load_default=20,
        validate=validate.Range(min=1, max=100),
        metadata={"description": "Number of transactions per page."},
    )
    max_role = fields.Integer(
        load_default=ROLE_EDITOR,
        validate=validate.Range(min=ROLE_CONTRIBUTOR, max=ROLE_OWNER - 1),
        metadata={
            "description": "Highest role whose changes are listed: 2 Contributors "
            "only, 3 Editors and Contributors (default)."
        },
    )


class ReviewsPostArgs(Schema):
    """Body of POST /transactions/reviews/."""

    transaction_ids = fields.List(
        fields.Integer(validate=validate.Range(min=1)),
        required=True,
        validate=validate.Length(min=1, max=500),
        metadata={"description": "IDs of the transactions that were reviewed."},
    )
    outcome = fields.Str(
        load_default="approved",
        validate=validate.OneOf(REVIEW_OUTCOMES),
        metadata={
            "description": "'approved' if the changes were kept, 'undone' if "
            "they were reverted."
        },
    )


class ReviewsResource(ProtectedResource):
    """Changes by other users that a tree owner hasn't reviewed yet."""

    @api_blueprint.arguments(ReviewsQueryArgs, location="query")
    def get(self, args: Dict) -> ResponseReturnValue:
        """Return the unreviewed transactions, oldest first, with the data
        before and after each change, and their count in X-Total-Count."""
        require_permissions([PERM_REVIEW_CHANGES])
        undodb = get_db_handle().undodb
        user_ids = reviewed_user_ids(args["max_role"])
        max_id, count = undodb.get_transactions_state(
            user_ids=user_ids, unreviewed=True
        )
        etag = transactions_etag(
            {
                **args,
                "user_ids": user_ids,
                "reviews": list(undodb.get_reviews_state()),
            },
            max_id,
            count,
        )
        if etag_unchanged(etag):
            return transactions_response(None, count=count, etag=etag)
        transactions, count = undodb.get_transactions(
            page=args["page"],
            pagesize=args["pagesize"],
            old_data=True,
            new_data=True,
            ascending=True,
            user_ids=user_ids,
            known_count=count,
            unreviewed=True,
        )
        user_dict = get_user_dict(transaction_user_ids(transactions))
        transactions = [
            fix_transaction_user(transaction, user_dict) for transaction in transactions
        ]
        return transactions_response(json.dumps(transactions), count=count, etag=etag)

    @api_blueprint.arguments(ReviewsPostArgs, location="json")
    def post(self, args: Dict) -> ResponseReturnValue:
        """Mark transactions as reviewed.

        Returns the IDs that were recorded; transactions of other trees and
        ones that were already reviewed are skipped.
        """
        require_permissions([PERM_REVIEW_CHANGES])
        undodb = get_db_handle().undodb
        ids = undodb.set_reviews(
            transaction_ids=args["transaction_ids"],
            user_id=get_jwt_identity(),
            outcome=args["outcome"],
        )
        return {"reviewed": ids}, 200
