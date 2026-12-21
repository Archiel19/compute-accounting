# Compute Accounting on Jean Zay

Following the [analysis](https://arxiv.org/abs/2604.11154) of the compute spent to develop [Moshi](https://arxiv.org/abs/2410.00037) by Kyutai, our goal is now to break down the compute that the members of the **[IMAGINE](https://imagine-lab.enpc.fr/)** computer vision laboratory spend on supercomputing clusters.

## Index

- [Accounting mechanism](#accounting-mechanism)
    - [Project stage tags](#project-stage-tags)
    - [Run type tags](#run-type-tags)
- [How to do it?](#how-to-do-it)
    - [`sbatch` wrapper documentation](#sbatch-wrapper-documentation)
- [Install](#install)
- [Uninstall](#uninstall)

# Accounting mechanism

The idea is simple: to tag every launched job indicating a **project name**, a **project stage**, and a **run type**.

The **project name** is of course flexible (and optional), but the **project stage** and the **run type** tags should be taken from the following lists:

## Project stage tags
- `data`: build or process a dataset (does not accept a **run type** tag)
- `explore`: try ideas until something works
- `baseline`: run an in-house baseline or reproduce one from related work
- `ablate`: identify choices that do not have much of an impact
- `hyperparam`: hyperparameter search to improve performance
- `final`: final version (hopefully)

## Run type tags
- `train`: train a model in a single stage
- `pre-train`: pre-train a model on a large amount of data
- `post-train`: post-train or fine-tune the model
- `evaluate`: evaluate the performance of the model (includes probing and sample generation)
- `debug`: diagnose and fix a known issue

# How to do it?

At the most basic level, it is enough to add a comment to your Slurm script like so:
```
#SBATCH --comment=[<project_name>,]<project_stage>,<run_type>
```

But to make sure that everyone uses (valid) tags, we have written an **`sbatch` wrapper** that checks your Slurm script for a comment like the one shown above, or otherwise lets you define the tags from the command line or interactively.

## `sbatch` wrapper documentation

> **WARNING**: This is a very first implementation of the wrapper, so there might be a bug or two!

> **NOTE**: You can always run `sbatch --help` to display the information in this section once the wrapper is installed

After installing the wrapper, you can run `sbatch` as usual when your Slurm
script contains a valid compute-accounting comment, for example:

```
#SBATCH --comment=my_project,explore,debug
```
Otherwise, you should pass the tags (and optional project name) in the command line:

```
sbatch --tags [<project_name>,]<project_stage>,<run_type> ...
```
> **NOTE**: The wrapper has some typo tolerance, but the order of the tags is important. 
> **NOTE**: Project names must contain only alphanumeric characters (at least one), and optional dashes and underscores.
The current version of the compute accounting script uses the native Slurm `--comment` option to store compute-accounting metadata, so personal `--comment` fields are not supported at the moment. We will solve this issue in a future version.

If you do not specify any tags, the wrapper prompts for them when run from an
interactive terminal. In non-interactive environments, such as Hydra Submitit
or CI jobs, it exits with an error instead of waiting for input. Automated
launchers must therefore provide a valid Slurm `--comment` directive or use
the wrapper's `--tags` option.


# Install
To install the `sbatch` wrapper script, run this command on your cluster account:
```
curl -sSL https://raw.githubusercontent.com/Archiel19/compute-accounting/main/install.sh | bash
```
> **WARNING**: For the tags to be persistent, the option `AccountingStoreFlags = job_comment` should be enabled in `slurm.conf`

# Uninstall
To uninstall the `sbatch` wrapper script, run this command on your Jean Zay account:
```
curl -sSL https://raw.githubusercontent.com/Archiel19/compute-accounting/main/uninstall.sh | bash
```
