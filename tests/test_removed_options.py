"""
Options removed in 0.2.0, when localization moved to grd-fingerprint, stop the
run with an error that explains the change, rather than Click's generic
"No such option".
"""

import pytest
from click.testing import CliRunner

from ipccar5.cli import main

REMOVED = {
    "glaciers": [
        "--location-file",
        "--fingerprint-dir",
        "--chunksize",
        "--local-output-file",
    ],
    "icesheets": [
        "--location-file",
        "--fingerprint-dir",
        "--chunksize",
        "--local-gis-output-file",
        "--local-ais-output-file",
        "--local-wais-output-file",
        "--local-eais-output-file",
    ],
}
CASES = [
    (command, option) for command, options in REMOVED.items() for option in options
]


@pytest.mark.parametrize("command, option", CASES)
def test_removed_option_explains_change(command, option):
    result = CliRunner().invoke(main, [command, option, "x"])

    assert result.exit_code == 2
    assert f"{option} was removed in ipccar5 0.2.0" in result.output
    assert "grd-fingerprint" in result.output
    assert "ipccar5:0.1.3" in result.output


@pytest.mark.parametrize("command", REMOVED)
def test_removed_options_hidden_from_help(command):
    result = CliRunner().invoke(main, [command, "--help"])

    assert result.exit_code == 0
    for option in REMOVED[command]:
        assert option not in result.output
