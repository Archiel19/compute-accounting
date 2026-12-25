#!/usr/bin/env python3

import argparse
import difflib
import os
import re
import stat
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Optional

PROJECT_STAGE_TAGS = [
    "data",
    "explore",
    "baseline",
    "ablate",
    "hyperparam",
    "final",
]

RUN_TYPE_TAGS = [
    "train",
    "pre-train",
    "post-train",
    "evaluate",
    "debug",
]

PROJECT_STAGE_INFO = """Project stage tags:
- `data`: build or process a dataset (does not accept a 'run type' tag)
- `explore`: try ideas until something works
- `baseline`: run an in-house baseline or reproduce one from related work
- `ablate`: identify choices that do not have much of an impact
- `hyperparam`: hyperparameter search to improve performance
- `final`: final version (hopefully)
"""


RUN_TYPE_INFO = (
    "Run type tags:\n"
    "- `train`: train a model in a single stage\n"
    "- `pre-train`: pre-train a model on a large amount of data\n"
    "- `post-train`: post-train or fine-tune the model\n"
    "- `evaluate`: evaluate the performance of the model "
    "(includes probing and sample generation)\n"
    "- `debug`: diagnose and fix a known issue\n"
)

STANDALONE_TAGS = ["data"]
ERROR_PREFIX = "[COMPUTE ACCOUNTING ERROR]"


@dataclass
class ParsedSbatchArgs:
    comment: Optional[str] = None
    args: list = field(default_factory=list)
    script_path: Optional[str] = None
    is_wrap: bool = False
    chdir: Optional[str] = None


FILE_OPTIONS_LONG = {
    "bbf",
    "container",
    "error",
    "export-file",
    "input",
    "nodefile",
    "output",
}
FILE_OPTIONS_SHORT = {"e", "i", "o", "F"}


def parse_tag_string(tag_string: str):
    """Extract project name and tags from a string.

    Expects a project stage and, unless the stage is standalone, a run type.
    The project name is optional and defaults to ``default``.

    Args:
        tag_string: Comma-separated tag string, e.g. "proj,baseline,train".

    Returns:
        The canonical comma-separated tag comment string.
    """
    tags = tag_string.split(",")
    if len(tags) > 3:
        print(
            f"{ERROR_PREFIX} Expected at most three comma-separated values "
            f"in comment field, but found: {tags}"
        )
        sys.exit(1)

    # Test if first tag is project stage or project name
    project_name = "default"
    project_stage = verify_and_fix_tag(tags[0], PROJECT_STAGE_TAGS)
    if project_stage is None:
        project_name = tags.pop(0)
        if not tags:
            print(f"{ERROR_PREFIX} Could not find any project stage or run type tags")
            sys.exit(1)
        project_stage = verify_and_fix_tag(tags[0], PROJECT_STAGE_TAGS)
        if project_stage is None:
            print(f"{ERROR_PREFIX} Could not match {tags[0]} to any project stage tags")
            print(PROJECT_STAGE_INFO)
            sys.exit(1)

    if project_stage in STANDALONE_TAGS:
        if len(tags) > 1:
            print(
                f"{ERROR_PREFIX} Too many tags passed: '{project_stage}' "
                "does not accept a run type tag"
            )
            sys.exit(1)
        return tag_comment(project_name, project_stage)

    if len(tags) < 2:
        print(
            f"{ERROR_PREFIX} Expected a run type tag, "
            "but there are no more tags left to parse"
        )
        print(RUN_TYPE_INFO)
        sys.exit(1)
    elif len(tags) > 2:
        print(
            f"{ERROR_PREFIX} Expected exactly one run type tag, "
            "but trailing tags were found"
        )
        sys.exit(1)

    run_type = verify_and_fix_tag(tags[1], RUN_TYPE_TAGS)
    if run_type is None:
        print(f"{ERROR_PREFIX} Could not match {tags[1]} to any run type tags")
        print(RUN_TYPE_INFO)
        sys.exit(1)

    return tag_comment(project_name, project_stage, run_type)


def verify_and_fix_tag(raw_tag: str, tag_list: list):
    matches = difflib.get_close_matches(raw_tag.strip(), tag_list, n=1)
    return matches[0] if matches else None


def clean_project_name(raw_project_name: str):
    """Normalize and validate a user-provided project name.

    Normalization rules:
    - Convert to lowercase
    - Replace spaces with underscores

    Validation rules:
    - Only alphanumeric characters, dashes and underscores are allowed
    - At least one alphanumeric character must be present
    """
    tag = raw_project_name.strip().lower().replace(" ", "_")
    if re.fullmatch(r"[a-z0-9_-]+", tag) and re.search(r"[a-z0-9]", tag):
        return tag
    print(
        f"{ERROR_PREFIX} Project names must contain only alphanumeric characters "
        "(at least one), and optional dashes and underscores"
    )
    sys.exit(1)


def tag_comment(project_name: str, project_stage: str, run_type: str = None):
    project_name = clean_project_name(project_name)
    tags = [project_name, project_stage]
    if run_type:
        tags.append(run_type)
    return ",".join(tags)


def prompt_index(tags: list, prompt_name: str):
    """Prompt the user to choose a tag by numeric index from `tags`.

    Displays the available tags with indices and accepts a numeric choice.

    Args:
        tags: List of tag strings to present to the user.
        prompt_name: Short tag name used in prompts (e.g. "project stage").

    Returns:
        The selected tag string (from `tags`).
    """
    print()
    for i, tag in enumerate(tags):
        print(f"{tag:.<25}{i}")
    print()
    while True:
        try:
            choice = input(f"\nSelect a {prompt_name.upper()} tag: ").strip()
        except KeyboardInterrupt:
            sys.exit(130)
        print()
        try:
            idx = int(choice)
        except ValueError:
            print("Please enter a valid integer index")
            continue
        if not (0 <= idx < len(tags)):
            print(f"Index out of range. Enter a number between 0 and {len(tags) - 1}")
            continue
        return tags[idx]


def prompt_for_tags():
    """Interactively prompt for project tags, or fail if stdin is not a terminal.

    Returns:
        The canonical comma-separated tag comment string.
    """
    if not sys.stdin.isatty():
        print(
            f"{ERROR_PREFIX} No tags specified and stdin is not interactive. "
            "Add an '#SBATCH --comment=[<project_name>,]<project_stage>,<run_type>' "
            "directive or pass --tags or --comment.",
            file=sys.stderr,
        )
        sys.exit(1)

    print("[WARNING] No tags specified for the job!")
    project_stage = prompt_index(PROJECT_STAGE_TAGS, "project stage")
    run_type = ""
    if project_stage not in STANDALONE_TAGS:
        run_type = prompt_index(RUN_TYPE_TAGS, "run type")
    return tag_comment("default", project_stage, run_type)


def resolve_script_path(script_arg: str, chdir=None):
    """Resolve a script path using native sbatch's cwd/chdir/PATH order."""
    if not script_arg:
        return None

    if chdir:
        base_dir = chdir if os.path.isabs(chdir) else os.path.join(os.getcwd(), chdir)
    else:
        base_dir = os.getcwd()

    def existing_non_dir(path: str) -> bool:
        try:
            return not stat.S_ISDIR(os.stat(path).st_mode)
        except OSError:
            return False

    if script_arg.startswith("/"):
        return script_arg if existing_non_dir(script_arg) else None

    # Native sbatch leaves dot-relative paths unchanged (search_path is called
    # with test_exec=false), so they are resolved by the process cwd, not --chdir.
    if script_arg.startswith("."):
        return script_arg if existing_non_dir(script_arg) else None

    path_entries = [
        entry for entry in os.environ.get("PATH", "").split(os.pathsep) if entry
    ]
    for entry in [base_dir, *path_entries]:
        if entry.startswith("."):
            candidate = os.path.join(base_dir, entry, script_arg)
        else:
            candidate = os.path.join(entry, script_arg)
        if existing_non_dir(candidate):
            return candidate

    return None


def _script_candidate(argument: str, chdir=None):
    resolved = resolve_script_path(argument, chdir)
    try:
        with open(resolved, "rb") as f:
            if f.read(2) == b"#!":  # Starts with shebang
                return resolved
    except (OSError, TypeError):
        return None


def _parse_long_option(sbatch_args, index, parsed):
    """Parse one long option, updating ``parsed`` in place.

    Handles ``--comment``, ``--wrap``, ``--chdir`` (including abbreviations),
    and file-valued options. Unrecognized options are passed through.

    Args:
        sbatch_args: Full list of native sbatch arguments.
        index: Index of the long option to parse.
        parsed: ``ParsedSbatchArgs`` instance to update.

    Returns:
        The next index to process.
    """
    argument = sbatch_args[index]
    option_name, separator, option_value = argument[2:].partition("=")

    # Look for long options that we are interested in
    target_long_opt = None
    if option_name:
        for target_opt_names in ("comment", "wrap", "chdir"):
            if target_opt_names.startswith(option_name):
                target_long_opt = target_opt_names
                break

        # Make sure we consume the script name for script-accepting options
        # (To prevent confusion when looking for the actual input script)
        if target_long_opt is None and any(
            file_opt.startswith(option_name) for file_opt in FILE_OPTIONS_LONG
        ):
            target_long_opt = "file"

    # Pass through if not one of our target options
    if target_long_opt is None:
        parsed.args.append(argument)
        return index + 1

    # Get option value, if any
    if separator:  # `[--option_name=option_value] [next arg]`
        value = option_value
    elif index + 1 < len(sbatch_args):  # `[--option_name] [option_value] [next arg]`
        value = sbatch_args[index + 1]
        index += 1
    else:  # `[--option_name] END`
        value = None
    index += 1

    # Extract and validate --comment argument
    if target_long_opt == "comment":
        if value is None:
            print(f"{ERROR_PREFIX} --comment requires a value", file=sys.stderr)
            sys.exit(2)
        if parsed.comment is not None:
            print(
                f"{ERROR_PREFIX} Specify at most one --comment option",
                file=sys.stderr,
            )
            sys.exit(2)
        parsed.comment = value
    else:  # Keep all arguments other than --comment
        parsed.args.append(argument)
        if not separator and value is not None:  # `[--option_name] [option_value]`
            parsed.args.append(value)

        if target_long_opt == "wrap":
            parsed.is_wrap = True
        elif target_long_opt == "chdir" and value is not None:
            parsed.chdir = value
    return index


def _parse_short_option(sbatch_args, index, parsed):
    """Parse one short option, updating ``parsed`` in place.

    Handles ``-D``/``-Ddir`` chdir options and short options that take a
    separate file argument.

    Args:
        sbatch_args: Full list of native sbatch arguments.
        index: Index of the short option to parse.
        parsed: ``ParsedSbatchArgs`` instance to update.

    Returns:
        The next index to process.
    """
    argument = sbatch_args[index]
    parsed.args.append(argument)

    is_chdir = argument.startswith("-D")
    consume_next_value = (
        len(argument) == 2  # Single character flag
        and index + 1 < len(sbatch_args)
        and (is_chdir or argument[1] in FILE_OPTIONS_SHORT)
    )

    if consume_next_value:
        parsed.args.append(sbatch_args[index + 1])
        index += 1

    if is_chdir:
        if consume_next_value:
            parsed.chdir = sbatch_args[index]
        else:
            parsed.chdir = argument[2:] or parsed.chdir

    return index + 1


def parse_sbatch_args(sbatch_args: list):
    """Parse sbatch arguments to locate --comment, and identify script path
    and --wrap options.

    Options are processed until the script path, ``--``, or the end of the
    arguments. Native ``--comment`` options are extracted and removed so one
    canonical comment can be injected later.
    """
    parsed = ParsedSbatchArgs()
    index = 0

    while index < len(sbatch_args):
        argument = sbatch_args[index]

        if argument == "--":  # End of options; next token (if any) is the script path.
            remaining = sbatch_args[index + 1 :]
            parsed.script_path = (
                _script_candidate(remaining[0], parsed.chdir) if remaining else None
            )
            parsed.args.extend([argument] + remaining)
            return parsed

        if argument.startswith("--"):
            index = _parse_long_option(sbatch_args, index, parsed)
            continue

        if argument.startswith("-") and len(argument) >= 2:
            index = _parse_short_option(sbatch_args, index, parsed)
            continue

        # Non-option argument; check if it resolves to a shebang script
        script_path = _script_candidate(argument, parsed.chdir)
        if script_path is not None:
            parsed.script_path = script_path
            parsed.args.extend(sbatch_args[index:])
            return parsed
        parsed.args.append(argument)
        index += 1

    return parsed


def check_script_src_or_stdin(script_path=None):
    """Resolve tags from a script file or stdin, preserving consumed stdin.

    Reads the script from ``script_path`` when provided, otherwise from stdin.
    Searches only the leading ``#SBATCH`` directive header for an
    ``#SBATCH --comment`` directive. If no script content is provided or no
    comment directive is found, prompts for tags interactively.

    Args:
        script_path: Path to the script to inspect, or None to read from stdin.

    Returns:
        A tuple of the canonical comma-separated tag comment string and the
        stdin content when stdin was consumed, or None otherwise.
    """
    stdin_script = None
    if script_path:
        try:
            with open(script_path, "r") as f:
                script_src = f.read()
        except OSError as exc:
            print(
                f"{ERROR_PREFIX} Could not read script {script_path}: {exc}",
                file=sys.stderr,
            )
            sys.exit(1)
    else:  # No script path found: read script from stdin
        stdin_script = sys.stdin.read()
        if not stdin_script:
            return prompt_for_tags(), None
        script_src = stdin_script

    # Match only #SBATCH --comment in the leading directive header.
    # \A anchors to script start; the repeated group consumes blank lines,
    # ordinary comments/shebang, and other #SBATCH lines until the first
    # executable line, so later or embedded directive text cannot spoof tags.
    comment_match = re.search(
        r"\A(?:[ \t]*(?:\n|#[ \t]*(?!SBATCH\b)[^\n]*\n|"
        r"#SBATCH\b(?![^\n]*--comment(?:=|[ \t]))[^\n]*\n))*"
        r"[ \t]*#SBATCH\b[^\n]*?[ \t]--comment(?:=|[ \t]+)"
        r"[\"']?([-\w,]+)[\"']?",
        script_src,
    )
    if comment_match:
        tags = parse_tag_string(comment_match.group(1))
    else:
        tags = prompt_for_tags()
    return tags, stdin_script


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        allow_abbrev=False,
        formatter_class=argparse.RawTextHelpFormatter,
        description=(
            "Slurm sbatch wrapper to enforce tag usage.\n\n"
<<<<<<< HEAD
            "If your script already has an '#SBATCH --comment [<project_name>,]<project_stage>,<run_type>'\n"
            "directive, this wrapper will only verify your tags. Otherwise, you can specify the tags from the\n"
            "command line using the '--tags' option. If you don't specify any tags, the script will prompt you\n"
            "to do so interactively if possible, and otherwise prevent the job from being submitted.\n\n"
=======
            "If your script already has an '#SBATCH --comment\n"
            "[<project_name>,]<project_stage>,<run_type>' directive, this wrapper\n"
            "will only verify your tags. Otherwise, you can specify the tags\n"
            "from the command line using the '--tags' option. If you don't\n"
            "specify any tags, the script will prompt you to do so interactively\n"
            "if possible, and otherwise prevent the job from being submitted.\n\n"
>>>>>>> 7be8a7a8b5698c4be4aa393a2f1f94086e503c1d
            "So remember to add your tags!"
        ),
        add_help=True,
    )

    parser.add_argument(
        "--tags",
        type=str,
        help=(
            "project name (optional), project stage tag, and run type tag,\n"
            "formatted as '[<project_name>,]<project_stage>,<run_type>'.\n"
            "This command line option overrides any prior Slurm comments.\n\n"
            f"{PROJECT_STAGE_INFO}\n{RUN_TYPE_INFO}"
        ),
    )
    args, sbatch_args = parser.parse_known_args()

    parsed = parse_sbatch_args(sbatch_args)
    command_comment = parsed.comment
    sbatch_args = parsed.args

    stdin_script = None
    script_src = None

    # Determine tags with precedence: --tags > native --comment > script/stdin
    if args.tags is not None:
        tags = parse_tag_string(args.tags)
    elif command_comment is not None:
        tags = parse_tag_string(command_comment)
    elif parsed.is_wrap:  # --wrap has no explicit script source: prompt or fail
        tags = prompt_for_tags()
    else:  # Check script source code for valid #SBATCH --comment
        tags, stdin_script = check_script_src_or_stdin(parsed.script_path)

    # Supply exactly one canonical comment to sbatch itself
    submit_kwargs = {}
    if stdin_script is not None:
        submit_kwargs = {"input": stdin_script, "text": True}
    result = subprocess.run(
        ["/usr/bin/sbatch", f"--comment={tags}", *sbatch_args],
        **submit_kwargs,
    )
    sys.exit(result.returncode)
