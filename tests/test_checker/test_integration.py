import unittest
from copy import deepcopy
from pathlib import Path

from pabulib.checker import Checker


class TestCheckerIntegration(unittest.TestCase):

    def setUp(self):
        """
        Set up a Checker instance with initial values.
        """
        self.checker = Checker()
        self.correct_content = """META
        key;value
        description;desc
        country;Poland
        unit;TestUnit
        instance;TestInstance
        num_projects;2
        num_votes;3
        budget;500
        vote_type;approval
        rule;greedy
        date_begin;01.01.2024
        date_end;31.01.2024
        PROJECTS
        project_id;cost;votes;name;selected
        1;500;2;Project1;1
        2;300;2;Project2;0
        VOTES
        voter_id;vote;sex
        voter1;1,2;M
        voter2;1;F
        voter3;2;F
        """.replace(
            " ", ""
        )
        self.project_root = Path(__file__).resolve().parents[2]

    def test_integration_valid_file(self):
        """
        Test a complete valid file to ensure no errors are logged.
        """
        results = self.checker.process_files([self.correct_content])
        # Validate that the file has no errors
        self.assertEqual(
            results["metadata"]["valid"], 1, "Valid file incorrectly marked as invalid."
        )
        self.assertEqual(
            results["metadata"]["invalid"], 0, "Invalid files count should be zero."
        )

    def test_integration_invalid_field_values(self):
        """
        Test a invalid file to ensure no errors are logged.
        (wrong end date, project with no cost, and sex X)
        """
        incorrect_content = deepcopy(self.correct_content)
        incorrect_content = incorrect_content.replace(
            "date_end;31.01.2024", "date_end;321213"
        )
        incorrect_content = incorrect_content.replace(
            "1;500;2;Project1;1", "1;0;2;Project1;1"
        )
        incorrect_content = incorrect_content.replace("voter3;2;F", "voter3;2;X")

        results = self.checker.process_files([incorrect_content])
        # Validate that the file has errors
        self.assertEqual(
            results["metadata"]["invalid"], 1, "Invalid file not marked as such."
        )
        errors = results[1]["results"]["errors"]
        self.assertIn(
            "invalid meta field value",
            errors,
            "Invalid datatype error not logged.",
        )
        self.assertIn("project with no cost", errors, "Project cost error not logged.")
        self.assertIn(
            "invalid votes field value", errors, "Votes cost error not logged."
        )

    def test_greedy_with_threshold(self):
        """
        Greedy rule with threshold:
        - First: correct (project 1 selected, votes = 3, above threshold).
        - Second: incorrect (project 1 selected, but votes = 2 → below threshold).
        """
        content = """META
        key;value
        description;desc
        country;Poland
        unit;TestUnit
        instance;TestInstance
        num_projects;2
        num_votes;3
        budget;500
        vote_type;approval
        rule;greedy-threshold
        date_begin;01.01.2024
        date_end;31.01.2024
        min_project_score_threshold;3
        PROJECTS
        project_id;cost;votes;name;selected
        1;500;3;Project1;1
        2;300;1;Project2;0
        VOTES
        voter_id;vote;sex
        voter1;1;M
        voter2;1;F
        voter3;1,2;F
        """.replace(
            " ", ""
        )
        results = self.checker.process_files([content])
        self.assertEqual(results["metadata"]["invalid"], 0)

        # Now test incorrect: Project 1 has only 2 voters → votes should be 2
        incorrect = content.replace("1;500;3;Project1;1", "1;500;2;Project1;1")
        incorrect = incorrect.replace("voter1;1;M", "voter1;;M")  # Remove one vote
        results = self.checker.process_files([incorrect])
        self.assertEqual(results["metadata"]["invalid"], 1)
        self.assertIn("threshold violation", results[1]["results"]["errors"])

    def test_budget_that_covers_all_projects_with_a_support_threshold(self):
        content = (
            self.correct_content.replace("budget;500", "budget;800")
            .replace("rule;greedy\n", "rule;greedy-threshold\n")
            .replace("PROJECTS\n", "min_project_score_threshold;{threshold}\nPROJECTS\n")
            .replace("1;500;2;Project1", "1;500;3;Project1")
            .replace("2;300;2;Project2;0", "2;300;1;Project2;{selected}")
            .replace("voter3;2;F", "voter3;1;F")
        )

        cases = [
            (2, 0, None),
            (1, 1, None),
            (1, 0, "unused budget"),
            (0, 1, "all projects funded"),
        ]
        for threshold, selected, expected_error in cases:
            with self.subTest(threshold=threshold, selected=selected):
                result = Checker().process_files(
                    [content.format(threshold=threshold, selected=selected)]
                )
                errors = result[1]["results"]["errors"]
                if expected_error is None:
                    self.assertFalse(errors)
                else:
                    self.assertIn(expected_error, errors)
                if threshold > 0:
                    self.assertNotIn("all projects funded", errors)

    def test_greedy_without_threshold(self):
        """
        Greedy rule without threshold:
        - First: correct selection (Project 1 has highest votes and fits budget).
        - Second: incorrect selection (Project 2 selected instead of Project 1).
        """
        content = """META
        key;value
        description;desc
        country;Poland
        unit;TestUnit
        instance;TestInstance
        num_projects;2
        num_votes;3
        budget;500
        vote_type;approval
        rule;greedy
        date_begin;01.01.2024
        date_end;31.01.2024
        PROJECTS
        project_id;cost;votes;name;selected
        1;500;3;Project1;1
        2;300;1;Project2;0
        VOTES
        voter_id;vote;sex
        voter1;1;M
        voter2;1;F
        voter3;1,2;F
        """.replace(
            " ", ""
        )
        results = self.checker.process_files([content])
        self.assertEqual(results["metadata"]["invalid"], 0)

        # Now simulate incorrect selection (Project 1 should have been picked, but Project 2 is marked selected)
        incorrect = content.replace("1;500;3;Project1;1", "1;500;3;Project1;0")
        incorrect = incorrect.replace("2;300;1;Project2;0", "2;300;1;Project2;1")
        results = self.checker.process_files([incorrect])
        self.assertEqual(results["metadata"]["invalid"], 1)
        self.assertIn("greedy rule not followed", results[1]["results"]["errors"])

    def test_greedy_threshold_vs_no_threshold(self):
        """
        Greedy rule behavior with and without threshold:
        - With threshold (3): only project 1 (votes=3) should be selected.
        - Without threshold: both projects should be selected (budget allows).
        """
        base_content = """META
        key;value
        description;desc
        country;Poland
        unit;TestUnit
        instance;TestInstance
        num_projects;3
        num_votes;3
        budget;800
        vote_type;approval
        rule;greedy-threshold
        date_begin;01.01.2024
        date_end;31.01.2024
        {threshold_line}
        PROJECTS
        project_id;cost;votes;name;selected
        1;500;3;Project1;1
        2;300;2;Project2;{selected_2}
        3;200;1;Project3;0
        VOTES
        voter_id;vote;sex
        voter1;1;M
        voter2;1,2;F
        voter3;1,2,3;F
        """.replace(
            " ", ""
        )

        # ---- CASE 1: With threshold → only project 1 selected ----
        with_threshold = base_content.format(
            threshold_line="min_project_score_threshold;3", selected_2="0"
        )
        results = self.checker.process_files([with_threshold])
        self.assertEqual(results["metadata"]["invalid"], 0)

        # ---- CASE 2: Without threshold → both projects selected ----
        without_threshold = base_content.format(
            threshold_line="min_project_score_threshold;0", selected_2="1"
        )
        results = self.checker.process_files([without_threshold])
        self.assertEqual(results["metadata"]["invalid"], 0)

        # ---- CASE 3: ERROR — With threshold, but project 2 selected anyway ----
        incorrect_with_threshold = base_content.format(
            threshold_line="min_project_score_threshold;3", selected_2="1"
        )
        results = self.checker.process_files([incorrect_with_threshold])
        self.assertEqual(results["metadata"]["invalid"], 1)
        self.assertIn("threshold violation", results[1]["results"]["errors"])

    def test_poznan_selected_value_3_is_treated_as_funded(self):
        """
        Poznań's custom rule allows selected=3 for projects funded from
        additional reserve funds. These archived fixtures should therefore
        pass the Poznań-specific selection check.
        """
        files = [
            str(
                self.project_root
                / "Poland_Poznan_2023_1_-_Nowe_Winogrady_Ponoc_Nowe_Winogrady_Poudnie_Nowe_Winogrady_Wschod_Stare_Winogrady.pb"
            ),
            str(
                self.project_root
                / "Poland_Poznan_2023_5_-_Grunwald_Ponoc_Grunwald_Poudnie_Stary_Grunwald.pb"
            ),
        ]

        results = self.checker.process_files(files)

        for file_path in files:
            file_key = Path(file_path).stem
            file_results = results[file_key]["results"]
            self.assertNotIn("poznan rule not followed", file_results["errors"])

    def test_integration_invalid_project_ids_in_votes(self):
        """
        Integration test to verify that votes for non-existent projects are detected.
        """
        invalid_content = """META
        key;value
        description;Test invalid project IDs
        country;Poland
        unit;TestUnit
        instance;TestInvalid
        num_projects;3
        num_votes;4
        budget;1000
        vote_type;approval
        rule;greedy
        date_begin;01.01.2024
        date_end;31.01.2024
        PROJECTS
        project_id;cost;votes;name
        1;100;2;Project1
        2;200;1;Project2
        3;300;1;Project3
        VOTES
        voter_id;vote
        voter1;1,2
        voter2;2,999
        voter3;1,3
        voter4;777,888
        """.replace(
            " ", ""
        )

        results = self.checker.process_files([invalid_content])

        # Should be marked as invalid
        self.assertEqual(
            results["metadata"]["invalid"],
            1,
            "File with invalid project IDs should be marked invalid.",
        )

        # Check that the specific error is present
        file_results = results[1]["results"]
        self.assertIn(
            "vote for non-existent project",
            file_results["errors"],
            "Should detect votes for non-existent projects",
        )

        # Verify we caught all 3 invalid project IDs (999, 777, 888)
        invalid_votes_errors = file_results["errors"]["vote for non-existent project"]
        self.assertEqual(
            len(invalid_votes_errors),
            3,
            "Should have 3 errors for the 3 non-existent projects (999, 777, 888)",
        )

        # Verify the error messages contain the expected project IDs
        error_messages = " ".join(str(v) for v in invalid_votes_errors.values())
        self.assertIn("999", error_messages, "Should mention project ID 999")
        self.assertIn("777", error_messages, "Should mention project ID 777")
        self.assertIn("888", error_messages, "Should mention project ID 888")

    def test_integration_age_buckets_and_integers(self):
        """
        Integration test to verify that age can be both integer and age bucket format.
        """
        content_with_age_buckets = """META
        key;value
        description;Test age bucket support
        country;Poland
        unit;TestUnit
        instance;TestAge
        num_projects;2
        num_votes;5
        budget;1000
        vote_type;approval
        rule;greedy
        date_begin;01.01.2024
        date_end;31.01.2024
        PROJECTS
        project_id;cost;votes;name;selected
        1;100;4;Project1;1
        2;200;3;Project2;0
        VOTES
        voter_id;vote;age;sex
        voter1;1;27;M
        voter2;1,2;40-59;F
        voter3;2;18-25;O
        voter4;1;0;M
        voter5;1,2;65-99;F
        """.replace(
            " ", ""
        )

        results = self.checker.process_files([content_with_age_buckets])

        # Check that no age-related errors are present
        # (file might be invalid for other reasons, but age format should be accepted)
        file_results = results[1]["results"]
        if "errors" in file_results:
            age_errors = {
                k: v for k, v in file_results["errors"].items() if "age" in k.lower()
            }
            self.assertEqual(
                len(age_errors),
                0,
                f"Should not have age-related errors but got: {age_errors}",
            )

        # Verify that age buckets (40-59, 18-25, 65-99) were accepted without errors
        # This is the key test - ensuring both integer ages (27, 0) and bucket formats work

    def test_integration_age_bounds(self):
        cases = [
            ("", 0, 0),
            ("0", 0, 0),
            ("122", 0, 0),
            ("123", 0, 1),
            ("224", 0, 1),
            ("100-122", 0, 0),
            ("100-123", 0, 1),
            ("123-140", 0, 1),
            ("-144", 1, 0),
            ("-1-5", 1, 0),
            ("100-99", 1, 0),
            ("75+", 0, 0),
            ("123+", 0, 1),
        ]
        for age, expected_errors, expected_warnings in cases:
            with self.subTest(age=age):
                content = self.correct_content.replace(
                    "voter_id;vote;sex", "voter_id;vote;age;sex"
                ).replace("voter1;1,2;M", f"voter1;1,2;{age};M").replace(
                    "voter2;1;F", "voter2;1;0;F"
                ).replace("voter3;2;F", "voter3;2;;F")
                results = Checker().process_files([content])
                report = results[1]["results"]
                if isinstance(report, str):
                    report = {}
                errors = report.get("errors", {}).get("invalid votes field value", {})
                warnings = report.get("warnings", {}).get("unusually high age", {})
                self.assertEqual(len(errors), expected_errors)
                self.assertEqual(len(warnings), expected_warnings)
                self.assertEqual(results["metadata"]["invalid"], expected_errors)

    def test_greedy_with_threshold_should_use_greedy_threshold_rule(self):
        """
        Test that when min_project_score_threshold exists with rule 'greedy',
        an error is raised indicating it should be 'greedy-threshold' instead.
        """
        content = """META
        key;value
        description;desc
        country;Poland
        unit;TestUnit
        instance;TestInstance
        num_projects;2
        num_votes;3
        budget;500
        vote_type;approval
        rule;greedy
        date_begin;01.01.2024
        date_end;31.01.2024
        min_project_score_threshold;3
        PROJECTS
        project_id;cost;votes;name;selected
        1;500;3;Project1;1
        2;300;1;Project2;0
        VOTES
        voter_id;vote;sex
        voter1;1;M
        voter2;1;F
        voter3;1,2;F
        """.replace(
            " ", ""
        )

        results = self.checker.process_files([content])

        # Should be marked as invalid
        self.assertEqual(
            results["metadata"]["invalid"],
            1,
            "File with greedy rule and threshold field should be marked invalid.",
        )

        # Check that the specific error is present
        file_results = results[1]["results"]
        self.assertIn(
            "incorrect rule with threshold",
            file_results["errors"],
            "Should detect that greedy-threshold should be used instead of greedy",
        )

        # Verify error message mentions both greedy and greedy-threshold
        error_messages = str(file_results["errors"]["incorrect rule with threshold"])
        self.assertIn("greedy", error_messages.lower(), "Error should mention 'greedy'")
        self.assertIn(
            "greedy-threshold",
            error_messages.lower(),
            "Error should mention 'greedy-threshold'",
        )


if __name__ == "__main__":
    unittest.main()
