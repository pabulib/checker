# Pabulib (.pb) format file: Checker

A Python library for validating files in the .pb (Pabulib) format, ensuring compliance with the standards described at pabulib.org/format.

## Installation

### From PyPI
```bash
pip install pabulib-checker
```

### From GitHub
```bash
pip install git+https://github.com/pabulib/checker.git
```

### From Local Source
```bash
# Clone the repository
git clone https://github.com/pabulib/checker.git
cd checker

# Install in editable mode
pip install -e .

# Or build and install the wheel
python -m build
pip install dist/pabulib_checker-0.3.1-py3-none-any.whl
```

## Dependencies

This package automatically installs the following dependencies:
- `pycountry>=24.6.1` - For country code validation


## Overview
The `Checker` is a utility for processing and validating `.pb` files. It performs a wide range of checks to ensure data consistency across `meta`, `projects`, and `votes` sections. We are very open for any code suggestions / changes.

### Field Rename Note
As of April 2026, the `PROJECTS` field `target` has been renamed to `beneficiaries`, because `target` is ambiguous in this context.
The checker treats `target` as invalid and reports an explicit migration error asking you to update legacy files to `beneficiaries`.

---

## Features
### Key Functions
- **Budget Validation:** Ensures that project costs align with the defined budget and checks for overages.
- **Vote and Project Count Validation:** Cross-verifies counts in metadata against actual data.
- **Vote Length Validation:** Validates that each voter’s submissions comply with minimum and maximum limits.
- **Duplicate Votes Detection:** Identifies repeated votes within individual submissions.
- **Project Selection Validation:** Ensures compliance with defined selection rules, such as Poznań or greedy algorithms.
- **Field Structure Validation:** Verifies field presence, order, types, and constraints in metadata, projects, and votes.
- **Date Range Validation:** Checks that metadata contains a valid date range.

---

## Results Structure
The results from the validation process include three main sections:

### 1. **Metadata**
Tracks the overall processing statistics:
- `processed`: Total number of files processed.
- `valid`: Count of valid files.
- `invalid`: Count of invalid files.

### 2. **Summary**
Provides aggregated issue counts by type for all processed files. Example:
```json
{
  "empty lines": 3,
  "comma in float!": 2,
  "budget exceeded": 1
}
```

### 3. **File Results**
Details the outcomes for each processed file. Includes:
- `webpage_name`: Generated name based on metadata.
- `results`:
  - `errors` for invalid data and `warnings` for possible data issues.
  - `suggestions` for specific improvements to formatting, metadata, or documentation.
  - `information` for observations such as an exclusion marker or a tally that agrees on zero. These observations do not affect validity or warning counts.
  - `outcome.status` records whether the Checker reproduced the selected projects from the data and declared rule. It can be `verified`, `unverified` (such as a missing `selected` column or an unsupported custom rule), `mismatch`, or `not_checked`. Use `outcome.reason` to explain the status when provided. File validity still depends on errors. A project with `selected=1` and a recorded score or vote count below `min_project_score_threshold` is an error even if the outcome is unverified.

### Example Output
#### Valid File
```json
{
  "metadata": {
    "processed": 1,
    "valid": 1,
    "invalid": 0
  },
  "summary": {},
  "file1": {
    "webpage_name": "Country_Unit_Instance_Subunit",
    "results": "File looks correct!"
  }
}
```

#### Invalid File
```json
{
  "metadata": {
    "processed": 1,
    "valid": 0,
    "invalid": 1
  },
  "summary": {
    "empty lines": 1,
    "comma in float!": 1
  },
  "file1": {
    "webpage_name": "Country_Unit_Instance_Subunit",
    "results": {
      "errors": {
        "empty lines": {
          1: "contains empty lines at: [10, 20]"
        },
        "comma in float!": {
          1: "in budget"
        }
      },
      "warnings": {
        "wrong projects fields order": {
          1: "projects wrong fields order: ['cost', 'name', 'selected']."
        }
      }
    }
  }
}
```

---

## Possible Issues
### Errors
Critical issues that need to be fixed:
- **Empty Lines:** `contains empty lines at: [line_numbers]`
- **Comma in Float:** `comma in float value at {field}`
- **Project with No Cost:** `project: {project_id} has no cost!`
- **Single Project Exceeded Whole Budget:** `project {project_id} has exceeded the whole budget!`
- **Funded Project with an Artificial Cost:** `999999999` represents exclusion from funding. A project with this cost and a funded `selected` value is an error.
- **Budget Exceeded:** `Budget exceeded by selected projects`
- **Fully Funded Flag Discrepancy:** `fully_funded flag different than 1!`
- **Unused Budget:** `Unused budget could fund project: {project_id}`
- **Different Number of Votes:** `votes number in META: {meta_votes} vs counted from file: {file_votes}`
- **Different Number of Projects:** `projects number in META: {meta_projects} vs counted from file: {file_projects}`
- **Vote with Duplicated Projects:** `duplicated projects in a vote: {voter_id}`
- **Whitespace Around List Separators:** Comma-separated fields in META, PROJECTS, and VOTES must use `a,b,c`, not `a, b, c`, because some PB-format consumers treat the whitespace as part of the value. Vote lists retain the dedicated `whitespace around vote separator` error.
- **Leading or Trailing Cell Whitespace:** Structural values, headers, IDs, and data cells cannot contain whitespace that would be silently removed while parsing.
- **Vote Length Exceeded:** `Voter ID: {voter_id}, max vote length exceeded`
- **Vote Length Too Short:** `Voter ID: {voter_id}, min vote length not met`
- **Different Values in Votes:** `file votes vs counted votes mismatch for project: {project_id}`
- **Different Values in Scores:** `file scores vs counted scores mismatch for project: {project_id}`
- **No Votes or Scores in Projects:** `No votes or scores found in PROJECTS section`
- **Invalid Field Value:** `field '{field_name}' has invalid value`
- **Negative Age:** Age values must be non-negative. Missing ages may be left blank.

### Warnings
Non-critical issues that should be reviewed:
- **Unusually High Age:** An exact age, the upper end of an age bucket, or the start of a threshold bucket (e.g. `75+`) exceeds 122 years.
- **Poznań Rule Not Followed:** `Projects not selected but should be: {project_ids}`
- **Ballot Limit Discrepancies:** A ballot can have a cost above the declared limit or a points total below the declared minimum.

### Suggestions
- **Field Order:** Use the field order described in the PB format.
- **Single-Choice Approval:** Consider `choose-1` when approval voters must select exactly one project.

### Information
- **Artificial Project Cost:** `999999999` marks an excluded project.
- **Consistent Zero Votes:** The recorded project tally and the ballots both give zero votes.
- **Unused Limits and Labels:** The ballots may use fewer choices than allowed, and declared metadata may include labels absent from the data.

---

## How to Use
### Installation
1. Ensure all dependencies are installed:
   - Python 3.8+
   - Required modules: 
        - `pycountry`
    ```bash
    pip install -r requirements.txt
    ```
   
   Install as a python package directly from github:
    ```
    pip install git+https://github.com/pabulib/checker.git
    ```

### To reinstall it (to get newest pushed code)
```bash
pip uninstall -y pabulib 
pip install git+https://github.com/pabulib/checker.git
```


### Usage
1. **Import the `Checker` class:**
    ```python
    from pabulib.checker import Checker
    ```

2. **Instantiate the `Checker` class:**
   ```python
   checker = Checker()
   ```

3. **Process Files:**
You can use `process_files` method which takes a list of path to files or their contents.
   ```python
   files = ["path/to/file1.pb", "raw content of file2"]
   results = checker.process_files(files)
   ```

4. **Get the results:** ATM results is a python dict
    ```python
    import json

    # for a summary, errors accross all files
    print(json.dumps(results["summary"], indent=4))

    # processing metadata, how many files were processed etc
    print(json.dumps(results["metadata"], indent=4)) 


    print(results) # to get details.
    # for example
    print(results[<file_name>])
    ```

---

### Running Example Files

You can process example `.pb` files using the script `examples/run_examples.py`. This script demonstrates how to use the `Checker` to validate files.

1. Example files are located in the `examples/` directory:
   - `example_valid.pb`: A valid `.pb` file.
   - `example_invalid.pb`: A `.pb` file containing errors.

2. Run the script:

```bash
python examples/run_examples.py
```

3. The results for both valid and invalid files will be printed in JSON format.

---

## Customization
To add new validation rules or checks:
1. Define a new method in the `Checker` class.
2. Integrate it into the `run_checks` method for sequential execution.

---

## Development

### Setting up for Development
```bash
# Clone the repository
git clone https://github.com/pabulib/checker.git
cd checker

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install development dependencies
pip install -r requirements-dev.txt
pip install -e .
```

### Running Tests
```bash
pytest tests/ -v
```

### Deploying to PyPI

For automated deployment, you can use the included `deploy.py` script with API tokens:

1. **Get your PyPI API token:**
   - Go to https://pypi.org/manage/account/token/
   - Create a new API token with appropriate scope
   - Copy the token (starts with `pypi-`)

2. **Set up environment variables:**
   ```bash
   # Option 1: Create a .env file (recommended)
   cp .env.example .env
   # Edit .env and add your tokens:
   # PYPI_API_TOKEN=pypi-your-token-here
   # TEST_PYPI_API_TOKEN=pypi-your-test-token-here

   # Option 2: Export environment variables
   export PYPI_API_TOKEN=pypi-your-token-here
   export TEST_PYPI_API_TOKEN=pypi-your-test-token-here
   ```

3. **Deploy to TestPyPI (recommended first):**
   ```bash
   python deploy.py --test
   ```

4. **Deploy to PyPI:**
   ```bash
   python deploy.py
   ```

**Deployment script options:**
- `--test`: Deploy to TestPyPI instead of PyPI
- `--skip-build`: Skip building and use existing dist/ files

### Manual Deployment (Alternative)
If you prefer manual deployment:

```bash
# Install build tools
pip install build twine

# Clean and build
rm -rf dist/ build/ *.egg-info
python -m build

# Check package
twine check dist/*

# Upload to TestPyPI
twine upload --repository testpypi dist/*

# Upload to PyPI
twine upload dist/*
```

---

## Additional Information
For detailed examples or advanced usage, refer to the comments in the source code.

---

## Changelog

### Version 0.3.1 (2025-12-08)
- **🐛 Fixed Empty Line Validation:** The checker now correctly ignores a single trailing empty line in files, preventing false positive warnings.

### Version 0.2.0 (2025-10-30)
**Major Improvements:**

- **🔧 Consolidated Unused Budget Error Messages:** Instead of showing separate error messages for each project that could be funded with unused budget, now shows a single consolidated message listing all fundable projects (e.g., "projects 565, 480, 487 can be funded but are not selected")

- **📋 Enhanced Validation Error Messages:** All validation errors now include the list of valid options when validation fails:
  - `invalid rule 'quota greedy'. Valid options are: greedy, unknown, equalshares, equalshares-comparison, equalshares/add1, equalshares/add1-comparison`
  - `invalid vote_type 'invalid_type'. Valid options are: ordinal, approval, cumulative, choose-1`
  - `invalid selected value '5'. Valid options are: 0, 1, 2, 3`
  - `invalid sex value 'Invalid'. Valid options are: M, F, O`
  - `invalid voting_method 'invalid_method'. Valid options are: internet, paper`
  - `invalid fully_funded value '2'. Valid options are: 1`

**Benefits:**
- Reduced error message noise and improved readability
- Users can immediately see what values are valid for each field
- Better user experience when fixing validation issues

### Version 0.1.1
- Initial release with basic validation functionality
