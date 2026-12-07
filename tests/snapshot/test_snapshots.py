"""
Snapshot tests: the CLI must write the same outputs as the reference
implementation (main) did for the same inputs.

The expected outputs in snapshots/ were made by make_snapshots.py; the ref
they came from is recorded in snapshots/SOURCE.
"""

import pytest
from click.testing import CliRunner

from cases import (
    CASES,
    INPUT_DIR,
    SNAPSHOT_DIR,
    assert_same_output,
    cli_args,
    output_files,
)

from ipccar5.cli import main


@pytest.mark.parametrize("case", CASES)
def test_matches_snapshot(case, tmp_path):
    result = CliRunner().invoke(main, cli_args(case, INPUT_DIR, tmp_path))
    assert result.exit_code == 0, result.output

    for fname in output_files(case):
        assert_same_output(tmp_path / fname, SNAPSHOT_DIR / fname)
