# Connect your own app

Only connect an app you own or have permission to test. Work on a **copy**, never on production or real
customer data.

## Minimum requirements
- A server you can run on your laptop with Docker, with its own simulated traffic.
- Logs as one JSON object per line with `time`, `service`, `level`, `message`.
- Metrics in Prometheus for **traffic, errors and response time**, and at least one health number with a limit.
- Its code in git, so a release and its change can be shown.

Optional: a database part, and actions. A missing part is reported as "not available" and the agents must say
they could not check it.

## Steps
1. `python run.py inspect "<folder>"` (reads only). It says what is ready, can be added or is missing.
2. Make a copy in its own folder with its own git branch. No `.env` files, new test secrets, no push.
3. Run the copy on a network with no route out. Fake anything that would call a paid or outside service.
4. Add the smallest instrumentation that gives the logs and metrics above (OpenTelemetry where it exists).
5. Write `apps/<name>/app.yaml` (use `apps/anonchat/app.yaml` as the model): component names, metric queries,
   health numbers with their `recovered` and `alert` limits, and where the copy lives.
6. Write `connectors/<name>/`: a `Connector` class that lists its `parts`, reads a recorded incident, records one,
   and lists actions. `connectors/base.py` is the whole interface.
7. `python run.py connect apps/<name>/app.yaml`
8. Start **read-only**: investigate and suggest. Enable an action only after a test shows it works on the copy
   and can be reversed. Approval is always required.

`lab/<name>/cli.py` is optional. It adds `up`, `down`, `reset`, `status`, `break`, `reveal`, `eval` and `report`
with `--app <name>`.

## Not supported
- Apps with no server of their own (static sites, mobile-only apps, libraries, command line tools).
- Apps that only run in a hosted or serverless service and cannot run locally.
- Apps that cannot run without real customer data or a paid outside service that you cannot fake.
- The database tool describes SQL sessions and locks. Other stores (redis, document stores) are reported as
  "database: not available"; their faults have to show up in logs, metrics or health.
- Very large source files are shown to agents in numbered sections, and one tool result holds 3,500 characters.

## Known limit: no way to read the data store's own settings

The agents can read logs, metrics, releases, source and whether each component runs. They cannot read a data
store's settings or memory use (for example Redis `CONFIG GET maxmemory` or `INFO memory`). When a store
refuses writes because it is full, they can name the store and quote its error, but cannot tell a limit that
was lowered from data that piled up, so they answer "unknown" for the cause. On the second app's memory-limit
fault both methods did exactly that, with and without the log fix. Adding a settings reader means a new tool
for every agent, so it is left out until it is decided on purpose.
