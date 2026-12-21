#!/usr/bin/env python3

import argparse
import difflib
import os
import re
import subprocess
import sys
from typing import NamedTuple

project_stage_tags = [
    "data",
    "explore",
    "baseline",
    "ablate",
    "hyperparam",
    "final",
]

run_type_tags = [
    "train",
    "pre-train",
    "post-train",
    "evaluate",
    "debug",
]

project_stage_info = """Project stage tags:
- `data`: build or process a dataset (does not accept a 'run type' tag)
- `explore`: try ideas until something works
- `baseline`: run an in-house baseline or reproduce one from related work
- `ablate`: identify choices that do not have much of an impact
- `hyperparam`: hyperparameter search to improve performance
- `final`: final version (hopefully)
"""


run_type_info = """Run type tags:
- `train`: train a model in a single stage
- `pre-train`: pre-train a model on a large amount of data
- `post-train`: post-train or fine-tune the model
- `evaluate`: evaluate the performance of the model (includes probing and sample generation)
- `debug`: diagnose and fix a known issue
"""

standalone_tags = ["data"]
ERROR_PREFIX = "[COMPUTE ACCOUNTING ERROR]"


class ParsedTags(NamedTuple):
    project_name: str
    project_stage: str
    run_type: str | None = None


def parse_tag_string(tag_string: str):
    """Extract project name and tags from a string.

    Expects a project stage and, unless the stage is standalone, a run type.
    The project name is optional and defaults to ``default``.

    Args:
        tag_string: Comma-separated tag string, e.g. "proj,baseline,train".

    Returns:
        A ``ParsedTags`` tuple containing the project name, project stage, and optional run type.
    """
    tags = tag_string.split(",")
    if len(tags) > 3:
        print(f"{ERROR_PREFIX} Expected at most three comma-separated values in comment field, but found: {tags}")
        sys.exit(1)

    # Test if first tag is project stage or project name
    project_name = "default"
    project_stage = verify_and_fix_tag(tags[0], project_stage_tags)
    if project_stage is None:
        project_name = tags.pop(0)
        if not tags:
            print(f"{ERROR_PREFIX} Could not find any project stage or run type tags")
            sys.exit(1)
        project_stage = verify_and_fix_tag(tags[0], project_stage_tags)
        if project_stage is None:
            print(f"{ERROR_PREFIX} Could not match {tags[0]} to any project stage tags")
            print(project_stage_info)
            sys.exit(1)

    if project_stage in standalone_tags:
        if len(tags) > 1:
            print(f"{ERROR_PREFIX} Too many tags passed: '{project_stage}' does not accept a run type tag")
            sys.exit(1)
        return ParsedTags(project_name, project_stage)

    if len(tags) < 2:
        print(f"{ERROR_PREFIX} Expected a run type tag, but there are no more tags left to parse")
        print(run_type_info)
        sys.exit(1)
    elif len(tags) > 2:
        print(f"{ERROR_PREFIX} Expected exactly one run type tag, but trailing tags were found")
        sys.exit(1)

    run_type = verify_and_fix_tag(tags[1], run_type_tags)
    if run_type is None:
        print(f"{ERROR_PREFIX} Could not match {tags[1]} to any run type tags")
        print(run_type_info)
        sys.exit(1)

    return ParsedTags(project_name, project_stage, run_type)


def verify_and_fix_tag(raw_tag: str, tag_list: list):
    """Find the closest match for `raw_tag` in `tag_list`.

    Args:
        raw_tag: User-supplied tag to match.
        tag_list: List of allowed tags to match against.

    Returns:
        The best matching tag from `tag_list` if one is found, otherwise None.
    """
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

    Args:
        raw_project_name: Raw project name provided by the user.

    Returns:
        The cleaned tag string.

    Exits:
        If the tag does not meet the validation conditions.
    """
    tag = raw_project_name.strip().lower().replace(" ", "_")
    if re.fullmatch(r"[a-z0-9_-]+", tag) and re.search(r"[a-z0-9]", tag):
        return tag
    print(
        f"{ERROR_PREFIX} Project names must contain only alphanumeric characters (at least one), "
        "and optional dashes and underscores"
    )
    sys.exit(1)


def tag_comment(project_name: str, project_stage: str, run_type: str = None):
    """Construct and validate the final Slurm job comment string.

    Ensures the project name and project stage are present. For stages that
    are not considered standalone, a run type must also be provided. Returns 
    the comma-separated tag string.

    Args:
        project_name: Project name.
        project_stage: Validated project stage tag.
        run_type: Optional validated run type tag.

    Returns:
        A comma-separated string combining `project_name`, `project_stage`, and
        optionally `run_type`.

    Exits:
        If any of the required components are missing.
    """
    if not project_name:
        print(f"{ERROR_PREFIX} Project name missing!")
        sys.exit(1)
    if not project_stage:
        print(f"{ERROR_PREFIX} Project stage tag missing!")
        print(project_stage_info)
        sys.exit(1)
    if project_stage not in standalone_tags and not run_type:
        print(f"{ERROR_PREFIX} Run type tag missing!")
        print(run_type_info)
        sys.exit(1)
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


def extract_sbatch_comment(sbatch_args: list):
    """Extract one native ``sbatch --comment`` option.

    ``sbatch`` accepts both ``--comment=value`` and ``--comment value``.
    The option is removed from the returned argument list so the caller can
    add one validated, canonical comment when invoking the real ``sbatch``.
    Every other native option and script argument is preserved in its original
    order. Duplicate comments are rejected.

    Returns:
        A ``(comment, remaining_args)`` tuple. ``comment`` is ``None`` when no
        command-line comment was supplied.
    """
    comment = None
    remaining_args = []
    index = 0
    while index < len(sbatch_args):
        argument = sbatch_args[index]
        if argument == "--comment":
            if index + 1 == len(sbatch_args):
                print(f"{ERROR_PREFIX} --comment requires a value", file=sys.stderr)
                sys.exit(2)
            value = sbatch_args[index + 1]
            index += 2
        elif argument.startswith("--comment="):
            value = argument.removeprefix("--comment=")
            index += 1
        else:
            remaining_args.append(argument)
            index += 1
            continue

        if comment is not None:
            print(f"{ERROR_PREFIX} Specify at most one --comment option", file=sys.stderr)
            sys.exit(2)
        comment = value

    return comment, remaining_args


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=f"""Slurm sbatch wrapper to enforce tag usage.
        If your script already has an '#SBATCH --comment [<project_name>,]
        <project_stage>,<run_type>' directive, this wrapper will only verify your tags.
        Otherwise, you can specify the tags from the command line using
        the '--tags' option. The standard tag options
        are [{", ".join(project_stage_tags)}] for PROJECT STAGE, and
        [{", ".join(run_type_tags)}] for RUN TYPE. If you don't specify any
        tags, the script will prompt you to do so interactively. This may crash
        automatic launching scripts that make calls to sbatch, so remember to add your tags!
        """,
        add_help=True,
    )

    parser.add_argument(
        "--tags",
        type=str,
        help=f"project name (optional), project stage tag and run type tag (comma-separated), overrides Slurm comments. {project_stage_info}. {run_type_info}",
    )
    args, sbatch_args = parser.parse_known_args()

    # Check for tag comment passed in the command line
    command_comment, sbatch_args = extract_sbatch_comment(sbatch_args)

    # Get job script (from sbatch args, --wrap argument, or stdin)
    script_path = None
    for argument in sbatch_args:
        if os.path.isfile(argument):
            script_path = argument
            break

    is_wrap_submission = any(argument == "--wrap" or argument.startswith("--wrap=") for argument in sbatch_args)

    stdin_script = None
    script_src = None

    # Script potentially passed in stdin (e.g. `sbatch -N4 < job.sh`)
    if (
        not script_path and not is_wrap_submission
        and not args.tags and not command_comment
    ):
        if not sys.stdin.isatty(): # Non-interactive stdin: check supplied script for tags
            stdin_script = sys.stdin.read()
            if not stdin_script: # Let native sbatch handle errors
                result = subprocess.run(["/usr/bin/sbatch", *sbatch_args])
                sys.exit(result.returncode)
            script_src = stdin_script
        else:
            if not sbatch_args:
                print(
                    f"{ERROR_PREFIX} No Slurm script was supplied. Pass a script, "
                    "use --wrap, or provide --tags for a script read from stdin.",
                    file=sys.stderr,
                )
                sys.exit(2)
            # Missing script path but other arguments passed: let native sbatch handle errors
            result = subprocess.run(["/usr/bin/sbatch", *sbatch_args])
            sys.exit(result.returncode)

    # Check for script comments if no comments provided in the command line
    script_comment = None
    if not command_comment:
        if script_path:
            with open(script_path, "r") as f:
                script_src = f.read()
        if script_src is not None:
            comment_match = re.search(r"#SBATCH --comment=[\"']?([-\w,]+)[\"']?", script_src)
            if comment_match:
                script_comment = comment_match.group(1)

    # Define tags
    tag_source = args.tags or command_comment or script_comment
    if tag_source:
        parsed = parse_tag_string(tag_source)
        tags = tag_comment(
            parsed.project_name,
            parsed.project_stage,
            parsed.run_type,
        )
    else:
        if not sys.stdin.isatty():
            print(
                f"{ERROR_PREFIX} No tags specified and stdin is not interactive. "
                "Add an '#SBATCH --comment=[<project_name>,]<project_stage>,<run_type>' "
                "directive or pass --tags.",
                file=sys.stderr,
            )
            sys.exit(1)

        print("[WARNING] No tags specified for the job!")
        project_stage = prompt_index(project_stage_tags, "project stage")
        run_type = ""
        if project_stage not in standalone_tags:
            run_type = prompt_index(run_type_tags, "run type")
        tags = tag_comment("default", project_stage, run_type)

    # Supply the comment to sbatch itself. This atomically stores it with the
    # job and avoids a race-prone post-submission ``scontrol update`` call.
    submit_kwargs = {}
    if stdin_script is not None:
        submit_kwargs = {"input": stdin_script, "text": True}
    result = subprocess.run(
        ["/usr/bin/sbatch", f"--comment={tags}", *sbatch_args],
        **submit_kwargs,
    )
    sys.exit(result.returncode)
