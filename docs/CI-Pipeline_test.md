# Continuous Integration & Quality Assurance

To ensure data pipeline stability and prevent breaking changes from reaching production, we implemented an automated testing pipeline using **GitHub Actions** and **pytest**.

---

## Pipeline Setup

We configured a GitHub Actions workflow (`.github/workflows/dq-checks.yml`) that triggers automatically on every push or Pull Request targeting the `dev` branch.

### Key Components

- **Unit & Data Quality Tests:** Executes automated unit tests (`pytest`) covering data quality checks (e.g., verifying null checks, duplicate claim detection, and negative value checks).
- **Automated CI Checks:** Runs checks against pull requests to validate code before merging.
- **Branch Protection Rules:** Configured GitHub branch protection rules on `dev` to enforce quality gates—requiring all status checks to pass before merging is permitted.

---

## Challenge & Resolution

### 1. Issue: Missing Test Directory (`pytest` Failure)

**Problem:** During the initial CI run on a feature branch (`feature/ci-test`), the pipeline failed with the error:

```text
ERROR: file or directory not found: tests/
```

**Root Cause:** The GitHub Actions workflow was configured to execute tests looking for a root `tests/` directory, whereas test files were located under `sql/queies/tests/`.

**Resolution:**

- Updated the `pytest` path in the workflow file to target the correct folder structure (`sql/queies/tests/`).
- Merged the updated configuration into the feature branch (`feature/ci-test`) and re-pushed.

---

## Verifying Quality Gates (CI Gating Test)

To verify that the CI pipeline acts as an effective quality gate rather than just a passive check:

- **Failure Simulation:** Intentionally modified a test assertion in `test_data_quality_checks.py` (`assert failed_count == 999`) and pushed to `feature/ci-test`.
- **Result:** The CI pipeline successfully caught the assertion failure, marked the PR check as **Red (Failed)**, and blocked the merge.
- **Restoration:** Reverted the assertion to its correct expected value (`assert failed_count == 0`), pushed the update, and confirmed the check turned **Green (Passed)**.

---

## Outcome

With the passing tests and active branch protection rules, the `feature/ci-test` branch was safely merged into `dev`, establishing a reliable, automated governance framework for future pipeline enhancements.