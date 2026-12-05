# Contributing

Thanks for helping. AgentDeploy is a small codebase on purpose — the best
contributions keep it that way.

## Ground rules

- **Plain language wins.** Code comments and docs should read like the
  existing ones: short sentences, no jargon without an explanation.
- **Boring technology wins.** The runtime dependency budget is four
  packages (FastAPI, Uvicorn, Pydantic, httpx). Anything new needs a
  strong case in the pull request.
- **Tests are not optional for behaviour changes.** The suite runs real
  agent subprocesses on purpose; follow that pattern (see
  [docs/development.md](docs/development.md)).

## Getting set up

```bash
make install
make test     # must be green before and after your change
make demo     # must print "Demo OK"
```

## Making a change

1. Branch from `main`.
2. Make the smallest change that does the job.
3. If you changed behaviour, update the docs in the same PR — the page
   that describes the thing you touched.
4. If you added an endpoint, a setting, or a runtime, follow the
   step-by-step in [docs/development.md](docs/development.md#extending-the-platform).
5. Open the PR with: what changed, why, and how you tested it.

## Reporting bugs

Include:

- what you did (the exact API calls or commands),
- what you expected, what happened,
- `curl localhost:8080/health` and `/metrics` output,
- the control plane logs and the failing instance's logs around the event,
- your runtime (process/docker/Kubernetes), OS, and Python/Docker versions.

The [Troubleshooting](docs/troubleshooting.md) page lists where each of
those lives.

## Suggesting features

Open an issue describing the problem first, not the solution — half the
roadmap in [docs/roadmap.md](docs/roadmap.md) started as a problem someone
described well. Check the roadmap's non-goals before proposing workflow
engines, model registries, or a second scheduler.
