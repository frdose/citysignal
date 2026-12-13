"""Run the Phase 5b Action Agent on a published Phase 5 decision report; nothing is executed."""
from database.importer import sync_outputs
from action_agent.action_agent import main

if __name__ == "__main__":
    code = main()
    if code == 0:
        try:
            sync_outputs()
        except (OSError, RuntimeError) as error:
            raise SystemExit(f"CitySignal database sync failed: {error}") from error
    raise SystemExit(code)
