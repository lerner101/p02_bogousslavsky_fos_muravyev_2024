"""Keep analysis parameters fixed and load machine settings from the project environment."""

import sys
from datetime import datetime
from pathlib import Path
from platform import system

from decouple import Config, RepositoryEnv, RepositoryEmpty

BASE_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = BASE_DIR / ".env"
_config = Config(RepositoryEnv(str(ENV_FILE)) if ENV_FILE.is_file() else RepositoryEmpty())


def find_all_caps_cli_vars(argv=sys.argv):
    """Find all command line arguments that are all caps.

    Find all command line arguments that are all caps and defined
    with a long option, for example, --DATA_DIR or --MANUAL_DATA_DIR.
    When that option is found, the value of the option is returned.

    For example, if the command line is:
    ```
    python settings.py --DATA_DIR=/path/to/data --MANUAL_DATA_DIR=/path/to/manual_data
    ```
    Then the function will return:
    ```
    {'DATA_DIR': '/path/to/data', 'MANUAL_DATA_DIR': '/path/to/manual_data'}
    ```

    For example:
    ```
    >>> argv = [
        '/opt/homebrew/Caskroom/mambaforge/base/envs/ftsf/lib/python3.12/site-packages/ipykernel_launcher.py',
        '--f=/Users/jbejarano/Library/Jupyter/runtime/kernel-v37ea18e94713e364855d5610175b766ee99909eab.json',
        '--DATA_DIR=/path/to/data',
        '--MANUAL_DATA_DIR=/path/to/manual_data'
    ]
    >>> cli_vars = find_all_caps_cli_vars(argv)
    >>> cli_vars
    {'DATA_DIR': '/path/to/data', 'MANUAL_DATA_DIR': '/path/to/manual_data'}
    ```
    """
    result = {}
    i = 0
    while i < len(argv):
        arg = argv[i]
        # Handle --VAR=value format
        if arg.startswith("--") and "=" in arg and arg[2:].split("=")[0].isupper():
            var_name, value = arg[2:].split("=", 1)
            result[var_name] = value
        # Handle --VAR value format (where value is the next argument)
        elif arg.startswith("--") and arg[2:].isupper() and i + 1 < len(argv):
            var_name = arg[2:]
            value = argv[i + 1]
            # Only use this value if it doesn't look like another option
            if not value.startswith("--"):
                result[var_name] = value
                i += 1  # Skip the next argument since we used it as a value
        i += 1
    return result


cli_vars = find_all_caps_cli_vars()

########################################################
## Define defaults
########################################################
defaults = {}

# Absolute path to root directory of the project
if "BASE_DIR" in cli_vars:
    defaults["BASE_DIR"] = Path(cli_vars["BASE_DIR"])
else:
    defaults["BASE_DIR"] = Path(__file__).absolute().parent.parent


# OS type
def get_os():
    """Map the host operating system to the template’s platform categories."""
    os_name = system()
    if os_name == "Windows":
        return "windows"
    elif os_name == "Darwin":
        return "nix"
    elif os_name == "Linux":
        return "nix"
    else:
        return "unknown"


if "OS_TYPE" in cli_vars:
    defaults["OS_TYPE"] = cli_vars["OS_TYPE"]
else:
    defaults["OS_TYPE"] = get_os()


## Stata executable
def get_stata_exe():
    """Get the name of the Stata executable based on the OS type."""
    if defaults["OS_TYPE"] == "windows":
        return "StataMP-64.exe"
    elif defaults["OS_TYPE"] == "nix":
        return "stata-mp"
    else:
        raise ValueError("Unknown OS type")


if "STATA_EXE" in cli_vars:
    defaults["STATA_EXE"] = cli_vars["STATA_EXE"]
else:
    defaults["STATA_EXE"] = get_stata_exe()

# Analysis dates and label rules are fixed for each commit.
START_DATE = datetime(2005, 1, 1)
WARMUP_START_DATE = datetime(2004, 1, 1)
PAPER_END_DATE = datetime(2019, 7, 31)
END_DATE = datetime(2019, 12, 31)
# Post-publication update: the authors' extended ITI release ends in December 2024.
# UPDATE_WARMUP_START_DATE gives the panel a year of history for lagged controls.
UPDATE_WARMUP_START_DATE = datetime(2019, 1, 1)
UPDATE_START_DATE = datetime(2020, 1, 1)
UPDATE_END_DATE = datetime(2024, 12, 31)

# Paper Sections 1–2 and 4.1, footnote 5, and the 1994–2018 training sample.
ANALYSIS_SETTINGS = {
    "START_DATE": START_DATE,
    "WARMUP_START_DATE": WARMUP_START_DATE,
    "PAPER_END_DATE": PAPER_END_DATE,
    "END_DATE": END_DATE,
    "UPDATE_WARMUP_START_DATE": UPDATE_WARMUP_START_DATE,
    "UPDATE_START_DATE": UPDATE_START_DATE,
    "UPDATE_END_DATE": UPDATE_END_DATE,
    "WINDOW_CALENDAR_DAYS": 60,
    "IMPATIENT_CALENDAR_DAYS": 20,
    "MIN_PRICE": 5.0,
    "MIN_MCAP": 100e6,
    "PAPER_13D_LAST_YEAR": 2018,
}


## File paths
def if_relative_make_abs(path):
    """If a relative path is given, make it absolute, assuming
    that it is relative to the project root directory (BASE_DIR)

    Example
    -------
    ```
    >>> if_relative_make_abs(Path('_data'))
    WindowsPath('C:/Users/jdoe/GitRepositories/cookiecutter_chartbook/_data')

    >>> if_relative_make_abs(Path("C:/Users/jdoe/GitRepositories/cookiecutter_chartbook/_output"))
    WindowsPath('C:/Users/jdoe/GitRepositories/cookiecutter_chartbook/_output')
    ```
    """
    path = Path(path).expanduser()
    if path.is_absolute():
        abs_path = path.resolve()
    else:
        abs_path = (defaults["BASE_DIR"] / path).resolve()
    return abs_path


defaults = {
    "DATA_DIR": if_relative_make_abs(Path("_data")),
    "MANUAL_DATA_DIR": if_relative_make_abs(Path("data_manual")),
    "OUTPUT_DIR": if_relative_make_abs(Path("_output")),
    **defaults,
}


def config(
    var_name,
    default=None,
    cast=None,
    settings_py_defaults=defaults,
    cli_vars=cli_vars,
    convert_dir_vars_to_abs_path=True,
):
    """Config defines a variable that can be used in the project. The definition of variables follows
    an order of precedence:
    Committed analysis settings take precedence over all local values.

    1. Command line arguments
    2. Environment variables
    3. Settings.py file
    4. Defaults defined in-line in the local file
    5. Error
    """

    if var_name in ANALYSIS_SETTINGS:
        value = ANALYSIS_SETTINGS[var_name]
        return cast(value) if cast is not None else value

    if var_name == "THIRTEEN_D_DIR":
        return config("DATA_DIR") / "derived" / "13d"
    if var_name == "OUTPUT_DIR":
        return BASE_DIR / "_output"

    # 1. Command line arguments (highest priority)
    if var_name in cli_vars and cli_vars[var_name] is not None:
        value = cli_vars[var_name]
        # Apply cast if provided
        if cast is not None:
            value = cast(value)
        if "DIR" in var_name and convert_dir_vars_to_abs_path:
            value = if_relative_make_abs(Path(value))
        return value

    # 2. Environment variables through decouple
    # Use decouple but with a sentinel default to detect if it was found
    env_sentinel = object()
    env_value = _config(var_name, default=env_sentinel)
    if env_value is not env_sentinel:
        # Found in environment
        if cast is not None:
            env_value = cast(env_value)
        if "DIR" in var_name and convert_dir_vars_to_abs_path:
            env_value = if_relative_make_abs(Path(env_value))
        return env_value

    # 3. Settings.py defaults dictionary
    if var_name in settings_py_defaults:
        default_value = settings_py_defaults[var_name]
        # If default_value is directly usable (not a dict with metadata)
        if cast is not None:
            default_value = cast(default_value)
        return default_value

    # 4. Use the default value provided in the local file. Error if not found
    try:
        return _config(var_name, default=default, cast=cast)
    except Exception as e:
        raise ValueError(
            f"Configuration variable '{var_name}' is not defined. "
            f"Please set it via:\n"
            f"  1. Command line: --{var_name}=value\n"
            f"  2. Environment variable: export {var_name}=value\n"
            f"  3. .env file: {var_name}=value\n"
            f"Original error: {e}"
        ) from e


DATA_DIR = config("DATA_DIR")
THIRTEEN_D_DIR = config("THIRTEEN_D_DIR")


def input_path_key(path):
    """Record input paths without embedding the machine's data directory."""
    path = Path(path).absolute()
    if path.is_relative_to(DATA_DIR):
        return (Path("_data") / path.relative_to(DATA_DIR)).as_posix()
    return path.relative_to(BASE_DIR).as_posix()


def resolve_input_path(key):
    """Resolve a manifest path against this checkout or its configured data directory."""
    path = Path(key)
    return DATA_DIR / path.relative_to("_data") if path.is_relative_to("_data") else BASE_DIR / path


def create_directories():
    """Create the directories used for local data and project outputs."""
    config("DATA_DIR").mkdir(parents=True, exist_ok=True)
    config("OUTPUT_DIR").mkdir(parents=True, exist_ok=True)


if __name__ == "__main__":
    create_directories()
