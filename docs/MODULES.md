# Module runtime — HEA v0.3

## Registration

Every module is registered explicitly by trusted host code before `Host.start()`. Its manifest declares:

- stable module ID;
- semantic version (`MAJOR.MINOR.PATCH`);
- host module API version;
- direct dependencies by module ID;
- event contracts emitted or consumed by the module.

The registry rejects duplicate IDs and incompatible host API versions. It does not import modules dynamically from disk or from a string path.

## Dependency graph

Before startup, the registry checks for missing dependencies and cycles, then produces a deterministic topological order. Dependencies start before dependents. Shutdown and rollback happen in reverse order.

## Failure handling

If a module fails to start, the manager marks it FAILED, stops already-started modules in reverse order and raises `ModuleStartupError`. If a module fails to stop, the manager still attempts to stop all remaining modules and reports a `ModuleShutdownError` after cleanup attempts.

A failed host instance is not restarted. Construct a new Host after correcting the underlying problem.

## Event contracts

A module can declare `EventContract` objects in its manifest. The host registers them before startup. Both module and contract registries become sealed once startup begins. Publishing an event with no matching contract is rejected.

## Security limitation

Module lifecycle management is not code isolation. All modules currently execute in the host Python process with the host process's OS permissions. Modules must be trusted. Process separation, restricted identities and sandboxing are future security work.
