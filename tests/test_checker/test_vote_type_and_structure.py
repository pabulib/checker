import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pabulib.checker import Checker


class TestVoteTypeAndStructure(unittest.TestCase):
    def setUp(self):
        self.checker = Checker()

    def test_meta_requires_key_value_header(self):
        content = """META
description;Missing meta header
country;Poland
unit;Town
instance;2024
num_projects;1
num_votes;1
budget;100
vote_type;approval
rule;greedy
date_begin;2024
date_end;2024
PROJECTS
project_id;cost;votes
1;100;1
VOTES
voter_id;vote
v1;1
"""
        results = self.checker.process_files([content])
        errors = results[1]["results"]["errors"]
        self.assertIn("file structure error", errors)
        self.assertIn("META section must start with the header 'key;value'.", errors["file structure error"][1])

    def test_duplicate_project_id_is_reported(self):
        content = """META
key;value
description;Duplicate project
country;Poland
unit;Town
instance;2024
num_projects;2
num_votes;1
budget;100
vote_type;approval
rule;greedy
date_begin;2024
date_end;2024
PROJECTS
project_id;cost;votes
1;50;1
1;60;0
VOTES
voter_id;vote
v1;1
"""
        results = self.checker.process_files([content])
        errors = results[1]["results"]["errors"]
        self.assertIn("file structure error", errors)
        self.assertTrue(
            any("Duplicated project_id '1'." in message for message in errors["file structure error"].values())
        )

    def test_scoring_vote_type_is_supported(self):
        content = """META
key;value
description;Scoring ballot
country;Poland
unit;Town
instance;2024
num_projects;2
num_votes;1
budget;100
vote_type;scoring
rule;unknown
date_begin;2024
date_end;2024
default_score;0
PROJECTS
project_id;cost;score;selected
1;40;5;0
2;60;3;0
VOTES
voter_id;vote;points
v1;1,2;5,3
"""
        results = self.checker.process_files([content])
        file_results = results[1]["results"]
        errors = file_results.get("errors", {})
        invalid_meta_errors = errors.get("invalid meta field value", {})
        self.assertFalse(
            any("vote_type" in message for message in invalid_meta_errors.values()),
            f"Unexpected vote_type validation error: {invalid_meta_errors}",
        )

    def test_whitespace_around_vote_separator_is_rejected(self):
        content = """META
key;value
description;Whitespace in vote list
country;Poland
unit;Town
instance;2024
num_projects;2
num_votes;1
budget;100
vote_type;approval
rule;unknown
date_begin;2024
date_end;2024
PROJECTS
project_id;cost;votes
1;40;1
2;60;1
VOTES
voter_id;vote
v1;1, 2
"""
        results = self.checker.process_files([content])
        errors = results[1]["results"]["errors"]

        self.assertIn("whitespace around vote separator", errors)
        self.assertIn(
            "Remove spaces next to commas: `1,2`.",
            errors["whitespace around vote separator"][1],
        )

    def test_vote_list_without_separator_whitespace_is_accepted(self):
        content = """META
key;value
description;Canonical vote list
country;Poland
unit;Town
instance;2024
num_projects;2
num_votes;1
budget;100
vote_type;approval
rule;unknown
date_begin;2024
date_end;2024
PROJECTS
project_id;cost;votes
1;40;1
2;60;1
VOTES
voter_id;vote
v1;1,2
"""
        results = self.checker.process_files([content])
        errors = results[1]["results"]["errors"]

        self.assertNotIn("whitespace around vote separator", errors)

    def test_whitespace_around_other_list_separators_is_rejected(self):
        content = """META
key;value
description;Whitespace in list fields
country;Poland
unit;Town
instance;2024
num_projects;2
num_votes;1
budget;100
vote_type;cumulative
rule;unknown
date_begin;2024
date_end;2024
max_sum_points;10
categories;Culture, Sport
PROJECTS
project_id;cost;votes;score;category
1;40;1;5;Culture, Sport
2;60;1;3;Sport
VOTES
voter_id;vote;points
v1;1,2;5, 3
"""
        results = self.checker.process_files([content])
        errors = results[1]["results"]["errors"]

        self.assertIn("whitespace around list separator", errors)
        self.assertEqual(len(errors["whitespace around list separator"]), 3)
        details = " ".join(errors["whitespace around list separator"].values())
        self.assertIn("field `categories`", details)
        self.assertIn("field `category`", details)
        self.assertIn("field `points`", details)

    def test_leading_and_trailing_cell_whitespace_is_rejected_before_normalization(self):
        content = """META
key;value
description; Description with leading whitespace
country;Poland
unit;Town
instance;2024
num_projects;1
num_votes;1
budget;100
vote_type;approval
rule;unknown
date_begin;2024
date_end;2024
PROJECTS
project_id;cost ;votes
 1;100;1
VOTES
voter_id;vote
v1 ;1
"""
        results = self.checker.process_files([content])
        errors = results[1]["results"]["errors"]

        self.assertIn("file structure error", errors)
        details = " ".join(errors["file structure error"].values())
        suggestions = results[1]["results"]["suggestions"]
        trim_details = " ".join(suggestions["trim surrounding whitespace"].values())
        self.assertNotIn("META field 'description'", details)
        self.assertIn("META field 'description'", trim_details)
        self.assertIn("PROJECTS header column 2", details)
        self.assertRegex(details, r"PROJECTS row \d+ project_id")
        self.assertRegex(details, r"VOTES row \d+ voter_id")

    def test_cumulative_requires_points_for_each_vote(self):
        content = """META
key;value
description;Cumulative ballot
country;Poland
unit;Town
instance;2024
num_projects;2
num_votes;1
budget;100
vote_type;cumulative
rule;unknown
date_begin;2024
date_end;2024
max_sum_points;10
PROJECTS
project_id;cost;score
1;40;5
2;60;3
VOTES
voter_id;vote
v1;1,2
"""
        results = self.checker.process_files([content])
        errors = results[1]["results"]["errors"]
        self.assertIn("missing points for vote_type", errors)

    def test_points_length_must_match_vote_length(self):
        content = """META
key;value
description;Scoring mismatch
country;Poland
unit;Town
instance;2024
num_projects;2
num_votes;1
budget;100
vote_type;scoring
rule;unknown
date_begin;2024
date_end;2024
PROJECTS
project_id;cost;score
1;40;5
2;60;3
VOTES
voter_id;vote;points
v1;1,2;5
"""
        results = self.checker.process_files([content])
        errors = results[1]["results"]["errors"]
        self.assertIn("vote/points length mismatch", errors)

    def test_scoring_mismatch_reports_integer_counted_value(self):
        content = """META
key;value
description;Scoring counted type
country;Poland
unit;Town
instance;2024
num_projects;2
num_votes;1
budget;100
vote_type;scoring
rule;unknown
date_begin;2024
date_end;2024
PROJECTS
project_id;cost;score
1;40;4
2;60;2
VOTES
voter_id;vote;points
v1;1,2;5,2
"""
        results = self.checker.process_files([content])
        errors = results[1]["results"]["errors"]
        self.assertIn("different values in scores", errors)
        self.assertTrue(
            any(
                "vs counted: 5" in message and "vs counted: 5.0" not in message
                for message in errors["different values in scores"].values()
            )
        )

    def test_choose_one_requires_exactly_one_project(self):
        content = """META
key;value
description;Choose one ballot
country;Poland
unit;Town
instance;2024
num_projects;2
num_votes;1
budget;100
vote_type;choose-1
rule;unknown
date_begin;2024
date_end;2024
PROJECTS
project_id;cost;votes
1;40;1
2;60;1
VOTES
voter_id;vote
v1;1,2
"""
        results = self.checker.process_files([content])
        errors = results[1]["results"]["errors"]
        self.assertIn("invalid choose-1 vote length", errors)

    def test_max_length_one_suggests_choose_one_vote_type(self):
        content = """META
key;value
description;Approval but actually choose one
country;Poland
unit;Town
instance;2024
num_projects;2
num_votes;2
budget;100
vote_type;approval
rule;unknown
date_begin;2024
date_end;2024
max_length;1
PROJECTS
project_id;cost;votes
1;40;2
2;60;0
VOTES
voter_id;vote
v1;1
v2;1
"""
        results = self.checker.process_files([content])
        report = results[1]["results"]
        self.assertIn("choose-1 vote_type suggested", report["suggestions"])
        self.assertNotIn("choose-1 vote_type suggested", report["warnings"])

    def test_max_length_one_does_not_suggest_choose_one_for_single_project(self):
        content = """META
key;value
description;Approval with one available project
country;Poland
unit;Town
instance;2024
num_projects;1
num_votes;2
budget;100
vote_type;approval
rule;unknown
date_begin;2024
date_end;2024
max_length;1
PROJECTS
project_id;cost;votes
1;40;2
VOTES
voter_id;vote
v1;1
v2;1
"""
        results = self.checker.process_files([content])
        suggestions = results[1]["results"]["suggestions"]
        self.assertNotIn("choose-1 vote_type suggested", suggestions)

    def test_average_vote_length_one_is_informational(self):
        content = """META
key;value
description;Approval with a higher maximum length
country;Poland
unit;Town
instance;2024
num_projects;3
num_votes;2
budget;100
vote_type;approval
rule;unknown
date_begin;2024
date_end;2024
max_length;2
PROJECTS
project_id;cost;votes
1;40;1
2;30;1
3;20;0
VOTES
voter_id;vote
v1;1
v2;2
"""
        results = self.checker.process_files([content])
        report = results[1]["results"]
        self.assertIn("average vote length equals one", report["information"])
        self.assertNotIn("average vote length equals one", report["warnings"])

    def test_approval_respects_max_sum_cost(self):
        content = """META
key;value
description;Approval cost limit
country;Poland
unit;Town
instance;2024
num_projects;2
num_votes;1
budget;100
vote_type;approval
rule;unknown
date_begin;2024
date_end;2024
max_sum_cost;50
PROJECTS
project_id;cost;votes
1;40;1
2;30;1
VOTES
voter_id;vote
v1;1,2
"""
        results = self.checker.process_files([content])
        warnings = results[1]["results"]["warnings"]
        self.assertIn("approval vote cost above maximum", warnings)

    def test_beneficiaries_project_field_is_accepted(self):
        content = """META
key;value
description;Beneficiaries field
country;Poland
unit;Town
instance;2024
num_projects;1
num_votes;1
budget;100
vote_type;approval
rule;unknown
date_begin;2024
date_end;2024
PROJECTS
project_id;cost;votes;beneficiaries
1;40;1;youth,seniors
VOTES
voter_id;vote
v1;1
"""
        results = self.checker.process_files([content])
        errors = results[1]["results"].get("errors", {})
        self.assertFalse(
            any("beneficiaries" in message for messages in errors.values() for message in messages.values()),
            f"Unexpected beneficiaries field validation error: {errors}",
        )

    def test_target_project_field_reports_april_2026_rename(self):
        content = """META
key;value
description;Legacy target field
country;Poland
unit;Town
instance;2024
num_projects;1
num_votes;1
budget;100
vote_type;approval
rule;unknown
date_begin;2024
date_end;2024
PROJECTS
project_id;cost;votes;target
1;40;1;youth,seniors
VOTES
voter_id;vote
v1;1
"""
        results = self.checker.process_files([content])
        errors = results[1]["results"]["errors"]
        self.assertIn("invalid projects field value", errors)
        self.assertTrue(
            any(
                "April 2026" in message
                and "'target'" in message
                and "'beneficiaries'" in message
                for message in errors["invalid projects field value"].values()
            ),
            f"Expected explicit target->beneficiaries migration error, got: {errors}",
        )
        warnings = results[1]["results"].get("warnings", {})
        wrong_order_warnings = warnings.get("wrong projects fields order", {})
        self.assertFalse(
            any("target" in message for message in wrong_order_warnings.values()),
            f"Legacy target field should not appear in order warnings: {warnings}",
        )

    def test_invalid_calendar_date_is_reported(self):
        content = """META
key;value
description;Invalid date
country;Poland
unit;Town
instance;2024
num_projects;1
num_votes;1
budget;100
vote_type;approval
rule;unknown
date_begin;31.02.2024
date_end;2024
PROJECTS
project_id;cost;votes
1;100;1
VOTES
voter_id;vote
v1;1
"""
        results = self.checker.process_files([content])
        errors = results[1]["results"]["errors"]
        self.assertIn("invalid meta field value", errors)
        self.assertTrue(
            any("Invalid date_begin value '31.02.2024'" in message for message in errors["invalid meta field value"].values())
        )

    def test_non_increasing_points_order_warning(self):
        content = """META
key;value
description;Scoring order
country;Poland
unit;Town
instance;2024
num_projects;3
num_votes;1
budget;100
vote_type;scoring
rule;unknown
date_begin;2024
date_end;2024
PROJECTS
project_id;cost;score
1;20;5
2;30;4
3;40;3
VOTES
voter_id;vote;points
v1;1,2,3;3,5,1
"""
        results = self.checker.process_files([content])
        warnings = results[1]["results"]["warnings"]
        self.assertIn("vote order not sorted by points", warnings)

    def test_max_length_cannot_exceed_num_projects(self):
        content = """META
key;value
description;Invalid max length
country;Poland
unit;Town
instance;2024
num_projects;2
num_votes;1
budget;100
vote_type;approval
rule;unknown
date_begin;2024
date_end;2024
max_length;3
PROJECTS
project_id;cost;votes
1;40;1
2;60;1
VOTES
voter_id;vote
v1;1,2
"""
        results = self.checker.process_files([content])
        errors = results[1]["results"]["errors"]
        self.assertIn("invalid meta field value", errors)
        self.assertTrue(
            any(
                "max_length `3` cannot be higher than num_projects `2`" in message
                for message in errors["invalid meta field value"].values()
            )
        )

    def test_near_duplicate_categories_raise_warning(self):
        content = """META
key;value
description;Category normalization
country;Poland
unit;Town
instance;2024
num_projects;2
num_votes;1
budget;100
vote_type;approval
rule;unknown
categories;sport,Sport
date_begin;2024
date_end;2024
PROJECTS
project_id;cost;votes;category
1;40;1;sport
2;60;0;Sport
VOTES
voter_id;vote
v1;1
"""
        results = self.checker.process_files([content])
        warnings = results[1]["results"]["warnings"]
        self.assertIn("inconsistent label normalization", warnings)


if __name__ == "__main__":
    unittest.main()
