"""Build today's Good Morning, New York! data edition.

Run from the CivicPulse_AI folder:
    python -m newsletter.build_edition            # writes newsletter/site/data/edition.json
    python -m newsletter.build_edition --date 2026-12-25

Reads the CitySignal data folder (CIVICPULSE_DATA_DIR, default ../CivicPulse_Data) and the published Stage 3
scans through intelligence.citydata. Writes only inside newsletter/site/data/.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from newsletter import edition as ed  # noqa: E402

SITE = Path(__file__).resolve().parent / 'site'
DATA = SITE / 'data'
ARCHIVE = DATA / 'archive'


def build(today=None, root=None, write=True):
    result = ed.build(SITE / 'content', ARCHIVE, root=root, today=today)
    if write:
        DATA.mkdir(parents=True, exist_ok=True)
        ARCHIVE.mkdir(parents=True, exist_ok=True)
        text = json.dumps(result, ensure_ascii=False, indent=1)
        (DATA / 'edition.json').write_text(text, encoding='utf-8')
        (ARCHIVE / f'edition_{result["meta"]["edition_date"]}.json').write_text(text, encoding='utf-8')
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--date', help='Edition date (YYYY-MM-DD, New York). Default: today in New York.')
    parser.add_argument('--data-dir', help='CivicPulse_Data folder (default: CIVICPULSE_DATA_DIR or ../CivicPulse_Data)')
    args = parser.parse_args(argv)
    result = build(date.fromisoformat(args.date) if args.date else None, args.data_dir)
    meta = result['meta']
    print(f'Edition {meta["edition_date"]} written to {DATA / "edition.json"}')
    print(meta['freshness'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
