# Engineering Evidence Lab
Original AI-assisted learning prototypes with reproducible synthetic engineering experiments. Generated using GPT-6.3 Astra coding agents and tested locally with Python 3.12. Candidate review and independent practice are pending; these are not professional or production experience.

| Project | Reproduce | Evidence |
|---|---|---|
| [DataForge](dataforge-astra/README.md) | `cd dataforge-astra && python3 -B -m unittest -v` | 15 tests, 100,000 synthetic deliveries, no replay differences |
| [SignalLens](signallens-astra/README.md) | `cd signallens-astra && python3 -B -m unittest -v` | 14 tests, 24 synthetic cases and 3 intentional regressions |
| [QueueFoundry](queuefoundry-astra/README.md) | `cd queuefoundry-astra && python3 -B -m unittest -v` | 8 tests, real process-crash recovery of a simulated receipt |

All 37 tests were independently rerun by the coordinating assistant on 30 December 2026. The HTML files show actual local run reports; they do not provide a live backend. SQLite/Python only; PostgreSQL, Go and OpenTelemetry were not validated.

Open `index.html` for the evidence browser. Each project has an implementation, tests, recorded runs and technical walkthrough. No private data, production claims or paid services.
