---
name: sbatch-tags
description: Use before creating, editing, or submitting any Slurm job with sbatch.
---

# sbatch-tags

Ensure that Slurm jobs are properly tagged following a fixed convention, so as to classify the compute usage of R&D projects. Tag enforcement leverages the sbatch wrapper utility from https://github.com/Archiel19/compute-accounting.

Note that tags occupy the Slurm `--comment` field, making it impossible to specify custom comments.

## Tag convention

### Format

A *tag* follows the structure: `project_name,project_stage,run_type`.

- `project_name`: *optional*. Used to group jobs belonging to the same project. Must contain only lowercase alphanumeric characters, dashes or underscores. Must contain at least one alphanumeric character.

- `project_stage`: *mandatory*. Identifies the stage of the project. Must be one of `project_stage` options below.

- `run_type`: *mandatory unless `project_stage` is `data`*. Identifies the type of run within a project stage. Must be one of `run_type` options below.

### Options

#### `project_stage`

- `data`: build or process a dataset (does not accept a `run_type` tag)
- `explore`: try ideas until something works
- `baseline`: run an in-house baseline or reproduce one from related work
- `ablate`: identify choices that do not have much of an impact in a specific setup
- `hyperparam`: hyperparameter search to improve performance
- `final`: final version (hopefully)

#### `run_type`

- `train`: train a model completely in a single stage, as opposed to separate pre-train and post-train and/or other phases.
- `pre-train`: pre-train a model on a large amount of data
- `post-train`: post-train or fine-tune the model
- `evaluate`: evaluate the performance of the model (includes probing and sample generation)
- `debug`: diagnose and fix a known issue

Attempt to choose the most appropriate *tag* for the job. If none of the standard tag combinations are suitable, prompt the user for a choice and suggest contacting the owner of https://github.com/Archiel19/compute-accounting.

## Tag assignment mechanisms

A *tag* can be assigned to a job in three ways:

1. Passing the wrapper-specific `--tags` option before the job script name or stdin input. Example:

   ```bash
   sbatch --tags "my_project,baseline,train" job.sh
   ```

2. Passing the sbatch `--comment` option with a properly formatted *tag*. Example:

   ```bash
   sbatch --comment "my_project,baseline,train" job.sh
   ```

3. Indicating the tags in the job script through an #SBATCH `--comment` directive. For example, in job.sh:

   ```bash
   #!/bin/bash
   #SBATCH --comment=my_project,baseline,train
   ```

   The sbatch wrapper looks for tags in job scripts passed as command line arguments, and in job scripts or job source code passed in stdin.

Tags assigned via 1 override those assigned via 2, which override those assigned via 3. Commands passed to sbatch with `--wrap` must use 1 or 2.

Select the assignment option that you find most convenient.

## Before submitting

Verify the resolved binary:

```bash
command -v sbatch
```

The result must be `$HOME/.local/bin/sbatch`. If it is not, prepend it for the submission command or session:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

### Never bypass tag validation

If the sbatch wrapper is not installed, prompt the user for consent to install it from https://github.com/Archiel19/compute-accounting, never fall back to native sbatch.

If the wrapper rejects the submission, correct the tags or script and retry, never bypass the sbatch wrapper.

If you manage to submit an untagged job, notify the user and tell them to contact the owner of https://github.com/Archiel19/compute-accounting.
