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

"""Changes to Gramps core that are specific to this family's site.

They are kept in one place, and applied when the app is created, so that
updates from the main project keep merging cleanly:

- the "Civil Union" family relationship type is retired in every language, so
  it is not offered, displayed or accepted;
- a few wrong strings of Gramps' Arabic catalog are corrected.

No stored record is changed. A family that was saved with the retired type
shows its relationship as "Unknown".
"""

import gettext

from gramps.gen.const import GRAMPS_LOCALE
from gramps.gen.lib import FamilyRelType
from gramps.gen.utils.grampslocale import GrampsTranslations

ARABIC_CORRECTIONS = {
    # the catalog has the word for a military occupation
    "Occupation": "مهنة",
    "Occupation abbreviation\x04occ.": "مهنة",
    # added by verify_lib
    "Father and mother have the same gender": "الأب والأم مسجلان بالجنس نفسه",
}


def retire_civil_union() -> None:
    """Remove the civil union type with Gramps' mechanism for retired types."""
    retired = FamilyRelType.CIVIL_UNION
    kept = [item for item in FamilyRelType._DATAMAP if item[0] != retired]
    FamilyRelType._BLACKLIST = [retired]
    FamilyRelType._I2SMAP = {value: name for value, name, _ in kept}
    FamilyRelType._S2IMAP = {name: value for value, name, _ in kept}
    FamilyRelType._I2EMAP = {value: xml for value, _, xml in kept}
    FamilyRelType._E2IMAP = {xml: value for value, _, xml in kept}
    # without this, the name in an imported file would become a custom type
    for value, name, xml in FamilyRelType._DATAMAP:
        if value == retired:
            FamilyRelType._S2IMAP[name] = FamilyRelType.UNKNOWN
            FamilyRelType._S2IMAP[xml] = FamilyRelType.UNKNOWN
            FamilyRelType._E2IMAP[xml] = FamilyRelType.UNKNOWN


def correct_arabic() -> None:
    """Correct Gramps' Arabic catalog for this process."""
    try:
        translation = gettext.translation(
            GRAMPS_LOCALE.localedomain,
            localedir=GRAMPS_LOCALE.localedir,
            languages=["ar"],
            class_=GrampsTranslations,
        )
    except FileNotFoundError:
        # Gramps is installed without its translations
        return
    # gettext loads a catalog once and shares it between all its users
    translation._catalog.update(ARABIC_CORRECTIONS)


def apply_family_tweaks() -> None:
    """Apply all changes. Doing so more than once is harmless."""
    retire_civil_union()
    correct_arabic()
