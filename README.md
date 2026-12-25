# Compute Accounting with Slurm

Following the [analysis](https://arxiv.org/abs/2604.11154) of the compute spent
to develop [Moshi](https://arxiv.org/abs/2410.00037) by Kyutai, our goal is to
break down the compute that the members of the
**[IMAGINE](https://imagine-lab.enpc.fr/)** computer vision laboratory spend on
supercomputing clusters, to get something like this for our research projects:

![Figure 1: From research to final compute](images/figure1.png)

*Figure 1: **From research to final compute.** Research Compute is split among
individual model components and their respective training phases. Failed
reflects the cost of failed experiments, and Experimentation gathers early
versions that differ significantly from the definitive architecture and
training scheme choices for specific components. Final Runs isolates the
compute of training only one definitive version of each model component.*

## Index

- [🧾 Accounting mechanism](#-accounting-mechanism)
  - [Project stage tags](#project-stage-tags)
  - [Run type tags](#run-type-tags)
- [🚀 Usage](#-usage)
  - [Install](#install)
  - [Tag your jobs](#tag-your-jobs)
- [✨ Agent skill](#-agent-skill)
- [🗑️ Uninstall](#-uninstall)
- [⚠️ Caveats](#-caveats)

## 🧾 Accounting mechanism

The idea is simple: **tag** every launched job with a *project name*, a *project stage*, and a *run type*. The project name is flexible and optional, while the tags are standardized and mandatory to keep our compute accounting tidy:

> [!NOTE]
> Project names can only contain alphanumeric characters, dashes and underscores.

### Project stage tags

| Tag | Description |
| --- | --- |
| `data` | Build or process a dataset (*does not accept a `run type` tag*)|
| `explore` | Try ideas until something works |
| `baseline` | Run an in-house baseline or reproduce one from related work |
| `ablate` | Identify choices that do not have much of an impact |
| `hyperparam` | Hyperparameter search to improve performance |
| `final` | Final version (hopefully!) |

### Run type tags

| Tag | Description |
| --- | --- |
| `train` | Train a model in a single stage |
| `pre-train` | Pre-train a model on a large amount of data |
| `post-train` | Post-train or fine-tune the model |
| `evaluate` | Evaluate model performance (includes probing and sample generation) |
| `debug` | Diagnose and fix a known issue |

## 🚀 Usage

To ensure everyone uses valid tags, we provide an installable **`sbatch` wrapper** that checks that the jobs you submit are properly tagged, and otherwise lets you define tags from the command line or interactively.

### Install
While logged on to your cluster account, run:
```bash
curl -fsSL https://github.com/Archiel19/compute-accounting/raw/agent_skill/install.sh | bash -s wrapper
```

Then restart your shell, or run `. "$HOME/.config/compute-accounting/env.sh"`, so `sbatch` resolves to the wrapper.

### Tag your jobs

You have two options:

1. Pass tags with the wrapper's `--tags` option:
    ```bash
    sbatch --tags "[<project_name>,]<project_stage>,<run_type>" ...
    ```

2. Tag your job script directly using a Slurm `--comment`:
    ```bash
    #SBATCH --comment=[<project_name>,]<project_stage>,<run_type>
    ```

Tags specified with `--tags` always override script tags.

> [!NOTE]
> Remember that you can always run `sbatch --help` to remember the syntax and tag options!

## ✨ Agent skill

We provide an `sbatch-tags` skill ([`SKILL.md`](SKILL.md)) that your agent can use to take care of job tagging. Install it with:

```bash
curl -fsSL https://github.com/Archiel19/compute-accounting/raw/agent_skill/install.sh | bash -s agent
```

This installs the skill globally under `~/.agents/skills/sbatch-tags` (and also under `~/.claude/skills` when Claude Code is detected). Restart existing agent sessions to pick up the changes.

> [!WARNING]
> Make sure that the wrapper is installed in your cluster account (see [Install](#install))


## 🗑️ Uninstall

To uninstall the wrapper:

```bash
curl -fsSL https://github.com/Archiel19/compute-accounting/raw/agent_skill/uninstall.sh | bash -s wrapper
```

To uninstall the agent skill:

```bash
curl -fsSL https://github.com/Archiel19/compute-accounting/raw/agent_skill/uninstall.sh | bash -s agent
```

## ⚠️ Caveats

- The current version uses the native Slurm `--comment` option to store compute-accounting metadata, so personal `--comment` fields are not supported at the moment. We will solve this issue in a future version.

- For the tags to be persistent, the option `AccountingStoreFlags = job_comment` should be enabled in `slurm.conf`.

- If you do not specify any tags, the wrapper prompts for them in an interactive terminal. In non-interactive environments (such as Hydra Submitit), it exits with an error instead of waiting for input, so automated launchers must provide `--tags` or an `#SBATCH --comment` directive.