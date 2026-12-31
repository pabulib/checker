import os
import sys
import unittest
from copy import deepcopy

# Add the project root directory to Python path to use local modules
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, project_root)

from pabulib.checker import Checker


class TestRulesChecker(unittest.TestCase):
    """Test suite for different rule validation scenarios."""

    def setUp(self):
        """Set up the Checker instance for rule tests."""
        self.checker = Checker()

    def create_test_pb_content(
        self,
        rule,
        unit="City",
        selected_projects=None,
        budget=1000,
        include_comment=True,
        include_threshold=False,
        project_rows=None,
    ):
        """
        Helper method to create test .pb file content.

        Args:
            rule (str): The rule to test
            unit (str): The unit/location
            selected_projects (list): List of project IDs that are selected (default: [1])
            budget (int): Budget amount
            include_comment (bool): Whether to include comment field
            include_threshold (bool): Whether to include min_project_score_threshold field
            project_rows (list): Optional project rows in the form
                [(project_id, cost, votes, name), ...]

        Returns:
            str: Content of the .pb file
        """
        if selected_projects is None:
            selected_projects = [1]
        if project_rows is None:
            project_rows = [
                (1, 300, 10, "Project A"),
                (2, 400, 6, "Project B"),
                (3, 200, 5, "Project C"),
            ]

        content = f"""META
key;value
description;Test file for rule: {rule}
country;Poland
unit;{unit}
instance;test_instance
num_projects;{len(project_rows)}
num_votes;12
budget;{budget}
vote_type;approval
rule;{rule}
date_begin;2024
date_end;2024
"""

        if include_threshold:
            content += "min_project_score_threshold;5\n"

        if include_comment:
            content += f"comment;#1: This is a test for {rule} rule\n"

        content += "PROJECTS\nproject_id;cost;votes;name;selected\n"
        for project_id, cost, votes, name in project_rows:
            selected = 1 if project_id in selected_projects else 0
            content += f"{project_id};{cost};{votes};{name};{selected}\n"

        content += """VOTES
voter_id;vote
1;1,2,3
2;1,2
3;1,3
4;1,2,3
5;1
6;2,3
7;1,2
8;1,3
9;1
10;1
11;2
12;1
"""

        return content

    def test_repeated_project_is_reported_as_information(self):
        content = self.create_test_pb_content(
            rule="greedy", selected_projects=[1, 2], budget=700
        ).replace("1;300;10;", "1;300;11;").replace("1;1,2,3\n", "1;1,1,2,3\n")

        report = self.checker.process_files([content])[1]["results"]

        self.assertFalse(report["errors"])
        self.assertFalse(report["warnings"])
        self.assertIn("repeated projects on a ballot", report["information"])

    def test_missing_threshold_is_an_error_without_selected_column(self):
        content = self.create_test_pb_content(rule="greedy-threshold")
        projects, ballots = content.split("VOTES\n")
        without_selection = "\n".join(row.rsplit(";", 1)[0] for row in projects.splitlines()[-4:])
        content = projects.split("PROJECTS\n")[0] + "PROJECTS\n" + without_selection + "\nVOTES\n" + ballots

        report = self.checker.process_files([content])[1]["results"]

        self.assertIn("missing threshold field", report["errors"])

    def test_greedy_ties_explain_compatible_results_and_keep_true_errors(self):
        for rule in ("greedy", "greedy-no-skip"):
            for selected in ([1, 2], [1, 3], [2, 3]):
                with self.subTest(rule=rule, selected=selected):
                    content = self.create_test_pb_content(
                        rule=rule, selected_projects=selected, budget=700
                    ).replace("3;200;5;", "3;200;6;").replace("10;1\n", "10;1,3\n")

                    report = self.checker.process_files([content])[1]["results"]

                    if 1 in selected:
                        self.assertFalse(report["errors"])
                        self.assertFalse(report["warnings"])
                        self.assertEqual(report["outcome"]["status"], "unverified")
                        self.assertIn("outcome verification limits", report["information"])
                    else:
                        self.assertIn(f"{rule} rule not followed", report["errors"])
                        self.assertEqual(report["outcome"]["status"], "mismatch")

    def test_explicit_local_budget_limits_make_greedy_a_reference(self):
        content = self.create_test_pb_content(
            rule="greedy", selected_projects=[1, 3], budget=700, include_comment=False
        ).replace("date_end;2024", "date_end;2024\nbudget_per_category;A:300,B:400")

        report = self.checker.process_files([content])[1]["results"]

        self.assertFalse(report["errors"])
        self.assertFalse(report["warnings"])
        self.assertEqual(report["outcome"]["status"], "unverified")
        self.assertIn("standard greedy reference", report["information"])
        self.assertIn("local limits in META", report["information"])

    def test_fractional_costs_count_toward_budget(self):
        content = self.create_test_pb_content(
            rule="unknown", selected_projects=[1, 2], budget=700
        ).replace("1;300;", "1;300.99;").replace("2;400;", "2;400.99;")

        report = self.checker.process_files([content])[1]["results"]

        self.assertIn("budget exceeded", report["errors"])
        self.assertIn("701.98", report["errors"]["budget exceeded"][1])

    def test_scoring_default_applies_to_projects_omitted_from_ballots(self):
        content = self.create_test_pb_content(
            rule="unknown", selected_projects=[1, 2], budget=700, include_comment=False
        ).replace("vote_type;approval", "vote_type;scoring").replace(
            "date_end;2024", "date_end;2024\ndefault_score;2"
        )
        content = content.replace("cost;votes;name", "cost;votes;score;name")
        content = content.replace("300;10;Project A", "300;10;14;Project A")
        content = content.replace("400;6;Project B", "400;6;18;Project B")
        content = content.replace("200;5;Project C", "200;5;19;Project C")
        projects, ballots = content.split("voter_id;vote\n")
        scored_ballots = ["voter_id;vote;points"]
        for ballot in ballots.splitlines():
            points = ",".join("1" for _ in ballot.split(";")[1].split(","))
            scored_ballots.append(f"{ballot};{points}")
        content = projects + "\n".join(scored_ballots)

        report = self.checker.process_files([content])[1]["results"]

        self.assertFalse(report["errors"])

    def test_add1_stops_when_all_projects_with_support_fit(self):
        content = self.create_test_pb_content(
            rule="equalshares/add1", selected_projects=[1, 2], budget=700
        ).replace("3;200;5;", "3;200;0;").replace(",3", "")

        report = self.checker.process_files([content])[1]["results"]

        self.assertFalse(report["errors"])
        self.assertEqual(report["outcome"]["status"], "verified")

    def test_rule_unknown(self):
        content = self.create_test_pb_content(rule="unknown")
        report = self.checker.process_files([content])[1]["results"]
        self.assertEqual(report["outcome"]["status"], "unverified")
        self.assertIn("unknown", report["outcome"]["reason"])
        self.assertNotIn("rule validation skipped", report["warnings"])

    def test_rule_equalshares(self):
        """Test that 'equalshares' validates a correct MES winner set."""
        content = """META
key;value
description;Equal Shares test
country;Poland
unit;City
instance;2024
num_projects;3
num_votes;4
budget;10
vote_type;approval
rule;equalshares
date_begin;2024
date_end;2024
PROJECTS
project_id;cost;votes;selected
a;6;3;1
b;4;2;0
c;4;2;0
VOTES
voter_id;vote
v1;a,b
v2;a,b
v3;a,c
v4;c
"""

        results = self.checker.process_files([content])
        test_results = results[1]["results"]
        errors = test_results.get("errors", {})
        self.assertNotIn("equalshares rule not followed", errors)

        print("✓ Test passed: 'equalshares' rule validates MES winners")

    def test_rule_equalshares_add1(self):
        """Test that 'equalshares/add1' validates the Add1 completion result."""
        content = """META
key;value
description;Equal Shares Add1 test
country;Poland
unit;City
instance;2024
num_projects;3
num_votes;4
budget;10
vote_type;approval
rule;equalshares/add1
date_begin;2024
date_end;2024
PROJECTS
project_id;cost;votes;selected
a;6;3;1
b;4;2;0
c;4;2;1
VOTES
voter_id;vote
v1;a,b
v2;a,b
v3;a,c
v4;c
"""

        results = self.checker.process_files([content])
        test_results = results[1]["results"]
        errors = test_results.get("errors", {})
        self.assertNotIn("equalshares/add1 rule not followed", errors)

        print("✓ Test passed: 'equalshares/add1' rule validates Add1 winners")

    def test_rule_equalshares_comparison_can_switch_to_greedy(self):
        """Test that the comparison-step variant can switch to greedy winners."""
        content = """META
key;value
description;Equal Shares comparison test
country;Poland
unit;City
instance;2024
num_projects;3
num_votes;3
budget;2
vote_type;approval
rule;equalshares-comparison
date_begin;2024
date_end;2024
PROJECTS
project_id;cost;votes;selected
a;1;2;1
b;1;1;1
c;1;0;0
VOTES
voter_id;vote
v1;a
v2;a
v3;b
"""

        results = self.checker.process_files([content])
        test_results = results[1]["results"]
        errors = test_results.get("errors", {})
        self.assertNotIn("equalshares-comparison rule not followed", errors)

    def test_rule_equalshares_add1_comparison(self):
        """Test that 'equalshares/add1-comparison' validates a matching selection."""
        content = """META
key;value
description;Equal Shares Add1 comparison test
country;Poland
unit;City
instance;2024
num_projects;3
num_votes;4
budget;10
vote_type;approval
rule;equalshares/add1-comparison
date_begin;2024
date_end;2024
PROJECTS
project_id;cost;votes;selected
a;6;3;1
b;4;2;0
c;4;2;1
VOTES
voter_id;vote
v1;a,b
v2;a,b
v3;a,c
v4;c
"""

        results = self.checker.process_files([content])
        test_results = results[1]["results"]
        errors = test_results.get("errors", {})
        self.assertNotIn("equalshares/add1-comparison rule not followed", errors)

    def test_rule_greedy_valid(self):
        """Test that 'greedy' rule passes when projects are selected correctly."""
        # Budget: 1000
        # Projects sorted by votes (descending):
        # 1: cost=300, votes=10 -> selected (budget: 1000-300=700)
        # 2: cost=400, votes=8 -> selected (budget: 700-400=300)
        # 3: cost=200, votes=6 -> selected (budget: 300-200=100)
        content = self.create_test_pb_content(
            rule="greedy", selected_projects=[1, 2, 3], budget=1000
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        # Should have no errors for greedy rule
        errors = test_results.get("errors", {})
        self.assertNotIn("greedy rule not followed", errors)

        print("✓ Test passed: 'greedy' rule validation passes for correct selection")

    def test_rule_greedy_missing_project(self):
        """Test that 'greedy' rule catches when a project should be selected but isn't."""
        # Budget: 1000
        # Should select: 1 (300), 2 (400), 3 (200) = 900 total
        # But only selecting 1 and 2
        content = self.create_test_pb_content(
            rule="greedy", selected_projects=[1, 2], budget=1000  # Missing project 3
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        # Should have error for greedy rule not followed
        self.assertIn("errors", test_results)
        self.assertIn("greedy rule not followed", test_results["errors"])

        error = test_results["errors"]["greedy rule not followed"][1]
        self.assertIn("3", error)  # Project 3 should be mentioned
        self.assertIn("not selected but should be", error.lower())

        print("✓ Test passed: 'greedy' rule catches missing project")

    def test_rule_greedy_wrong_project_selected(self):
        """Test that 'greedy' rule catches when wrong projects are selected."""
        # Budget: 700
        # Should select: 1 (300), 2 (400) = 700 total (can't fit 3)
        # But selecting 1 and 3 instead
        content = self.create_test_pb_content(
            rule="greedy",
            selected_projects=[1, 3],  # Wrong! Should be 1 and 2
            budget=700,
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        # Should have error for greedy rule not followed
        self.assertIn("errors", test_results)
        self.assertIn("greedy rule not followed", test_results["errors"])

        error = test_results["errors"]["greedy rule not followed"][1]
        self.assertIn("2", error)  # Project 2 should be mentioned as missing
        self.assertIn("3", error)  # Project 3 should be mentioned as wrongly selected

        print("✓ Test passed: 'greedy' rule catches wrong project selection")

    def test_rule_greedy_budget_exhausted(self):
        """Test greedy rule when budget is perfectly exhausted."""
        # Budget: 900
        # Should select: 1 (300), 2 (400), 3 (200) = exactly 900
        content = self.create_test_pb_content(
            rule="greedy", selected_projects=[1, 2, 3], budget=900
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        # Should have no errors
        errors = test_results.get("errors", {})
        self.assertNotIn("greedy rule not followed", errors)

        print("✓ Test passed: 'greedy' rule works with budget perfectly exhausted")

    def test_rule_greedy_skip_expensive(self):
        """Test that greedy correctly skips expensive projects that don't fit."""
        # Budget: 500
        # Should select: 1 (300), then skip 2 (400 - too expensive), then select 3 (200)
        # Total: 1 and 3 = 500
        content = self.create_test_pb_content(
            rule="greedy", selected_projects=[1, 3], budget=500  # Skips project 2
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        # Should have no errors - greedy can skip projects
        errors = test_results.get("errors", {})
        self.assertNotIn("greedy rule not followed", errors)

        print(
            "✓ Test passed: 'greedy' rule correctly handles skipping expensive projects"
        )

    def test_rule_invalid_rule(self):
        """Test that an invalid/unknown rule value produces an error."""
        content = self.create_test_pb_content(rule="some-fake-rule")

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        # Should have error for unknown rule
        self.assertIn("errors", test_results)
        self.assertIn("unknown rule value", test_results["errors"])

        error = test_results["errors"]["unknown rule value"][1]
        self.assertIn("some-fake-rule", error.lower())
        self.assertIn("not recognized", error.lower())
        self.assertIn("valid rules are", error.lower())

        print("✓ Test passed: Invalid rule produces correct error")

    def test_rule_greedy_no_skip_valid(self):
        """Test that 'greedy-no-skip' rule passes when selection is correct."""
        # Budget: 900
        # greedy-no-skip: 1 (300), 2 (400), 3 (200) = 900
        # Stops when first project doesn't fit
        content = self.create_test_pb_content(
            rule="greedy-no-skip", selected_projects=[1, 2, 3], budget=900
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        # Should have no errors
        errors = test_results.get("errors", {})
        self.assertNotIn("greedy-no-skip rule not followed", errors)

        print(
            "✓ Test passed: 'greedy-no-skip' rule validation passes for correct selection"
        )

    def test_rule_greedy_no_skip_cannot_skip(self):
        """Test that 'greedy-no-skip' fails when trying to skip a project."""
        # Budget: 500
        # greedy-no-skip: 1 (300), then 2 (400) doesn't fit -> STOP
        # Should only select: 1
        # But we're selecting 1 and 3 (simulating a skip)
        content = self.create_test_pb_content(
            rule="greedy-no-skip",
            selected_projects=[1, 3],  # Wrong! Should only be 1
            budget=500,
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]
        # Should have error - can't skip in greedy-no-skip
        self.assertIn("errors", test_results)
        self.assertIn("greedy-no-skip rule not followed", test_results["errors"])

        error = test_results["errors"]["greedy-no-skip rule not followed"][1]
        self.assertIn("3", error)  # Project 3 shouldn't be selected

        print("✓ Test passed: 'greedy-no-skip' rule catches incorrect skip")

    def test_rule_greedy_no_skip_skips_sentinel_cost_project(self):
        """Test that greedy-no-skip ignores sentinel-cost projects instead of stopping."""
        content = self.create_test_pb_content(
            rule="greedy-no-skip",
            selected_projects=[1, 3],
            budget=500,
            project_rows=[
                (1, 300, 10, "Project A"),
                (2, 999999999, 6, "Withdrawn Project"),
                (3, 200, 5, "Project C"),
            ],
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        errors = test_results.get("errors", {})
        self.assertNotIn("greedy-no-skip rule not followed", errors)

        print(
            "✓ Test passed: 'greedy-no-skip' skips sentinel-cost projects without stopping"
        )

    def test_rule_greedy_threshold_missing_field(self):
        """Test that 'greedy-threshold' errors when threshold field is missing."""
        content = self.create_test_pb_content(
            rule="greedy-threshold", include_threshold=False  # Missing threshold field
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        # Should have error for missing threshold field
        self.assertIn("errors", test_results)
        self.assertIn("missing threshold field", test_results["errors"])

        error = test_results["errors"]["missing threshold field"][1]
        self.assertIn("min_project_score_threshold", error)
        self.assertIn("missing", error.lower())

        print("✓ Test passed: 'greedy-threshold' catches missing threshold field")

    def test_rule_greedy_threshold_with_threshold(self):
        """Test that 'greedy-threshold' works correctly with threshold field."""
        # Threshold: 5
        # All projects have votes >= 5, so all should be considered
        # Budget: 900
        content = self.create_test_pb_content(
            rule="greedy-threshold",
            selected_projects=[1, 2, 3],
            budget=900,
            include_threshold=True,  # min_project_score_threshold=5
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        # Should have no errors
        errors = test_results.get("errors", {})
        self.assertNotIn("greedy rule not followed", errors)
        self.assertNotIn("threshold violation", errors)

        print("✓ Test passed: 'greedy-threshold' works with threshold field")

    def test_rule_greedy_exclusive_mismatch(self):
        """Report differences from greedy as information for an exclusive rule."""
        # Budget: 700
        # Greedy would select: 1 (300), 2 (400)
        # But selecting 1 and 3 instead (simulating exclusive zone logic)
        content = self.create_test_pb_content(
            rule="greedy-exclusive", selected_projects=[1, 3], budget=700
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        self.assertEqual(test_results["outcome"]["status"], "unverified")
        self.assertIn("greedy-exclusive", test_results["outcome"]["reason"])
        self.assertFalse(test_results["warnings"])
        self.assertFalse(test_results["errors"])
        reference = test_results["information"]["standard greedy reference"][1]
        self.assertIn("Additional picks under standard greedy: 2.", reference)
        self.assertIn("Additional picks in the recorded selection: 3.", reference)
        self.assertIn("META.comment", reference)

    def test_rule_greedy_custom_missing_comment(self):
        """Test that 'greedy-custom' warns when comment field is missing."""
        content = self.create_test_pb_content(
            rule="greedy-custom", include_comment=False
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        # Should have warning for missing comment
        self.assertIn("warnings", test_results)
        self.assertIn("missing comment for greedy-custom", test_results["suggestions"])

        warning = test_results["suggestions"]["missing comment for greedy-custom"][1]
        self.assertIn("comment", warning.lower())

        print("✓ Test passed: 'greedy-custom' warns about missing comment")

    def test_rule_greedy_custom_with_comment(self):
        """Refer to the dataset's notes when a custom result differs from greedy."""
        # Budget: 700
        # Greedy would select: 1 (300), 2 (400)
        # But selecting 1 and 3 instead (custom logic)
        content = self.create_test_pb_content(
            rule="greedy-custom",
            selected_projects=[1, 3],
            budget=700,
            include_comment=True,
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        self.assertEqual(test_results["outcome"]["status"], "unverified")
        self.assertIn("greedy-custom", test_results["outcome"]["reason"])
        self.assertFalse(test_results["warnings"])
        self.assertFalse(test_results["errors"])
        reference = test_results["information"]["standard greedy reference"][1]
        self.assertIn("Additional picks under standard greedy: 2.", reference)
        self.assertIn("Additional picks in the recorded selection: 3.", reference)
        self.assertIn("META.comment", reference)

    def test_local_greedy_rules_check_the_declared_threshold(self):
        for rule in ("greedy-custom", "greedy-exclusive"):
            with self.subTest(rule=rule):
                content = self.create_test_pb_content(
                    rule=rule, selected_projects=[1, 3], budget=700, include_threshold=True
                ).replace("min_project_score_threshold;5", "min_project_score_threshold;6")

                report = self.checker.process_files([content])[1]["results"]

                self.assertIn("threshold violation", report["errors"])
                self.assertIn("3", report["errors"]["threshold violation"][1])
                self.assertEqual(report["outcome"]["status"], "unverified")
                self.assertFalse(report["warnings"])
                self.assertIn("standard greedy reference", report["information"])

    def test_threshold_uses_known_selections_when_outcome_is_unverified(self):
        cases = (("unknown", False), ("greedy-custom", True), ("greedy-no-skip", True))
        for rule, missing_selection in cases:
            with self.subTest(rule=rule, missing_selection=missing_selection):
                content = self.create_test_pb_content(
                    rule=rule, selected_projects=[1, 3], budget=700, include_threshold=True
                )
                content = content.replace(
                    "min_project_score_threshold;5", "min_project_score_threshold;6"
                )
                if missing_selection:
                    content = content.replace("2;400;6;Project B;0", "2;400;6;Project B;")

                report = self.checker.process_files([content])[1]["results"]

                self.assertEqual(report["outcome"]["status"], "unverified")
                self.assertEqual(
                    report["errors"]["threshold violation"],
                    {1: "Projects selected below threshold (6): 3"},
                )
                self.assertNotIn("processing error", report["errors"])

    def test_threshold_uses_known_totals_and_keeps_missing_totals_unknown(self):
        content = self.create_test_pb_content(
            rule="greedy-threshold", selected_projects=[1, 3], budget=700,
            include_threshold=True,
        ).replace("min_project_score_threshold;5", "min_project_score_threshold;6")
        for selected in (0, 1):
            with self.subTest(selected=selected):
                incomplete = content.replace(
                    "2;400;6;Project B;0", f"2;400;;Project B;{selected}"
                )

                report = self.checker.process_files([incomplete])[1]["results"]

                self.assertEqual(report["outcome"]["status"], "unverified")
                self.assertEqual(
                    report["errors"]["threshold violation"],
                    {1: "Projects selected below threshold (6): 3"},
                )
                self.assertNotIn("processing error", report["errors"])

    def test_threshold_does_not_treat_special_selection_flags_as_ordinary_winners(self):
        content = self.create_test_pb_content(
            rule="greedy-threshold", selected_projects=[1, 2, 3], budget=700,
            include_threshold=True,
        ).replace("min_project_score_threshold;5", "min_project_score_threshold;6")
        for selected in (2, 3):
            with self.subTest(selected=selected):
                flagged = content.replace(
                    "3;200;5;Project C;1", f"3;200;5;Project C;{selected}"
                )

                report = self.checker.process_files([flagged])[1]["results"]

                self.assertFalse(report["errors"])

    def test_threshold_uses_the_declared_score_when_both_totals_exist(self):
        content = self.create_test_pb_content(
            rule="unknown", selected_projects=[1, 3], budget=700, include_threshold=True
        ).replace("min_project_score_threshold;5", "min_project_score_threshold;6")
        content = content.replace("vote_type;approval", "vote_type;scoring")
        content = content.replace("cost;votes;name", "cost;votes;score;name")
        content = content.replace("300;10;Project A", "300;10;10;Project A")
        content = content.replace("400;6;Project B", "400;6;6;Project B")
        content = content.replace("200;5;Project C", "200;5;10;Project C")
        projects, ballots = content.split("voter_id;vote\n")
        scored_ballots = ["voter_id;vote;points"]
        for ballot in ballots.splitlines():
            choices = ballot.split(";")[1].split(",")
            points = ",".join("2" if project == "3" else "1" for project in choices)
            scored_ballots.append(f"{ballot};{points}")
        content = projects + "\n".join(scored_ballots)

        report = self.checker.process_files([content])[1]["results"]

        self.assertFalse(report["errors"])
        self.assertEqual(report["outcome"]["status"], "unverified")

    def test_rule_greedy_custom_poznan(self):
        """Test that 'greedy-custom' with Poznań unit uses Poznań-specific validation."""
        # Create content with Poznań unit
        content = self.create_test_pb_content(
            rule="greedy-custom",
            unit="Poznań",
            selected_projects=[1, 2],  # Simplified for Poznań
            budget=700,
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        # Poznań validation should be used
        # The specific errors depend on Poznań rule implementation
        # Just verify no crash and processing completes
        self.assertIsNotNone(test_results)

        print("✓ Test passed: 'greedy-custom' with Poznań unit uses Poznań validation")

    def test_rule_greedy_threshold_violation(self):
        """Test that threshold violations are caught."""
        # Projects: 1 (10 votes), 2 (6 votes), 3 (5 votes)
        # Threshold: 5
        # All are >= 5, so should be selected based on greedy
        # But let's create a scenario where we select below threshold
        content = f"""META
key;value
description;Test threshold violation
country;Poland
unit;City
instance;test_instance
num_projects;4
num_votes;12
budget;1000
vote_type;approval
rule;greedy-threshold
date_begin;2024
date_end;2024
min_project_score_threshold;6
comment;#1: Testing threshold
PROJECTS
project_id;cost;votes;name;selected
1;300;10;Project A;1
2;400;6;Project B;1
3;200;4;Project C;1
4;100;3;Project D;0
VOTES
voter_id;vote
1;1,2,3
2;1,2
3;1,3
4;1,2,3
5;1
6;2,3
7;1,2
8;1,3
9;1
10;1
11;2
12;1
"""

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        # Should have threshold violation error
        self.assertIn("errors", test_results)
        self.assertIn("threshold violation", test_results["errors"])

        error = test_results["errors"]["threshold violation"][1]
        self.assertIn("3", error)  # Project 3 is below threshold (4 < 6)

        print("✓ Test passed: threshold violations are caught")

    def test_rule_greedy_exclusive_matches_greedy(self):
        """Test that greedy-exclusive produces no warning when it matches greedy."""
        # Budget: 900
        # Selection matches what greedy would choose
        content = self.create_test_pb_content(
            rule="greedy-exclusive", selected_projects=[1, 2, 3], budget=900
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]
        self.assertEqual(test_results["outcome"]["status"], "unverified")
        self.assertIn(
            "matches the standard greedy reference",
            test_results["information"]["standard greedy reference"][1],
        )

        # Should have no errors and no warnings about mismatch
        warnings = test_results.get("warnings", {})
        self.assertNotIn("greedy-exclusive potential mismatch", warnings)

        errors = test_results.get("errors", {})
        self.assertNotIn("greedy rule not followed", errors)

        print("✓ Test passed: 'greedy-exclusive' matching greedy produces no warning")

    def test_rule_greedy_custom_matches_greedy(self):
        """Test that greedy-custom produces no mismatch warning when it matches greedy."""
        # Budget: 900
        # Selection matches what greedy would choose
        content = self.create_test_pb_content(
            rule="greedy-custom",
            selected_projects=[1, 2, 3],
            budget=900,
            include_comment=True,
        )

        results = self.checker.process_files([content])
        test_results = results[1]["results"]
        self.assertEqual(test_results["outcome"]["status"], "unverified")
        self.assertIn(
            "matches the standard greedy reference",
            test_results["information"]["standard greedy reference"][1],
        )

        # Should have no errors
        errors = test_results.get("errors", {})
        self.assertNotIn("greedy rule not followed", errors)

        # Should not have mismatch warning
        warnings = test_results.get("warnings", {})
        self.assertNotIn("greedy-custom cannot be verified", warnings)

        print(
            "✓ Test passed: 'greedy-custom' matching greedy produces no mismatch warning"
        )

    def test_rule_greedy_with_threshold_parameter(self):
        """Test regular greedy with threshold parameter (from min_project_score_threshold)."""
        # When min_project_score_threshold is present, it should be used even with regular greedy
        content = f"""META
key;value
description;Test greedy with threshold
country;Poland
unit;City
instance;test_instance
num_projects;3
num_votes;12
budget;900
vote_type;approval
rule;greedy
date_begin;2024
date_end;2024
min_project_score_threshold;6
comment;#1: Testing threshold
PROJECTS
project_id;cost;votes;name;selected
1;300;10;Project A;1
2;400;6;Project B;1
3;200;5;Project C;0
VOTES
voter_id;vote
1;1,2,3
2;1,2
3;1,3
4;1,2,3
5;1
6;2,3
7;1,2
8;1,3
9;1
10;1
11;2
12;1
"""

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        # Project 3 has 5 votes, below threshold of 6, so shouldn't be selected
        # This should be correct according to greedy with threshold
        errors = test_results.get("errors", {})
        self.assertNotIn("greedy rule not followed", errors)
        self.assertNotIn("threshold violation", errors)

        print("✓ Test passed: greedy respects threshold parameter")

    def test_rule_no_selected_field(self):
        """Test that missing 'selected' produces a warning and skips rule validation."""
        # Create content without selected field in projects
        content = f"""META
key;value
description;Test without selected field
country;Poland
unit;City
instance;test_instance
num_projects;3
num_votes;12
budget;900
vote_type;approval
rule;greedy
date_begin;2024
date_end;2024
comment;#1: Testing no selected field
PROJECTS
project_id;cost;votes;name
1;300;10;Project A
2;400;6;Project B
3;200;5;Project C
VOTES
voter_id;vote
1;1,2,3
2;1,2
3;1,3
4;1,2,3
5;1
6;2,3
7;1,2
8;1,3
9;1
10;1
11;2
12;1
"""

        results = self.checker.process_files([content])
        test_results = results[1]["results"]

        # Should have no rule validation errors since rule validation is skipped
        errors = test_results.get("errors", {})
        self.assertNotIn("greedy rule not followed", errors)

        self.assertEqual(test_results["outcome"]["status"], "unverified")
        self.assertIn("selected", test_results["outcome"]["reason"])
        self.assertNotIn("missing selected field in projects", test_results["warnings"])


if __name__ == "__main__":
    unittest.main()
