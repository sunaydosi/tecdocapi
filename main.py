from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List
import pandas as pd
from datetime import datetime
import time
import numpy as np
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)

try:
    tec_doc_data = pd.read_csv('tecdoc_without_grouping.csv')
    autocare_data = pd.read_csv('AutoCare_YMM(ALL).csv')
except FileNotFoundError as e:
    logging.error(f"CSV file not found: {e}")
    raise e
except Exception as e:
    logging.error(f"Error loading CSV: {e}")
    raise e

tec_doc_df = tec_doc_data[['HERNR', 'MANUFACTURER', 'KMODNR', 'MODEL', 'BJVON', "IFNULL(T110.BJBIS, 'to now')"]]
autocare_df = autocare_data[['MakeID',	'MakeName',	'ModelID',	'ModelName', 'YearID']]

tec_doc_df.rename(columns={'HERNR':'MakeID', 'MANUFACTURER': 'MakeName', 'KMODNR': 'ModelID', 'MODEL': 'ModelName', 'BJVON': 'From', "IFNULL(T110.BJBIS, 'to now')": 'To'}, inplace=True)

def extract_year(value):
    # Get the current year as a string
    current_year = str(datetime.now().year)
    
    # If the value is NaN, return NaN
    if pd.isna(value):
        return np.nan
    
    # Handle the case where value is 'to now' or any other non-year entry
    if value == 'to now':
        return int(current_year)  # Replace 'to now' with the current year
    
    # Otherwise, extract the year from a valid value
    try:
        return int(str(int(value))[:4])  # Extract the first four digits as the year
    except ValueError:
        return np.nan  # In case of any non-numeric value, return NaN
    

tec_doc_df['From'] = tec_doc_df['From'].apply(extract_year).astype('Int64')
tec_doc_df['To'] = tec_doc_df["To"].apply(extract_year).astype('Int64')

class Application(BaseModel):
    make: str
    model: str
    year: int


class ApplicationsRequest(BaseModel):
    applications: List[Application]

def autocare_tec_doc_match(input_df: pd.DataFrame, matching_df: pd.DataFrame):
    start_time = time.time()
    results = []

    current_year = datetime.now().year
    matching_df = matching_df.copy()
    matching_df["To"].fillna(current_year, inplace=True)

    for _, row in input_df.iterrows():
        try:
            matching_rows = matching_df[
                (matching_df["MakeName"].str.lower() == str(row["MakeName"]).lower())
              #  matching_df["MakeName"].str.contains(row["MakeName"], case=False, na=False)
                & matching_df["ModelName"].str.contains(row["ModelName"], case=False, na=False)
                & (row["YearID"] >= matching_df["From"])
                & (row["YearID"] <= matching_df["To"])
            ]

            if not matching_rows.empty:
                results.append(matching_rows)
        except Exception as e:
            logging.warning(f"Error processing row {row.to_dict()}: {e}")
            continue

    final_results = pd.concat(results, ignore_index=True) if results else pd.DataFrame()

    end_time = time.time()
    # print(f"Execution Time: {end_time - start_time:.4f} seconds")

    logging.info(f"Execution Time: {end_time - start_time:.4f} seconds")
    return final_results

app = FastAPI(title="Autocare TEC DOC API", version="1.0")

@app.post("/autocare")
def filter_applications(request: ApplicationsRequest):
    # Convert input JSON to DataFrame
    input_df = pd.DataFrame(
        [
            {"MakeName": app.make, "ModelName": app.model, "YearID": app.year}
            for app in request.applications
        ]
    )

    try:
        matched_df = autocare_tec_doc_match(input_df, tec_doc_df)
    except Exception as e:
        logging.error(f"Error during matching: {e}")
        raise HTTPException(status_code=500, detail="Error processing your request.")

    # Convert DataFrame to JSON
    if matched_df.empty:
        return {"results": "No Data Found"}
    else:
        return {"results": matched_df.to_dict(orient="records")}
    