import os
import pandas as pd
from sodapy import Socrata
from dotenv import load_dotenv

load_dotenv()

DOMAIN = "data.cityofnewyork.us"

# Official base dataset: Expense Budget
DATASET_ID = "mwzb-yiwb"

APP_TOKEN = os.getenv("NYC_APP_TOKEN")

client = Socrata(
    DOMAIN,
    APP_TOKEN
)

results = client.get(
    DATASET_ID,
    limit=100
)

df = pd.DataFrame.from_records(results)

print("NYC EXPENSE BUDGET DATASET")
print("Rows:", len(df))
print("Columns:", len(df.columns))
print(df.head())
print(df.columns.tolist())