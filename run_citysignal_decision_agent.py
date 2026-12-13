"""Run the Phase 5 decision agent using saved outputs; ML jobs are never invoked."""
from database.importer import sync_outputs
from decision_agent.decision_agent import main

if __name__ == "__main__":
    code = main()
    if code == 0:
        try:
            sync_outputs()
        except (OSError, RuntimeError) as error:
            raise SystemExit(f"CitySignal database sync failed: {error}") from error
    raise SystemExit(code)
