# Sandbox capacity and session continuity

Reading conversation history does not request a runtime or a container. A new turn resolves the current model, tools and skills. A compatible running environment is reused. A profile change creates a successor session from completed native events while retaining the conversation ID. Runtime retirement keeps durable storage.

## Idle policy

This deployment uses the v1 per-task container lifecycle. Task containers are
created for a leased execution and destroyed at task finalization; there is no
resident container pool, idle retirement timer, or clean-slot spare pool.
Outside the sandbox manager, local runtime processes use a 15-minute idle
period. A supervisor owns the timer for each child. Child processes never
independently retire a runtime.

## Skill environments and optional spare containers

Dependency images are keyed by the base image ID and immutable skill bundle digest. The installer and recovery monitor prepare them ahead of execution. A missing image can be rebuilt without restarting the manager. The API waits up to 90 seconds for dependencies before submitting a script for execution. A timeout does not resubmit the script.

`MOGO_SANDBOX_CLEAN_SLOTS` and `MOGO_SANDBOX_PLUGIN_IDLE_SECONDS` are not
implemented in this build. Resident container rotation, clean spare slots, and
resident health counters are not available; the upstream modules for that
feature were moved to `docs/pending-review/sandbox-manager-v2-rotation/` for
review. Authenticated `/health` reports the v1 runtime and dependency state.
Check the per-skill build records before retrying a failed build.

## Switching script environments in one turn

The supported API is `POST /v1/script-task-calls`. The `/v2/script-task-calls`
route and its per-call environment rotation are not implemented in this build.

Use run_script with environment set to default or skill:<profile name>.
Omission inherits the active Skill. Only authorized profile entries can be
resolved. A task retains one script container at a time. A package change
requires a new read-only Skill mount even when the image is identical.
The task retains its capacity reservation during replacement. A failed start
does not replay code. The next call can recreate the environment.

Keep intermediate files in work_dir or conversation_dir and deliverables in
output_dir. Packaged Skills have a per-task, per-package HOME for temporary
files and local dependencies. These private caches are excluded from audit
archives and removed at task cleanup. The existing personal volume remains
shared within the account. Separate dependency paths do not isolate untrusted
code from personal files. Processes and interpreter state do not migrate.
