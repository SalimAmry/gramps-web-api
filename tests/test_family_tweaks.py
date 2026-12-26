#
# Gramps Web API - A RESTful API for the Gramps genealogy program
#
# Copyright (C) 2026      David Straub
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

"""Tests for gramps_webapi.family_tweaks."""

import pytest
from gramps.gen.const import GRAMPS_LOCALE
from gramps.gen.lib import Family, FamilyRelType

from gramps_webapi.api.util import get_locale_for_language
from gramps_webapi.app import create_app
from gramps_webapi.family_tweaks import apply_family_tweaks


@pytest.fixture(autouse=True)
def tweaks():
    # twice, as every created app applies them again
    apply_family_tweaks()
    apply_family_tweaks()


def test_civil_union_is_not_offered():
    rel_type = FamilyRelType()
    assert rel_type.get_standard_xml() == ["Married", "Unmarried", "Unknown"]
    assert len(rel_type.get_standard_names()) == 3
    assert FamilyRelType.CIVIL_UNION not in rel_type.get_map()


def test_stored_civil_union_shows_as_unknown():
    family = Family()
    family.set_relationship(FamilyRelType.CIVIL_UNION)
    assert family.get_relationship().xml_str() == "Unknown"
    assert str(family.get_relationship()) == str(FamilyRelType(FamilyRelType.UNKNOWN))
    # the record itself is unchanged
    assert family.get_relationship().value == FamilyRelType.CIVIL_UNION


def test_civil_union_as_text_becomes_unknown():
    rel_type = FamilyRelType()
    rel_type.set_from_xml_str("Civil Union")
    assert rel_type.value == FamilyRelType.UNKNOWN
    rel_type.set("Civil Union")
    assert rel_type.value == FamilyRelType.UNKNOWN


def test_other_types_are_unchanged():
    for value, xml in [(0, "Married"), (1, "Unmarried"), (3, "Unknown")]:
        assert FamilyRelType(value).xml_str() == xml
    custom = FamilyRelType()
    custom.set_from_xml_str("Engaged")
    assert custom.is_custom()
    assert custom.xml_str() == "Engaged"


def test_arabic_corrections():
    if "ar" not in GRAMPS_LOCALE.get_language_dict().values():
        pytest.skip("Gramps is installed without its Arabic catalog")
    translate = get_locale_for_language("ar").translation.sgettext
    assert translate("Occupation") == "مهنة"
    assert (
        translate("Father and mother have the same gender")
        == "الأب والأم مسجلان بالجنس نفسه"
    )
    # other strings still come from the catalog
    assert translate("Married") == "زواج"


def test_app_offers_no_civil_union():
    app = create_app(
        {"TREE": "*", "SECRET_KEY": "test", "USER_DB_URI": "sqlite://"},
        config_from_env=False,
    )
    assert app
    assert "Civil Union" not in FamilyRelType().get_standard_xml()
